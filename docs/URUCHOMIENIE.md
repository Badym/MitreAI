# Jak uruchomić MitreAI

Ten dokument opisuje konfigurację środowiska, uruchamianie całości w Dockerze, pracę deweloperską lokalnie, testy automatyczne, ewaluację RAG oraz rozwiązywanie najczęstszych problemów.

---

## 1. Wymagania

| Scenariusz | Wymagane narzędzia |
|---|---|
| Uruchomienie całej aplikacji (zalecane) | **Docker Desktop** (z uruchomionym silnikiem) |
| Praca nad backendem lub RAG bez Dockera | **[uv](https://docs.astral.sh/uv/)** (sam zarządza Pythonem 3.13) |
| Praca nad frontendem bez Dockera | **Node.js 24** i **npm** |
| Analiza z wykorzystaniem Gemini (opcjonalnie) | Darmowy klucz API z [Google AI Studio](https://aistudio.google.com) |

---

## 2. Konfiguracja plików `.env`

Pliki `.env` oraz `rag/.env` są w `.gitignore` i nie trafiają do repozytorium.

### Krok 1: Główny plik `.env` (backend, porty, konta)

Skopiuj wzór konfiguracji:

```powershell
# Windows (PowerShell)
Copy-Item .env.example .env
```

```bash
# Linux / macOS
cp .env.example .env
```

Uzupełnij w `.env`:

| Zmienna | Przykład / wymaganie | Opis |
|---|---|---|
| `JWT_SECRET` | `openssl rand -hex 32` | Losowy ciąg, **minimum 32 znaki** |
| `ADMIN_EMAIL` | `admin@example.com` | E-mail pierwszego konta administratora (bez cudzysłowów) |
| `ADMIN_PASSWORD` | `silne-haslo-admina` | Hasło pierwszego administratora (min. 8 znaków) |
| `REGISTRATION_ENABLED` | `true` | `true` = otwarta rejestracja na `/register`; `false` = konta zakłada tylko admin |
| `AVAILABLE_MODELS` | `["attack-gemini","attack-search"]` | Lista modeli JSON w czacie (pierwszy jest domyślny) |
| `LLM_HISTORY_LIMIT` | `20` | Ile ostatnich wiadomości backend przekazuje dostawcy (RAG używa max 6 wcześniejszych w trybie LLM) |
| `FRONTEND_PORT` / `BACKEND_PORT` / `RAG_PORT` / `MONGO_PORT` | `8080` / `8000` / `8001` / `27017` | Porty wystawione wyłącznie na `127.0.0.1` |

### Krok 2: Plik `rag/.env` (klucz Gemini — opcjonalny, ale zalecany)

Skopiuj wzór konfiguracji serwisu RAG:

```powershell
# Windows (PowerShell)
Copy-Item rag\.env.example rag\.env
```

```bash
# Linux / macOS
cp rag/.env.example rag/.env
```

Wpisz swój klucz w `rag/.env`:

```env
RAG_GEMINI_API_KEY=twoj-klucz-z-google-ai-studio
RAG_GEMINI_MODEL=gemini-3.5-flash-lite
```

> Bez pliku `rag/.env` lub bez klucza `RAG_GEMINI_API_KEY` aplikacja nadal się uruchomi, ale czat będzie zwracał wyłącznie wyniki wyszukiwania wektorowego (`bge-m3`) bez uzasadnień Gemini.

---

## 3. Uruchomienie w Dockerze (zalecane)

Zbuduj obrazy i uruchom wszystkie 4 kontenery (`mongo`, `rag`, `backend`, `frontend`):

```bash
docker compose up --build -d
```

### Co dzieje się przy pierwszym starcie
1. `mongo` uruchamia bazę danych (dane w wolumenie `mongo-data`).
2. `backend` łączy się z MongoDB, zakłada indeksy i tworzy konto administratora z `.env`, po czym uruchamia `frontend`.
3. `rag` pobiera przy pierwszym starcie model embeddingów `BAAI/bge-m3` (~2,2 GB do wolumenu `rag-models`) i liczy indeks wektorowy technik oraz assetów na CPU (do wolumenu `rag-index`). **Pierwszy start trwa kilka minut** — kolejne starty wczytują model i indeks z dysku w ~25–30 s.

Postęp uruchamiania serwisu RAG podejrzysz poleceniem:

```bash
docker compose logs -f rag
```

Stan wszystkich kontenerów sprawdzisz przez:

```bash
docker compose ps
```

### Adresy uruchomionej aplikacji

| Usługa | Adres |
|---|---|
| Aplikacja (czat) | http://localhost:8080 |
| Swagger API backendu (przez nginx) | http://localhost:8080/api/docs |
| Healthcheck całości (baza + RAG) | http://localhost:8080/api/health |
| Backend bezpośrednio | http://localhost:8000/api/docs |
| Serwis RAG bezpośrednio (Swagger) | http://localhost:8001/api/docs |
| MongoDB (np. MongoDB Compass) | `mongodb://localhost:27017` |

### Przydatne komendy Dockera

| Zadanie | Polecenie |
|---|---|
| Start (bez przebudowy) | `docker compose up -d` |
| Przebudowa wszystkiego po zmianach | `docker compose up --build -d` |
| Przebudowa wybranych kontenerów (szybsza) | `docker compose up --build -d frontend rag` |
| Logi na żywo | `docker compose logs -f backend` (lub `rag`) |
| Zatrzymanie (dane i model `bge-m3` zostają) | `docker compose down` |
| Zatrzymanie i usunięcie **wszystkich** wolumenów | `docker compose down -v` *(uwaga: usuwa też pobrany model `rag-models`!)* |

---

## 4. Uruchomienie lokalne bez Dockera (tryb deweloperski)

Tryb z automatycznym przeładowywaniem kodu (hot-reload). MongoDB zostaje w Dockerze, a serwisy uruchamiasz lokalnie. Jeśli kontenery `frontend`, `backend` lub `rag` działają, najpierw je zatrzymaj:

```bash
docker compose stop frontend backend rag
docker compose up -d mongo
```

1. **Serwis RAG** (w katalogu `rag/`):
   ```bash
   cd rag
   uv sync
   uv run python -m app.attack.source           # pobiera ics-attack-20.1.json i sprawdza SHA-256
   uv run uvicorn app.main:app --port 8001 --reload
   ```
   *(Gdy model `bge-m3` jest już w lokalnym cache Hugging Face, ustawienie `HF_HUB_OFFLINE=1` przyspiesza start.)*

2. **Backend** (w katalogu `backend/` — odkomentuj `RAG_URL=http://localhost:8001` w głównym `.env`, inaczej backend odpowie atrapą `MockProvider`):
   ```bash
   cd backend
   uv sync
   uv run uvicorn app.main:app --port 8000 --reload
   ```

3. **Frontend** (w katalogu `frontend/`):
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Aplikacja uruchomi się pod http://localhost:5173 (Vite przekazuje `/api` na `localhost:8000`).

---

## 5. Szybki test API w Swaggerze

1. Otwórz http://localhost:8080/api/docs i kliknij **Authorize**.
2. W polu `username` wpisz e-mail (np. `ADMIN_EMAIL` z `.env`), w `password` hasło i zatwierdź.
3. Wywołaj `POST /api/conversations` z `{}` i skopiuj `id` z odpowiedzi.
4. Wywołaj `POST /api/conversations/{conversation_id}/messages`, wpisując w `content` opis komponentu lub incydentu (opcjonalnie `model`: `attack-gemini` lub `attack-search`).
5. W odpowiedzi dostaniesz `assistant_message.content` (tekst), `assistant_message.analysis` (pełny wynik RAG z technikami, detekcjami i mitygacjami) oraz zaktualizowaną rozmowę z wygenerowanym tytułem.

---

## 6. Testy, lintery i ewaluacja jakości

### Backend (84 testy — wymaga działającego MongoDB: `docker compose up -d mongo`)
Testy korzystają z osobnej bazy `mitreai_test` czyszczonej po każdym teście i atrapy LLM (`FakeLLMProvider`):

```bash
cd backend
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

### Serwis RAG (59 testów jednostkowych + 5 na pełnym pliku STIX)
Żaden test nie łączy się z internetem:

```bash
cd rag
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Dodatkowe narzędzia w `rag/`:

```bash
# Lista modeli Gemini dostępnych dla klucza z rag/.env
uv run python -m app.llm.gemini

# Ewaluacja samego wyszukiwania (92 zapytania, bez API Google)
uv run python -m scripts.evaluate eval/eval_queries.jsonl

# Ewaluacja end-to-end z Gemini (3 warianty, z cache w data/llm_eval_cache.jsonl)
uv run python -m scripts.evaluate_llm eval/real_incidents.jsonl --auto --details
```

### Frontend

```bash
cd frontend
npm run lint
npm run build
```

---

## 7. Rozwiązywanie problemów

| Objaw | Przyczyna i rozwiązanie |
|---|---|
| `failed to connect to the docker API` | Docker Desktop nie działa — uruchom go i poczekaj na „Engine running”. |
| `env file .env not found` | Brak pliku `.env` w katalogu głównym — skopiuj `.env.example` i uzupełnij sekrety. |
| Backend nie wstaje, błąd o `jwt_secret` | `JWT_SECRET` w `.env` jest pusty lub krótszy niż 32 znaki. |
| W logach backendu: „Brak aktywnego administratora” | Uzupełnij `ADMIN_EMAIL` i `ADMIN_PASSWORD` w `.env`, a następnie uruchom `docker compose restart backend`. |
| Zmiana `ADMIN_PASSWORD` w `.env` nie działa | Konto admina powstaje tylko przy pierwszym starcie na pustej bazie. Hasło istniejącego konta można zmienić przez `PATCH /api/users/{id}` albo wyczyścić bazę. |
| `port is already allocated` | Port zajęty przez inną aplikację — zmień odpowiedni port (`FRONTEND_PORT`, `BACKEND_PORT`, `RAG_PORT`, `MONGO_PORT`) w `.env`. |
| Czat pokazuje stare modele `mock-small` / `mock-large` | Zaktualizuj w `.env` zmienną `AVAILABLE_MODELS=["attack-gemini","attack-search"]` i zrestartuj backend (`docker compose up -d backend`). |
| Odpowiedź: „Serwis analizy MITRE ATT&CK jest chwilowo niedostępny” | Kontener `rag` jeszcze się uruchamia (pierwszy start pobiera `bge-m3`) lub nie odpowiada — sprawdź `docker compose logs rag`. |
| Komunikat, że model językowy nie odpowiada / nie jest skonfigurowany | Brak `RAG_GEMINI_API_KEY` w `rag/.env`, zła nazwa `RAG_GEMINI_MODEL`, limit darmowego progu albo chwilowe `503` Google. System automatycznie pokazuje wyniki wyszukiwania `bge-m3`. |
| Testy backendu kończą się `ServerSelectionTimeoutError` | MongoDB nie działa — uruchom `docker compose up -d mongo`. |
| Strona `/register` pokazuje „Rejestracja jest wyłączona” | W `.env` ustawiono `REGISTRATION_ENABLED=false`. Zmień na `true` i wykonaj `docker compose up -d backend`. |
| Docker Desktop zamyka się z błędem `dockerInference` (Windows) | Zamknij Docker Desktop, zmień nazwę katalogu `%LOCALAPPDATA%\Docker\run` (np. na `run.old`) i uruchom ponownie. |
