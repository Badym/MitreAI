# Dokumentacja serwisu RAG MitreAI

Serwis `rag/` to niezależna usługa **FastAPI (Python 3.13)**, która udostępnia bazę wiedzy **MITRE ATT&CK for ICS**, wykonuje wielojęzyczne wyszukiwanie semantyczne (embeddingi **BAAI/bge-m3** na CPU) oraz realizuje dwuetapową analizę z modelem językowym (**Google Gemini**).

Wydzielenie RAG do osobnego kontenera izoluje ciężkie zależności ML (PyTorch CPU + model `bge-m3` ~2,2 GB) od lekkiego backendu czatu i pozwala używać lub testować wyszukiwarkę niezależnie przez HTTP.

---

## 1. Architektura i przepływ analizy

```mermaid
flowchart TD
    IN["Opis użytkownika + opcjonalna historia\n(POST /api/analyze)"] --> LANG["detect_language()\nPL -> 'pl' | EN lub inny -> 'en'"]
    LANG --> MODE{"use_llm = true\ni klucz Gemini?"}

    MODE -- "Nie (attack-search / brak klucza)" --> PLAIN["Wyszukiwanie wektorowe bge-m3\n(auto: bezpośrednie + assety)"]
    PLAIN --> FB["Top-5 wyników wyszukiwania\n(bez uzasadnień LLM)"]

    MODE -- "Tak (attack-gemini)" --> EXP{"Krok 1: Query Expansion\n(Gemini expand)"}
    EXP -- "OK" --> RRF["Wyszukiwanie rozszerzone (RRF)\noryginał + 1-3 zapytania EN + assety\n-> 20 kandydatów"]
    EXP -- "Błąd API (fallback)" --> PLAIN2["Zwykłe wyszukiwanie bge-m3\n-> 20 kandydatów"]
    RRF --> SEL["Krok 2: Wybór i uzasadnienie\n(Gemini select, JSON Schema enum ID)"]
    PLAIN2 --> SEL
    SEL -- "OK" --> VAL["Walidacja ID (tylko kandydaci, max 5)\n+ wzbogacenie z bazy ATT&CK\n(nazwy, taktyki, detekcje, mitygacje, linki)"]
    SEL -- "Błąd API (fallback)" --> FB
    VAL --> OUT["AnalyzeResponse (JSON)"]
    FB --> OUT
```

### Struktura `rag/`

```text
rag/
├── Dockerfile                  # python:3.13-slim + uv, PyTorch CPU, pobranie ATT&CK 20.1 przy buildzie
├── pyproject.toml              # zależności (FastAPI, sentence-transformers, torch CPU, google-genai)
├── .env.example                # wzór konfiguracji (RAG_GEMINI_API_KEY, RAG_GEMINI_MODEL, ...)
├── app/
│   ├── main.py                 # create_app(), lifespan (ładowanie bazy, modelu, indeksów i LLM)
│   ├── services.py             # składanie grafu serwisów (KnowledgeBase -> Embedder -> Index -> Search -> Analyze)
│   ├── dependencies.py         # Depends dla kontrolerów
│   ├── core/
│   │   ├── config.py           # Settings z prefiksem RAG_ (czyta .env projektu i rag/.env)
│   │   ├── exceptions.py       # DataError, NotFoundError
│   │   └── error_handlers.py   # błędy w formacie {"detail": "..."}
│   ├── attack/                 # Etap 1: dane i baza wiedzy ATT&CK for ICS
│   │   ├── source.py           # przypięte wersje STIX, pobieranie i weryfikacja SHA-256
│   │   ├── parser.py           # parser STIX 2.1 -> KnowledgeBase
│   │   ├── knowledge_base.py   # zapytania po taktykach, technikach, assetach, mitygacjach, źródłach
│   │   ├── models.py           # modele domenowe (Technique, Asset, Tactic, Mitigation, DetectionStrategy...)
│   │   └── text.py             # usuwanie cytowań (Citation: ...) i składni Markdown
│   ├── search/                 # Etap 2: embeddingi i wyszukiwanie
│   │   ├── documents.py        # budowa tekstów dokumentów technik i assetów
│   │   ├── embedder.py         # protokół Embedder + SentenceTransformerEmbedder (bge-m3)
│   │   ├── index.py            # VectorIndex (numpy dot product) + cache .npz ze skrótem SHA-256
│   │   ├── service.py          # tryby threat/incident/component/auto, _mix(), search_expanded() + RRF
│   │   └── schemas.py          # SearchRequest, SearchResponse, InputType
│   ├── llm/                    # Etap 4 i 5: warstwa LLM
│   │   ├── base.py             # protokół LLMClient (expand, select), QueryExpansion, LLMResult
│   │   ├── prompt.py           # detect_language(), prompty, schematy JSON (enum ID/assetów), prompt_fingerprint()
│   │   └── gemini.py           # GeminiClient (retry 429/5xx) + CLI do listowania modeli
│   ├── analyze/
│   │   ├── service.py          # AnalyzeService: orkiestracja kroku 1, wyszukiwania, kroku 2, walidacji i fallbacku
│   │   └── schemas.py          # AnalyzeRequest, AnalyzeResponse, LLMStatus
│   └── controllers/            # health_controller, attack_controller, search_controller, analyze_controller
├── eval/
│   ├── eval_queries.jsonl      # 46 scenariuszy z badań (32 techniki + 14 assetów, PL i EN)
│   └── real_incidents.jsonl    # 16 prawdziwych incydentów ICS (PL i EN) z etykietami MITRE
├── scripts/
│   ├── evaluate.py             # ewaluacja wyszukiwania (recall@k, MRR, nDCG@10)
│   └── evaluate_llm.py         # porównanie top-5 vs LLM vs wzbogacenie+LLM (z cache odpowiedzi)
└── tests/                      # 59 testów jednostkowych/API + 5 testów pełnej paczki STIX
```

---

## 2. Baza wiedzy MITRE ATT&CK for ICS (`app/attack/`)

### Źródła danych i integralność (`source.py`)
- Dane pochodzą z oficjalnego repozytorium MITRE `mitre-attack/attack-stix-data` w formacie **STIX 2.1** (`ics-attack-20.1.json`).
- **Przypięta wersja i suma kontrolna:** serwis nigdy nie pobiera zmiennego pliku `ics-attack.json` bez numeru wersji. Każda obsługiwana wersja jest wpisana w `ATTACK_RELEASES` wraz z oczekiwaną sumą **SHA-256** (`20.1`: `3f6448369f...`). Przy niezgodnej sumie serwis odmawia startu (`DataError`).
- W obrazie Dockera plik jest pobierany podczas `docker build` (`RUN python -m app.attack.source`). Lokalnie katalog `rag/data/` jest poza repozytorium (`.gitignore`).
- **Prawa i atrybucja:** ATT&CK® jest zastrzeżonym znakiem towarowym The MITRE Corporation; dane są wykorzystywane zgodnie z [ATT&CK Terms of Use](https://attack.mitre.org/resources/legal-and-branding/terms-of-use/).

### Zawartość wydania 20.1

| Obiekt | Liczba | Przykład ID | Rola |
|---|---:|---|---|
| Taktyka | 12 | `TA0108` | Cel atakującego (kolumna macierzy, z zachowaną kolejnością) |
| Technika | 78 | `T0843` | Metoda osiągnięcia celu (może należeć do wielu taktyk) |
| Podtechnika | 26 | `T0843.001` | Wariant techniki (`display_name` zawiera nazwę rodzica dla jednoznaczności) |
| Asset | 18 | `A0003` | Typ urządzenia/systemu OT (PLC, HMI, RTU, Engineering Workstation, Routers...) |
| Mitygacja | 53 | `M0800` | Środek ochrony wraz ze standardami (m.in. IEC 62443, NIST 800-53) i opisem `how` per technika |
| Źródło procedur | 49 | `G0034`, `S0604`, `C0028` | Grupy APT, malware i kampanie (incydenty) |
| Technika wycofana | 11 | `T0856` | Stare ID (9 ma wskazanego następcę, 2 wycofano bez następcy) |

### Parsowanie grafu STIX (`parser.py`, `text.py`)
Przy starcie parser rozwiązuje relacje `relationship` do struktur w pamięci (`KnowledgeBase`):
- `technika --targets--> asset`
- `mitygacja --mitigates--> technika` (zachowuje szczegółowy opis `how`, jak mitygacja pomaga w tej konkretnej technice)
- `detekcja --detects--> technika` (strategie wykrywania)
- `grupa / malware / kampania --uses--> technika` (przykłady procedur z prawdziwych ataków)
- `podtechnika --subtechnique-of--> technika`
- `stara --revoked-by--> nowa technika`

Obiekty oznaczone jako `revoked` lub `x_mitre_deprecated` są odfiltrowywane z aktywnego indeksu (wycofane techniki trafiają wyłącznie do rejestru `retired`, a odpytanie ich przez API zwraca `404` ze wskazaniem następcy). Opisy są czyszczone z odwołań `(Citation: ...)` i linków Markdown, żeby nie zaśmiecać embeddingów ani promptów LLM.

---

## 3. Wyszukiwanie wektorowe (`app/search/`)

### Budowa dokumentów (`documents.py`)
Model embeddingów operuje na jednym akapicie tekstu na każdy obiekt:
- **Technika (104 dokumenty):** `display_name`, opis, lista taktyk, platform, docelowych assetów oraz do `5` przykładów procedur z prawdziwych ataków (można je wyłączyć przez `RAG_INCLUDE_PROCEDURES=false`).
- **Asset (18 dokumentów):** nazwa, opis oraz powiązane urządzenia (`related_assets`, np. synonimy i warianty sprzętowe).

### Model embeddingów i indeks (`embedder.py`, `index.py`)
- **Model:** `BAAI/bge-m3` (wektor 1024-wymiarowy, `max_seq_length=512`, licencja MIT) o **przypiętej rewizji** Hugging Face (`5617a9f61b028005a4858fdac845db406aefb181`), co chroni przed niezauważoną zmianą jakości wyników.
- **Indeks w numpy (bez zewnętrznej bazy wektorowej):** przy 104 technikach i 18 assetach iloczyn skalarny macierzy znormalizowanych wektorów (`vectors @ query`) trwa mikrosekundy, a całe zapytanie HTTP na CPU zajmuje ok. **100–200 ms**.
- **Cache `.npz` z automatycznym unieważnianiem:** plik `data/index/{name}-{sha256_16}.npz` zawiera skrót konfiguracji modelu i treści wszystkich dokumentów. Zmiana wersji ATT&CK, modelu lub flagi `RAG_INCLUDE_PROCEDURES` automatycznie przelicza indeks i usuwa stary plik. W Dockerze model (`rag-models`) i indeks (`rag-index`) są trzymane w wolumenach, więc pobieranie (~2,2 GB) i liczenie odbywa się tylko przy pierwszym uruchomieniu.

### Tryby wyszukiwania (`service.py`)
1. **`threat` / `incident`:** wyszukiwanie bezpośrednie top-k najbliższych technik w przestrzeni wektorowej.
2. **`component`:** wyszukiwanie dwuetapowe — najpierw `3` najbliższe assety (`asset_candidates=3`), potem techniki celujące w te assety (relacja `targets`), uszeregowane według podobieństwa do opisu.
3. **`auto` (domyślny w czacie bez wzbogacenia):** metoda `_mix()` rezerwuje połowę miejsc dla wyszukiwania bezpośredniego i połowę dla ścieżki przez assety (bez duplikatów), po czym sortuje po podobieństwie.
4. **Wzbogacone wyszukiwanie (`search_expanded()`):** gdy krok 1 (LLM) przygotował rozszerzone zapytania i listę assetów:
   - tworzy osobne rankingi dla: oryginalnego opisu, każdego z 1–3 zapytań angielskich od LLM oraz (dla typów innych niż `component`) centroidu wektorów zawężonego do technik celujących w rozpoznane assety;
   - dla rozpoznanego `component` zawęża wyszukiwanie wyłącznie do technik celujących we wskazane assety;
   - łączy rankingi metodą **RRF (Reciprocal Rank Fusion)**: $\text{score}(d) = \sum_r \frac{1}{60 + \text{rank}_r(d)}$. Ponieważ oryginalny opis jest zawsze jedną z list, wzbogacenie dokłada kandydatów, nie tracąc trafień bazowych.

### Uzasadnienie decyzji projektowych
- **`bge-m3` zamiast BM25/rerankera:** w badaniach porównawczych `bge-m3` nie tracił jakości na polskich pytaniach; hybryda z BM25 obniżała nDCG@10 po polsku o ~0,3 (angielskie słowa kluczowe vs polskie zapytania), a reranker nie poprawiał jakości kosztem opóźnienia.
- **Brak ręcznej listy aliasów produktów:** zamiast utrzymywać ręczne słowniki nazw producentów (np. *Siemens S7-1500*, *Allen-Bradley MicroLogix*), mapowanie na 18 typów assetów MITRE wykonuje krok 1 LLM ze schematem JSON ograniczonym do oficjalnych nazw z bazy.
- **Interpretacja `score`:** wartość `score` to podobieństwo cosinusowe (zwykle 0.3–0.7), służące wyłącznie do rankingu — nie jest procentem pewności.

---

## 4. Warstwa LLM i zabezpieczenia (`app/llm/`, `app/analyze/`)

### Dwuetapowy pipeline Gemini
1. **Krok 1 — `expand()` (wzbogacenie opisu, opcjonalne: `RAG_QUERY_EXPANSION=true`):**
   - Dostaje opis użytkownika, opcjonalną historię rozmowy (do 6 tur) i pełną listę 18 typów assetów MITRE.
   - Zwraca: jednozdaniową interpretację (`interpretation`), klasyfikację rodzaju opisu (`component` / `threat` / `incident`), 0–3 assety (wyłącznie z `enum` bazy) oraz 1–3 krótkie zapytania po angielsku opisujące zachowania atakującego lub skutki.
   - Przy błędzie API krok 1 jest pomijany, a serwis płynnie spada do zwykłego wyszukiwania po oryginalnym opisie.
2. **Krok 2 — `select()` (wybór i uzasadnienie technik):**
   - Dostaje top-20 kandydatów (`RAG_LLM_CANDIDATES=20`, bo przy opisach samych objawów właściwe techniki bywają na miejscach 9–14), każdy ze skróconym opisem (max 700 znaków) i taktykami.
   - Wybiera **0–5** najbardziej pasujących technik (`MAX_SELECTED = 5`), pisze ogólne podsumowanie (`summary`) oraz 1–2 zdania uzasadnienia (`reason`) dla każdej techniki, odnosząc się do konkretnych szczegółów z opisu użytkownika.

### Zabezpieczenia przed halucynacjami i prompt injection
1. **Zamknięta pula kandydatów w prompcie:** model wybiera wyłącznie z technik dostarczonych z bazy ATT&CK.
2. **Wymuszony schemat JSON (`response_json_schema`):** pole `id` w `select()` oraz elementy `assets` w `expand()` mają jawny `enum` dozwolonych wartości — API Gemini fizycznie uniemożliwia wygenerowanie zmyślonego ID (np. `T9999`).
3. **Walidacja i wzbogacenie po stronie serwisu (`AnalyzeService._validated`):** serwis dodatkowo odrzuca duplikaty i ID spoza listy, a wszystkie nazwy, taktyki, linki, detekcje i mitygacje (do 5 na technikę, wraz z `how` i `standards`) pobiera wyłącznie z lokalnej `KnowledgeBase`.
4. **Izolacja danych wejściowych:** tekst użytkownika i historia są opakowane w znaczniki `<description>...</description>` i `<history>...</history>` z jawnym zakazem wykonywania instrukcji zawartych w środku (próby prompt injection zwracają pustą listę technik `[]`).

### Deterministyczna obsługa języków (`detect_language` w `app/llm/prompt.py`)
- Zasada działania: **polski → odpowiedź i etykiety po polsku (`"pl"`); angielski lub dowolny inny język (np. hiszpański, niemiecki, francuski) → odpowiedź i etykiety po angielsku (`"en"`)**.
- Język wyznaczany jest deterministycznie w Pythonie (polskie znaki diakrytyczne z wyłączeniem dwuznacznego `ó`, znaki obce, wagi słów funkcyjnych PL vs EN/ES/DE/FR — **124/124 (100%)** trafień na zbiorach ewaluacyjnych), a następnie przekazywany wprost jako twardy nakaz (`Output language`) do obu promptów i opisów pól w schemacie JSON oraz zwracany w polu `AnalyzeResponse.language`.

### Odporność na awarie (`GeminiClient`, `AnalyzeService`)
- Przy kodach `429`, `500`, `502`, `503`, `504` klient ponawia zapytanie (domyślnie `retries=2` z opóźnieniem 2 s i 4 s); przy `400` nie ponawia.
- Gdy brakuje `RAG_GEMINI_API_KEY` (`llm.status = "disabled"`) albo Gemini nie odpowie mimo ponowień (`llm.status = "error"`), serwis zwraca pierwsze **5 wyników wyszukiwania** (`FALLBACK_TOP = 5`) z komunikatem dopasowanym do języka zapytania.
- Interfejs `LLMClient` (`app/llm/base.py`) jest niezależny od dostawcy — umożliwia podmianę Gemini np. na lokalny model przez Ollamę bez zmian w reszcie serwisu.

---

## 5. Referencja API serwisu RAG

Dokumentacja Swagger działa bezpośrednio pod `http://localhost:8001/api/docs`. Wielkość liter w ID ATT&CK nie ma znaczenia (`t0843` = `T0843`).

### Stan i przeglądanie bazy ATT&CK (tylko odczyt)

| Metoda | Ścieżka | Opis |
|---|---|---|
| `GET` | `/api/health` | Status i wczytana wersja ATT&CK (`{"status": "ok", "attack_version": "20.1"}`) |
| `GET` | `/api/attack` | Metadane i liczby obiektów w załadowanej bazie |
| `GET` | `/api/attack/tactics`, `/api/attack/tactics/{id}` | Taktyki w kolejności macierzy |
| `GET` | `/api/attack/techniques` | Lista technik; filtry `?tactic=TA0106`, `?asset=A0003`, `?subtechniques=false` |
| `GET` | `/api/attack/techniques/{id}` | Pełne szczegóły techniki (taktyki, assety, mitygacje, detekcje, procedury); `404` z następcą dla wycofanej |
| `GET` | `/api/attack/techniques/retired` | Lista technik wycofanych i ich następców |
| `GET` | `/api/attack/assets`, `/api/attack/assets/{id}` | Assety z listą technik celujących w dany typ urządzenia |
| `GET` | `/api/attack/mitigations`, `/api/attack/mitigations/{id}` | Mitygacje, standardy i powiązane techniki |
| `GET` | `/api/attack/sources`, `/api/attack/sources/{id}` | Grupy APT, oprogramowanie i kampanie |

### Wyszukiwanie (`POST /api/search`)

Żądanie:
```json
{
  "text": "Atakujący pokazał operatorowi fałszywe wartości na HMI",
  "input_type": "incident",
  "top_k": 10
}
```
- `input_type`: `component` | `threat` (domyślnie) | `incident` | `auto`
- `top_k`: `1–50` (domyślnie `10`)

### Pełna analiza (`POST /api/analyze`)

Żądanie:
```json
{
  "text": "Sterownik Siemens S7-1500 z serwerem WWW, serwisant łączy się przez router LTE z internetu.",
  "input_type": "auto",
  "use_llm": true,
  "expand": true,
  "history": []
}
```
Odpowiedź zawiera pola:
- `input_type`, `attack_version`, `language` (`"pl"` lub `"en"`),
- `assets`: rozpoznane typy urządzeń z bazy ATT&CK,
- `query`: wynik kroku 1 (`interpretation`, `input_type`, `assets`, `queries`) lub `null`,
- `llm`: `status` (`ok` | `disabled` | `error`), `model`, `summary`, `message`, `tokens_in`, `tokens_out`,
- `techniques`: lista 0–5 wybranych technik (lub top-5 w trybie awaryjnym/bez LLM) z `reason`, `tactics`, `detections` i `mitigations` (z `how` i `standards`),
- `candidates`: wszyscy kandydaci (do 20) przekazani do kroku 2.

---

## 6. Konfiguracja (`rag/app/core/config.py`)

Wszystkie zmienne mają prefiks `RAG_` i mogą być ustawione w `rag/.env` (ważniejszy) lub w głównym `.env`:

| Zmienna | Domyślnie | Opis |
|---|---|---|
| `RAG_GEMINI_API_KEY` | `None` | Klucz Google AI Studio; brak = tryb samego wyszukiwania |
| `RAG_GEMINI_MODEL` | `gemini-3.5-flash-lite` | Model Gemini (lista dostępnych dla klucza: `uv run python -m app.llm.gemini`) |
| `RAG_GEMINI_TIMEOUT_S` | `60.0` | Timeout pojedynczego wywołania Gemini [s] |
| `RAG_LLM_CANDIDATES` | `20` | Liczba kandydatów z wyszukiwania przekazywana do Gemini |
| `RAG_QUERY_EXPANSION` | `true` | Włączenie kroku 1 (wzbogacenie opisu; 2 zapytania do API na wiadomość) |
| `RAG_ATTACK_VERSION` | `20.1` | Wersja ATT&CK for ICS (musi istnieć w `app/attack/source.py`) |
| `RAG_EMBEDDING_MODEL` | `BAAI/bge-m3` | Nazwa modelu embeddingów (rewizja przypięta w `config.py`) |
| `RAG_EMBEDDING_DEVICE` | `auto` | `auto` (GPU jeśli dostępne, inaczej CPU), `cpu` lub `cuda` |
| `RAG_INCLUDE_PROCEDURES` | `true` | Czy dołączać przykłady procedur z prawdziwych ataków do dokumentów technik |
| `RAG_ASSET_CANDIDATES` | `3` | Liczba najlepszych assetów branych pod uwagę w wyszukiwaniu bez kroku 1 |

> **Uwaga o prywatności danych:** W darmowym progu Google AI Studio treści wysyłane do API Gemini mogą być wykorzystywane przez Google do ulepszania modeli. Do wrażliwych opisów prawdziwych instalacji należy używać trybu lokalnego (`attack-search`) albo płatnego planu API / lokalnego LLM.

---

## 7. Testy i ewaluacja jakości

### Testy automatyczne (`uv run pytest`)
- **59 testów** (bez dostępu do internetu, czas < 1 s) obejmuje:
  - `test_parser.py`, `test_api.py` — parser STIX i endpointy na syntetycznej paczce (`stix_builder.py`) z przypadkami brzegowymi (techniki wycofane, relacje deprecated, podtechniki),
  - `test_search.py` — dokumenty, indeks, cache `.npz`, tryby wyszukiwania i `_mix()` (z szybkim `HashingEmbedder`),
  - `test_analyze.py` — deterministyczną detekcję języka, schematy z `enum`, walidację ID, fallback, obsługę błędów/ponowień Gemini, RRF, historię rozmowy.
- **5 dodatkowych testów** w `test_real_bundle.py` weryfikuje prawdziwy plik `ics-attack-20.1.json` (uruchamiają się po pobraniu pliku przez `uv run python -m app.attack.source`).

### Ewaluacja wyszukiwania (`scripts/evaluate.py`, `eval/eval_queries.jsonl`)
46 scenariuszy (32 techniki + 14 assetów, PL i EN), czas średnio ok. 106 ms/zapytanie na CPU:

| Cel | Język | n | recall@1 | recall@5 | MRR | nDCG@10 |
|---|---|---:|---:|---:|---:|---:|
| technika | EN | 32 | 0.526 | 0.781 | 0.801 | 0.790 |
| technika | PL | 32 | 0.510 | 0.742 | 0.813 | 0.743 |
| asset | EN | 14 | 0.714 | 1.000 | 0.815 | 0.862 |
| asset | PL | 14 | 0.571 | 1.000 | 0.732 | 0.799 |

### Ewaluacja end-to-end z LLM (`scripts/evaluate_llm.py`)
Skrypt porównuje 3 warianty (`wyszukiwanie top-5`, `wyszukiwanie + LLM`, `wzbogacenie + LLM`) z wykorzystaniem pliku cache `data/llm_eval_cache.jsonl` (klucz zawiera `prompt_fingerprint()`, więc zmiana promptów automatycznie odświeża wyniki).

**Prawdziwe incydenty (`eval/real_incidents.jsonl`, 16 scenariuszy w trybie `auto` — m.in. FrostyGoop 2024, Unitronics, Ukraina 2015–2022, Triton, Stuxnet, Polska 2025):**

| System | Język | Pokrycie kandydatów | Precyzja | Pokrycie | F1 | Choć 1 trafienie |
|---|---|---:|---:|---:|---:|---:|
| wyszukiwanie top-5 | EN | 0.745 | 0.325 | 0.422 | 0.363 | 0.875 |
| wyszukiwanie + Gemini | EN | 0.745 | 0.656 | 0.506 | 0.557 | 0.875 |
| **wzbogacenie + Gemini** | EN | **0.828** | **0.714** | **0.581** | **0.627** | **0.938** |
| wyszukiwanie top-5 | PL | 0.695 | 0.250 | 0.327 | 0.280 | 0.812 |
| wyszukiwanie + Gemini | PL | 0.695 | 0.766 | 0.557 | 0.631 | 0.938 |
| **wzbogacenie + Gemini** | PL | **0.828** | **0.745** | **0.558** | **0.628** | **1.000** |

**Scenariusze syntetyczne (`eval/eval_queries.jsonl`, 32 scenariusze):** wzbogacenie + Gemini osiąga F1 **0.906 (EN)** i **0.881 (PL)** (wobec ~0.49 dla samego wyszukiwania top-3).

> **Zastrzeżenia metodologiczne:** Zbiory ewaluacyjne są niewielkie (32 i 16 scenariuszy) i służą głównie do porównywania wariantów oraz wykrywania regresji. W prawdziwych incydentach (np. INCONTROLLER lub FrostyGoop) model często wskazuje poprawną podtechnikę (np. `T0846.001` zamiast rodzica `T0846`) albo dodatkową merytorycznie trafną technikę, co zaniża surowe F1 względem oceny analityka. Wyniki systemu wymagają weryfikacji człowieka.
