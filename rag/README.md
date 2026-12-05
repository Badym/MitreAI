# Serwis RAG MitreAI

Osobny serwis, który zna MITRE ATT&CK for ICS i wyszukuje techniki pasujące do opisu komponentu, zagrożenia
albo incydentu. Backend czatu woła go przez HTTP (`POST /api/analyze`).

| Etap | Stan |
|---|---|
| 1. Dane ATT&CK: pobranie przypiętej wersji, parser, baza wiedzy w pamięci, API do przeglądania | zrobione |
| 2. Wyszukiwanie: embeddingi bge-m3, `POST /api/search`, ścieżka przez assety dla komponentów | zrobione |
| 3. Podpięcie do czatu: kontener `rag` w docker-compose, `RagProvider` w backendzie, karty technik we frontendzie, tryb `auto` | zrobione |
| 4. Warstwa LLM: Gemini wybiera i uzasadnia techniki, `POST /api/analyze`, walidacja ID, plan awaryjny | zrobione |
| Wzbogacenie opisu: Gemini przeformułowuje opis przed wyszukiwaniem (Gemini -> wyszukiwanie -> Gemini), prawdziwe incydenty w ocenie | zrobione |

## Uruchomienie bez Dockera

Wymagany [uv](https://docs.astral.sh/uv/). Polecenia z katalogu `rag/`:

```bash
uv sync                                  # zależności
uv run python -m app.attack.source       # pobiera ics-attack-20.1.json do data/ i sprawdza SHA-256
uv run uvicorn app.main:app --port 8001  # serwis
uv run pytest                            # testy
uv run ruff check . && uv run ruff format --check .
uv run python -m scripts.evaluate eval/eval_queries.jsonl              # ocena wyszukiwania
uv run python -m scripts.evaluate_llm eval/eval_queries.jsonl          # 3 warianty: bez LLM, z LLM, ze wzbogaceniem
uv run python -m scripts.evaluate_llm eval/real_incidents.jsonl --auto # to samo na prawdziwych incydentach
uv run python -m scripts.evaluate_llm eval/real_incidents.jsonl --auto --details  # + co wybrano, czego brakuje, co zbędne
uv run python -m app.llm.gemini                                    # modele Gemini dostępne dla klucza
```

Konfiguracja: skopiuj `.env.example` do `.env`. Jedyne pole do uzupełnienia to `RAG_GEMINI_API_KEY`
(bez niego działa samo wyszukiwanie).

Dokumentacja API z możliwością wywołania: http://localhost:8001/api/docs

Pierwszy start pobiera model `BAAI/bge-m3` z Hugging Face (ok. 2.2 GB, do `~/.cache/huggingface`) i liczy
indeks (na CPU 2-3 minuty). Kolejne starty wczytują jedno i drugie z dysku (ok. 25 s, głównie wczytanie
modelu). Gdy model jest już pobrany, `HF_HUB_OFFLINE=1` wyłącza sprawdzanie wersji w internecie przy starcie.

## Wyszukiwanie (etap 2)

### Jak to działa

```
                       raz, przy starcie                                przy każdym pytaniu
ATT&CK (etap 1) --> dokumenty tekstowe --> bge-m3 --> indeks .npz      pytanie --> bge-m3 --> wektor
                    (104 techniki,                    (macierz                                  |
                     18 assetów)                       wektorów)  <-- porównanie (cosinus) <---'
                                                                         |
                                                                         v
                                                             najbardziej podobne techniki
```

1. **Dokumenty** (`app/search/documents.py`). Model widzi tylko tekst, więc każdą technikę opisujemy
   akapitem: nazwa, opis, taktyki, platformy, assety i do 5 przykładów z prawdziwych ataków.
   Każdy asset: nazwa, opis, powiązane urządzenia.
2. **Embedder** (`app/search/embedder.py`). `BAAI/bge-m3` zamienia tekst na wektor 1024 liczb. Teksty o
   podobnym znaczeniu dają podobne wektory, także między językami: polskie pytanie trafia w angielski
   opis techniki. Rewizja modelu jest przypięta w konfiguracji.
3. **Indeks** (`app/search/index.py`). Macierz wektorów wszystkich dokumentów, zapisana w
   `data/index/*.npz`. Nazwa pliku zawiera skrót z modelu i treści dokumentów, więc po zmianie danych,
   modelu albo budowy tekstu indeks liczy się sam od nowa.
4. **Szukanie** (`app/search/service.py`). Pytanie zamieniamy na wektor i liczymy podobieństwo do
   każdego dokumentu (iloczyn skalarny wektorów o długości 1 = cosinus kąta między nimi).
   - `threat`, `incident`: top-k najpodobniejszych technik.
   - `component`: najpierw 3 najpodobniejsze assety, potem techniki, które według ATT&CK w nie celują
     (relacja `targets`), uszeregowane według podobieństwa do pytania.

### Endpoint

`POST /api/search`

```json
{"text": "Atakujący pokazał operatorowi fałszywe wartości na HMI", "input_type": "incident", "top_k": 10}
```

| Pole | Wartości |
|---|---|
| `text` | opis, 1-20 000 znaków, po polsku lub angielsku |
| `input_type` | `component` (urządzenie), `threat` (możliwy atak, domyślnie), `incident` (co się stało) |
| `top_k` | 1-50, domyślnie 10 |

Odpowiedź: `assets` (tylko dla `component`) i `techniques`: ID, nazwa, link, taktyki, `score`, a dla
komponentu `matched_assets`. Szczegóły techniki (mitygacje, przykłady) są pod `/api/attack/techniques/{id}`.

`score` to podobieństwo (cosinus, w praktyce 0.3-0.7), **nie prawdopodobieństwo**. 0.55 nie znaczy „55%
pewności”. Służy do kolejności; progi „pewne / możliwe” można ustalić dopiero na zweryfikowanym zbiorze.

### Dlaczego tak (decyzje z badań w `mitre-attack-ai-research`)

| Decyzja | Powód |
|---|---|
| bge-m3 | najlepszy z 5 porównanych modeli i jedyny bez spadku jakości po polsku; licencja MIT, działa lokalnie |
| bez BM25 (wyszukiwania po słowach) | w hybrydzie obniżało nDCG@10 po polsku o ok. 0.3: angielskie słowa kluczowe nie pasują do polskich pytań |
| bez rerankera | przy bge-m3 nic nie dodawał, po polsku szkodził, a to drugi model i dłuższy czas odpowiedzi |
| bez bazy wektorowej | ok. 120 wektorów: mnożenie macierzy w numpy trwa mikrosekundy |
| bez tłumaczenia PL->EN | bge-m3 jest wielojęzyczny; tłumaczenie to dodatkowy krok, który może przekręcić termin |
| komponent przez assety | opis urządzenia nie opisuje ataku; ATT&CK sam mówi, które techniki dotyczą danego typu urządzenia |
| 3 assety, nie 1 | pierwszy asset jest trafny w 57-71% przypadków, w pierwszej piątce praktycznie zawsze |
| przykłady ataków w dokumentach | podniosły nDCG@10 z ok. 0.69 do 0.78 (EN), ale zysk może być zawyżony, bo scenariusze testowe mogły być do nich podobne; wyłącza je `RAG_INCLUDE_PROCEDURES=false` |
| PyTorch CPU | mniejszy obraz, działa wszędzie; zapytanie na CPU ok. 0.2 s |

### Jakość (2026-12-02)

46 scenariuszy z badań (`eval/eval_queries.jsonl`, kopia z `mitre-attack-ai-research/data/eval/`), każdy po angielsku i
polsku, `uv run python -m scripts.evaluate ...`:

| Cel | Język | n | recall@1 | recall@5 | MRR | nDCG@10 | Badania: nDCG@10 lub recall@1 |
|---|---|---:|---:|---:|---:|---:|---:|
| technika | EN | 32 | 0.526 | 0.781 | 0.801 | 0.790 | 0.784 |
| technika | PL | 32 | 0.510 | 0.742 | 0.813 | 0.743 | 0.729 |
| asset | EN | 14 | 0.714 | 1.000 | 0.815 | 0.862 | recall@1 0.714 |
| asset | PL | 14 | 0.571 | 1.000 | 0.732 | 0.799 | recall@1 0.571 |

Wyniki zgadzają się z badaniami, czyli przeniesienie nic nie popsuło. Zbiór jest mały, syntetyczny i
niezweryfikowany: to kontrola regresji, nie miara jakości produktu.

### Znane ograniczenia (sprawdzone ręcznie)

- **Objawy zamiast działań atakującego.** „Operator widział na HMI normalne odczyty, a zawór sam się
  otworzył” daje płaskie wyniki (ok. 0.47 dla wszystkiego). Pasujące techniki (Manipulation of View,
  Reporting Message, Manipulation of Control) są dopiero na miejscach 9-14. Gdy to samo opisać od strony
  atakującego („pokazał fałszywe wartości na HMI i wysłał polecenie otwarcia zaworu”), Reporting Message
  jest pierwsza. Dokumenty ATT&CK są pisane z perspektywy atakującego. Rozwiązuje to warstwa LLM
  (etap 4): dostaje top-20 i w tym przykładzie wybrała techniki z miejsc 14 i 11.
- **Same nazwy produktów.** „Sterownik Siemens S7-1500” nie trafia w PLC nawet w top-5, bo w opisach
  assetów ATT&CK nie ma nazw produktów. Opis funkcji („wykonuje logikę sterowania, czyta czujniki”)
  działa. Aliasów assetów (nazwy produktów) świadomie nie dodajemy: lista wymagałaby ręcznej weryfikacji
  i utrzymania. Dotyczy samego wyszukiwania (`attack-search`); z wzbogaceniem opisu Gemini zamienia
  nazwę produktu na typ urządzenia (niżej: „Wzbogacenie opisu”).
- **Opis kilku urządzeń naraz** („sterownik programowany z laptopa inżyniera”) przesuwa wynik w stronę
  tego, które ma więcej słów w opisie (tu: Workstation).

## Wyszukiwanie + LLM (etap 4)

### Jak to działa

```
opis --> wyszukiwanie (etap 2): 20 kandydatów --> Gemini: wybór 1-5 + uzasadnienie --> walidacja --> odpowiedź
                                                       |  nie odpowiada / brak klucza       ^
                                                       '-----> 5 pierwszych wyników -------'
```

1. **Kandydaci.** Wyszukiwanie zwraca 20 technik (`RAG_LLM_CANDIDATES`), nie 10: przy opisach objawów
   właściwe techniki bywają na miejscach 9-14.
2. **Prompt** (`app/llm/prompt.py`). Model dostaje opis użytkownika (oznaczony `<opis>...</opis>` jako
   dane, nie polecenia) i listę kandydatów z naszej bazy: ID, nazwa, taktyki, opis skrócony do ok. 700
   znaków. Ma wybrać 1-5 pasujących (albo żadnej) i uzasadnić każdą w języku użytkownika.
3. **Wymuszony format.** Odpowiedź musi pasować do schematu JSON (`response_json_schema`), w którym pole
   `id` ma listę dozwolonych wartości: tylko ID kandydatów. Model nie może zwrócić zmyślonego ID.
4. **Walidacja** (`app/analyze/service.py`). Serwis i tak odrzuca ID spoza kandydatów i powtórzenia.
   Nazwy, taktyki, linki i mitygacje bierze z bazy ATT&CK. Od modelu pochodzi tylko wybór i uzasadnienie.
5. **Plan awaryjny.** Gdy nie ma klucza albo Gemini nie odpowie (po 2 ponownych próbach przy
   przeciążeniu lub limicie), odpowiedź zawiera 5 pierwszych wyników wyszukiwania i `llm.status` =
   `disabled` albo `error` z komunikatem dla użytkownika. Czat nigdy nie zostaje bez odpowiedzi.

Interfejs `LLMClient` (`app/llm/base.py`) ma jedną metodę `select()`. Gemini (`app/llm/gemini.py`) to jedna
implementacja; lokalny model (np. Bielik przez Ollamę) albo NVIDIA to kolejne klasy.

### Endpoint

`POST /api/analyze`, ciało jak w `/api/search` bez `top_k`:

```json
{"text": "Operator widział na HMI normalne odczyty, a zawór sam się otworzył.", "input_type": "incident"}
```

Odpowiedź:

| Pole | Zawartość |
|---|---|
| `llm` | `status` (`ok` / `disabled` / `error`), `model`, `summary` (ogólna ocena), `message` (gdy nie `ok`), tokeny |
| `techniques` | wynik dla użytkownika: wybrane techniki z `reason` (uzasadnienie) i `mitigations` (do 5, z bazy) |
| `candidates` | wszyscy kandydaci z wyszukiwania, których widział model |
| `assets` | rozpoznane assety (dla `component`) |

### Model i darmowy próg

- Domyślnie `gemini-3.5-flash-lite` (`RAG_GEMINI_MODEL`). 2026-12-02 był dostępny w darmowym progu i
  odpowiadał w ok. 1-2 s; `gemini-3.8-flash` i `gemini-4-hydrogen` zwracały 503 (przeciążenie), a
  `gemini-2.5-flash` nie jest już dostępny dla nowych kont. Listę modeli dla klucza pokazuje
  `uv run python -m app.llm.gemini`.
- Zapytanie zużywa ok. 3 200 tokenów (prawie wszystko to opisy 20 kandydatów).
- Limity darmowego progu są ustawiane per projekt Google i się zmieniają; aktualne pokazuje Google AI
  Studio. Po przekroczeniu serwis przechodzi na plan awaryjny.
- **Dane:** w darmowym progu Google może używać wysłanych treści do ulepszania modeli. Nie wysyłać opisów
  prawdziwych instalacji; do tego potrzebny jest płatny próg albo lokalny model.

### Jakość (2026-12-02)

`uv run python -m scripts.evaluate_llm ...`: 32 scenariusze zagrożeń i incydentów z badań, PL i EN.
Porównanie zbioru zwróconych technik z poprawnymi odpowiedziami:

| System | Język | Precyzja | Pokrycie | F1 | Choć jedno trafienie | Średnio technik |
|---|---|---:|---:|---:|---:|---:|
| wyszukiwanie, top-3 | EN | 0.396 | 0.732 | 0.488 | 0.875 | 3 |
| wyszukiwanie, top-5 | EN | 0.263 | 0.781 | 0.376 | 0.906 | 5 |
| **wyszukiwanie + Gemini** | EN | **0.833** | **0.857** | **0.823** | **1.000** | 1.8 |
| wyszukiwanie, top-3 | PL | 0.396 | 0.716 | 0.485 | 0.875 | 3 |
| wyszukiwanie, top-5 | PL | 0.250 | 0.742 | 0.359 | 0.906 | 5 |
| **wyszukiwanie + Gemini** | PL | **0.862** | **0.885** | **0.847** | **1.000** | 1.8 |

Gemini zwraca mniej technik, prawie wszystkie trafne, i znajduje więcej poprawnych niż top-3, bo wybiera
z 20 kandydatów. Po polsku działa tak samo dobrze jak po angielsku.

Zastrzeżenia: zbiór jest mały (64 zapytania), syntetyczny i niezweryfikowany, a scenariusze mogły
powstać z pomocą LLM, co może sprzyjać innemu LLM. Jakości uzasadnień (czy są prawdziwe, a nie tylko
przekonujące) liczby nie mierzą; do tego potrzebna jest ocena przez ludzi na kilkudziesięciu odpowiedziach.

## Wzbogacenie opisu: Gemini -> wyszukiwanie -> Gemini

### Po co

Wyszukiwarka porównuje tekst z angielskimi opisami technik ATT&CK. Prawdziwe opisy są inne: potoczne,
po polsku, z nazwami produktów („Siemens S7-1500”, „router LTE”, „TeamViewer”) i objawami („kursor sam
się rusza”). Dlatego zanim zaczniemy szukać, Gemini przeformułowuje opis (krok 1), a dopiero potem
wybiera techniki (krok 2, jak w etapie 4).

```
opis --> Gemini (krok 1) --> wyszukiwanie z kilku zapytań --> 20 kandydatów --> Gemini (krok 2) --> odpowiedź
           |  jak rozumie opis, rodzaj opisu,                                     wybór 1-5 + uzasadnienie
           |  typy urządzeń z listy MITRE, 1-3 zapytania po angielsku
           '-- nie odpowiada: szukamy po samym opisie, jak bez tego kroku
```

### Jak to działa

1. **Krok 1** (`expand()` w `app/llm/gemini.py`, prompt `EXPAND_*` w `app/llm/prompt.py`). Model dostaje
   opis i listę 18 typów urządzeń z ATT&CK. Zwraca: jedno zdanie, jak rozumie opis (pokazywane w
   czacie), rodzaj opisu (`component` / `threat` / `incident`), do 3 typów urządzeń (schemat JSON
   pozwala tylko na nazwy z listy, więc „S7-1500” musi zamienić się w PLC) i 1-3 krótkie zapytania po
   angielsku, każde o jednym zachowaniu atakującego lub skutku. Model nie wybiera tu technik.
2. **Wyszukiwanie** (`search_expanded()` w `app/search/service.py`). Osobne listy wyników: oryginalny
   opis, każde zapytanie z kroku 1 i techniki celujące we wskazane urządzenia. Listy łączymy metodą RRF
   (reciprocal rank fusion): liczy się miejsce na każdej liście, a nie wartość podobieństwa, bo
   podobieństwa z różnych zapytań nie są porównywalne. Oryginalny opis jest zawsze jedną z list, więc
   wzbogacenie może dodać kandydatów, ale nie wyrzuci tych, które zwykłe wyszukiwanie miało wysoko.
3. **Krok 2** bez zmian (etap 4). W czacie (`input_type: auto`) dostaje rodzaj opisu oceniony w kroku 1.

Odpowiedź `/api/analyze` ma nowe pole `query` (`interpretation`, `input_type`, `assets`, `queries`);
`null`, gdy krok 1 był wyłączony albo się nie udał. Wyłączanie: `RAG_QUERY_EXPANSION=false` dla całego
serwisu albo `"expand": false` w żądaniu.

Koszt: dwa zapytania do Gemini na wiadomość zamiast jednego (krok 1 to ok. 600 tokenów), więc limit
darmowego progu kończy się dwa razy szybciej, a odpowiedź przychodzi kilka sekund później.

### Jakość (2026-12-03)

`uv run python -m scripts.evaluate_llm eval/...` porównuje trzy warianty. „Kandydaci” to część
poprawnych technik, która w ogóle jest wśród 20 kandydatów (tego, czego tam nie ma, krok 2 nie wybierze).

**Prawdziwe incydenty** (`eval/real_incidents.jsonl`, 16 scenariuszy, PL i EN, rodzaj opisu `auto` jak
w czacie): FrostyGoop (Lwów 2024), Unitronics (2023), wodociągi w USA (2026), wipery w polskiej
energetyce (2025), Ukraina 2015/2016/2022, Triton, Stuxnet, Norsk Hydro, Oldsmar, Maroochy,
INCONTROLLER, Fuxnet. Opisane językiem operatora albo artykułu, a nie MITRE; poprawne techniki to te,
które MITRE przypisało danemu incydentowi (pole `source`).

| System | Język | Kandydaci | Precyzja | Pokrycie | F1 | Choć jedno trafienie |
|---|---|---:|---:|---:|---:|---:|
| wyszukiwanie, top-5 | EN | 0.745 | 0.325 | 0.422 | 0.363 | 0.875 |
| wyszukiwanie + Gemini | EN | 0.745 | 0.656 | 0.506 | 0.557 | 0.875 |
| **wzbogacenie + Gemini** | EN | **0.828** | **0.714** | **0.581** | **0.627** | **0.938** |
| wyszukiwanie, top-5 | PL | 0.695 | 0.250 | 0.327 | 0.280 | 0.812 |
| wyszukiwanie + Gemini | PL | 0.695 | 0.766 | 0.557 | 0.631 | 0.938 |
| **wzbogacenie + Gemini** | PL | **0.828** | 0.745 | 0.558 | 0.628 | **1.000** |

**Scenariusze z badań** (`eval/eval_queries.jsonl`, 32 scenariusze, rodzaj opisu ze scenariusza):

| System | Język | Kandydaci | Precyzja | Pokrycie | F1 |
|---|---|---:|---:|---:|---:|
| wyszukiwanie + Gemini | EN | 0.940 | 0.833 | 0.857 | 0.823 |
| **wzbogacenie + Gemini** | EN | **0.974** | **0.927** | **0.919** | **0.906** |
| wyszukiwanie + Gemini | PL | 0.930 | 0.862 | 0.885 | 0.847 |
| **wzbogacenie + Gemini** | PL | **0.979** | 0.862 | **0.935** | **0.881** |

Wnioski: wzbogacenie głównie poprawia listę kandydatów (po polsku w incydentach z 0.70 do 0.83), a
przez to wynik końcowy; na żadnym zbiorze nie pogorszyło F1 w widoczny sposób (PL w incydentach: 0.631
i 0.628, czyli tyle samo). Prawdziwe incydenty są wyraźnie trudniejsze niż scenariusze z badań (F1 ok.
0.63 zamiast 0.9): opisują całe ataki z wieloma krokami, a odpowiedź ma najwyżej 5 technik. Sprawdzone
ręcznie: „Siemens S7-1500 z serwerem WWW, serwisant łączy się przez router LTE z internetu” daje PLC i
Routers oraz T0822, T0883, T0869; bez kroku 1 sama nazwa produktu nie prowadziła do PLC.

Zastrzeżenia: zbiory są małe (32 i 64 zapytania), poprawne odpowiedzi do incydentów to wybór z technik
przypisanych przez MITRE (opis nie zawsze zawiera wszystkie kroki), jedno uruchomienie na
`temperature=0` (Gemini i tak nie jest w pełni powtarzalny), a scenariusze i ocenę przygotował ten sam
zespół, który budował system.

## Dane

Źródło: oficjalne repozytorium MITRE [attack-stix-data](https://github.com/mitre-attack/attack-stix-data),
plik `ics-attack/ics-attack-<wersja>.json` w formacie STIX 2.1.

- **Wersja jest przypięta.** Domyślnie 20.1 (`RAG_ATTACK_VERSION`). Znane wersje i ich sumy SHA-256 są w
  `app/attack/source.py`. Serwis nie wystartuje z plikiem o innej sumie, więc wyniki zawsze dotyczą znanej
  wersji. Plik bez numeru (`ics-attack.json`) zmienia się przy każdym wydaniu MITRE i nie jest używany.
- **Plik nie jest w repozytorium** (`rag/data/` jest w `.gitignore`), pobiera się go poleceniem wyżej.
- ATT&CK® jest znakiem MITRE; dane są używane zgodnie z
  [ATT&CK Terms of Use](https://attack.mitre.org/resources/legal-and-branding/terms-of-use/).

### Co jest w ATT&CK for ICS 20.1

| Obiekt | Liczba | ID | Co to jest |
|---|---:|---|---|
| Taktyka | 12 | `TA0108` | **cel** atakującego, kolumna macierzy (Initial Access ... Impact) |
| Technika | 78 | `T0843` | **sposób** osiągnięcia celu; może należeć do kilku taktyk |
| Podtechnika | 26 | `T0843.001` | wariant techniki (od wersji 19) |
| Asset | 18 | `A0003` | typ urządzenia lub systemu: PLC, HMI, RTU, stacja inżynierska... |
| Mitygacja | 53 | `M0800` | środek ochrony, często z odwołaniem do IEC 62443 i NIST 800-53 |
| Źródło procedur | 49 | `G0034`, `S0604`, `C0028` | grupa APT, malware albo kampania (incydent) |
| Technika wycofana | 11 | `T0856` | stare ID; 9 ma następcę, 2 wycofano bez następcy |

### Jak plik STIX zamienia się w bazę wiedzy

Plik to lista obiektów. Powiązania są osobnymi obiektami `relationship`:

```
technika    --targets-->          asset           ("technika dotyczy PLC")
mitygacja   --mitigates-->        technika        (+ opis: jak konkretnie pomaga)
detekcja    --detects-->          technika
grupa / malware / kampania --uses--> technika     (+ opis: przykład procedury z prawdziwego ataku)
podtechnika --subtechnique-of-->  technika
stara       --revoked-by-->       nowa technika
```

`app/attack/parser.py` czyta to raz przy starcie i buduje `KnowledgeBase` (`app/attack/knowledge_base.py`):
słowniki obiektów kluczowane ID z ATT&CK, z relacjami już rozwiązanymi. Przy tym:

- pomija obiekty i relacje oznaczone jako `revoked` albo `x_mitre_deprecated`; wycofane techniki trafiają
  tylko na listę wycofanych, a zapytanie o nie zwraca 404 z nazwą następcy,
- czyści teksty z cytowań `(Citation: ...)` i linków Markdown (`app/attack/text.py`), bo te teksty pójdą
  do embeddingów i do LLM,
- zachowuje kolejność taktyk z macierzy i opis „jak mitygacja pomaga” osobno dla każdej techniki.

Kształt obiektów: `app/attack/models.py`.

## Endpointy (etap 1)

| Metoda | Ścieżka | Co zwraca |
|---|---|---|
| GET | `/api/health` | stan i wczytana wersja ATT&CK |
| GET | `/api/attack` | wersja, data i liczby obiektów |
| GET | `/api/attack/tactics`, `/api/attack/tactics/{id}` | taktyki w kolejności macierzy |
| GET | `/api/attack/techniques` | techniki; filtry `?tactic=TA0106`, `?asset=A0003`, `?subtechniques=false` |
| GET | `/api/attack/techniques/{id}` | technika z taktykami, assetami, mitygacjami, detekcjami i przykładami procedur |
| GET | `/api/attack/techniques/retired` | techniki wycofane i ich następcy |
| GET | `/api/attack/assets`, `/api/attack/assets/{id}` | assety z listą technik, które ich dotyczą |
| GET | `/api/attack/mitigations`, `/api/attack/mitigations/{id}` | mitygacje z technikami |
| GET | `/api/attack/sources`, `/api/attack/sources/{id}` | grupy, oprogramowanie, kampanie |

Wielkość liter w ID nie ma znaczenia (`t0843` = `T0843`). Błąd ma postać `{"detail": "komunikat po polsku"}`,
jak w backendzie.

## Struktura

```
rag/
├── app/
│   ├── attack/
│   │   ├── source.py          # przypięte wersje, pobieranie, sprawdzanie SHA-256
│   │   ├── parser.py          # STIX -> KnowledgeBase
│   │   ├── knowledge_base.py  # zapytania: technique(), techniques(tactic, asset), asset()...
│   │   ├── models.py          # Technique, Asset, Tactic, Mitigation...
│   │   └── text.py            # czyszczenie opisów
│   ├── search/
│   │   ├── documents.py       # tekst techniki / assetu, który widzi model
│   │   ├── embedder.py        # interfejs Embedder + bge-m3 przez sentence-transformers
│   │   ├── index.py           # macierz wektorów, szukanie, cache w .npz
│   │   ├── service.py         # threat / incident / component / auto; wzbogacone (RRF)
│   │   └── schemas.py         # SearchRequest, SearchResponse
│   ├── llm/
│   │   ├── base.py            # interfejs LLMClient (expand, select), QueryExpansion, Selection
│   │   ├── prompt.py          # prompty i schematy obu kroków (enum urządzeń, enum ID)
│   │   └── gemini.py          # klient Gemini z ponawianiem; lista modeli
│   ├── analyze/
│   │   ├── service.py         # krok 1 + wyszukiwanie + krok 2 + walidacja + plan awaryjny
│   │   └── schemas.py         # AnalyzeRequest, AnalyzeResponse
│   ├── controllers/           # endpointy
│   ├── core/                  # konfiguracja, błędy
│   ├── services.py            # składanie przy starcie: dane -> model -> indeksy -> wyszukiwarka -> LLM
│   ├── dependencies.py
│   └── main.py
├── scripts/
│   ├── evaluate.py            # ocena wyszukiwania
│   └── evaluate_llm.py        # bez LLM / z LLM / ze wzbogaceniem (z cache odpowiedzi)
├── eval/
│   ├── eval_queries.jsonl     # 46 scenariuszy z badań (PL i EN)
│   └── real_incidents.jsonl   # 16 prawdziwych incydentów ICS (PL i EN), techniki według MITRE
├── .env.example               # wzór konfiguracji
├── data/                      # plik ATT&CK i indeksy (poza repozytorium)
└── tests/
```

## Testy

- `test_parser.py`, `test_api.py`: na małym, ręcznie zbudowanym pliku STIX (`tests/stix_builder.py`) z
  przypadkami brzegowymi (technika wycofana z następcą i bez, relacja deprecated, podtechnika). Szybkie,
  nie potrzebują pobranych danych.
- `test_real_bundle.py`: na prawdziwym pliku 20.1 (liczby obiektów, Program Download, czystość wszystkich
  opisów, następcy wycofanych technik, odrzucenie pliku z inną sumą). Pomijane, gdy pliku nie pobrano.
- `test_search.py`: budowa dokumentów, indeks (kolejność wyników, zawężanie, cache i jego unieważnienie)
  i endpoint `/api/search`. Zamiast bge-m3 używa `HashingEmbedder` z `tests/fakes.py`, który porównuje
  wspólne słowa: testy sprawdzają logikę, a nie jakość modelu (od tego jest `scripts/evaluate.py`).
- `test_analyze.py`: prompt i schemat (enum = ID kandydatów), walidacja wyboru modelu (ID spoza listy,
  duplikaty), plan awaryjny (brak klucza, awaria), endpoint `/api/analyze` oraz klient Gemini z udawanym
  API Google (odczyt odpowiedzi, ponawianie przy 503, brak ponawiania przy 400, zły format). Krok 1:
  wzbogacenie trafia do wyszukiwania i wyboru, awaria kroku 1 nie psuje odpowiedzi, wyłączanie, łączenie
  list (RRF), odrzucanie urządzeń spoza listy. Żaden test nie łączy się z internetem.
