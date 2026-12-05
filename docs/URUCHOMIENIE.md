# Jak uruchomić MitreAI

## Wymagania

| Do czego | Co zainstalować |
|---|---|
| Uruchomienie całości | Docker Desktop (z włączonym silnikiem) |
| Praca nad backendem bez Dockera | [uv](https://docs.astral.sh/uv/) (sam pobierze Pythona 3.13) |
| Praca nad frontendem bez Dockera | Node.js 24 i npm |

## Pierwsze uruchomienie

1. Skopiuj wzór konfiguracji:

   ```bash
   cp .env.example .env
   ```

2. Uzupełnij w `.env`:

   | Zmienna | Co wpisać |
   |---|---|
   | `JWT_SECRET` | losowy ciąg, co najmniej 32 znaki: `openssl rand -hex 32` |
   | `ADMIN_EMAIL` | e-mail pierwszego administratora |
   | `ADMIN_PASSWORD` | hasło pierwszego administratora |
   | `REGISTRATION_ENABLED` | `true` (każdy może założyć konto na `/register`) albo `false` (konta zakłada tylko admin) |
   | `AVAILABLE_MODELS` | lista modeli w formacie JSON, pierwszy jest domyślny: `["attack-gemini","attack-search"]` (Gemini albo samo wyszukiwanie) |
   | `LLM_HISTORY_LIMIT` | opcjonalnie: ile ostatnich wiadomości rozmowy (razem z nowym promptem) backend przekazuje dostawcy modelu, domyślnie 20. Serwis RAG i tak bierze z nich najwyżej 6 wcześniejszych, a `attack-search` żadnej |

   Plik `.env` jest w `.gitignore` i nie trafia do repozytorium.

   Klucz Gemini wpisz osobno: `cp rag/.env.example rag/.env` i uzupełnij `RAG_GEMINI_API_KEY` (darmowy klucz z Google AI Studio). Bez klucza czat działa, ale pokazuje tylko wyniki wyszukiwania.

3. Zbuduj i uruchom kontenery:

   ```bash
   docker compose up --build -d
   ```

   Przy pierwszym starcie kontener `rag` pobiera model bge-m3 (ok. 2,2 GB) i liczy indeks technik, co trwa kilka minut; postęp: `docker compose logs -f rag`. Kolejne starty trwają ok. pół minuty.

   Kontenery startują po kolei: `mongo`, potem `backend` (gdy baza odpowiada), potem `frontend` (gdy backend odpowiada). Przy pierwszym starcie backend zakłada konto administratora z `.env`.

4. Otwórz aplikację i zaloguj się danymi administratora albo załóż własne konto przez „Zarejestruj się” na ekranie logowania. Wpisz opis komponentu i naciśnij Enter: rozmowa pojawi się w panelu bocznym, a odpowiedź pojawi się jako karty technik ATT&CK.

## Adresy

| Co | Adres |
|---|---|
| Aplikacja | http://localhost:8080 |
| Swagger (dokumentacja API) | http://localhost:8080/api/docs |
| Stan backendu i bazy | http://localhost:8080/api/health |
| Backend bezpośrednio | http://localhost:8000/api/docs |
| Serwis RAG bezpośrednio | http://localhost:8001/api/docs |
| MongoDB (np. dla MongoDB Compass) | `mongodb://localhost:27017` |

Wszystkie porty są wystawione tylko na `127.0.0.1`. Zmienisz je w `.env` (`FRONTEND_PORT`, `BACKEND_PORT`, `RAG_PORT`, `MONGO_PORT`).

## Logowanie w Swaggerze

1. Otwórz http://localhost:8080/api/docs i kliknij **Authorize**.
2. W polu `username` wpisz e-mail, w `password` hasło, potem **Authorize**.
3. Od teraz Swagger dołącza token do każdego żądania. Token jest ważny 60 minut (`JWT_EXPIRE_MINUTES`).

## Szybki test API w Swaggerze

1. `POST /api/auth/register`: załóż konto, np. `{"email": "jan@example.com", "password": "haslo-jana-123", "display_name": "Jan"}`. Bez logowania, odpowiedź zawiera od razu token.
2. Kliknij **Authorize** i zaloguj się jako `jan@example.com` (Swagger nie bierze tokenu z odpowiedzi rejestracji automatycznie).
3. Konto może też założyć administrator przez `POST /api/users` (po zalogowaniu jako admin).
4. `POST /api/conversations` z pustym `{}`: zapamiętaj `id` z odpowiedzi.
5. `POST /api/conversations/{conversation_id}/messages`: wpisz `id`, w `content` dowolny opis komponentu, `model` zostaw pusty albo wpisz `attack-search` (samo wyszukiwanie, bez Gemini).
6. W odpowiedzi `assistant_message.content` to tekstowa lista technik, `assistant_message.analysis` cały wynik serwisu RAG, a `conversation.title` to początek Twojego promptu. Bez serwisu RAG (backend uruchomiony bez Dockera) odpowiada atrapa: „Odpowiedź z modelu …”.
7. `GET /api/conversations` pokazuje rozmowę na górze listy.

## Codzienna praca z Dockerem

| Cel | Polecenie |
|---|---|
| Uruchomienie | `docker compose up -d` |
| Przebudowa po zmianach w kodzie | `docker compose up --build -d` |
| Stan kontenerów | `docker compose ps` |
| Logi backendu na żywo | `docker compose logs -f backend` |
| Zatrzymanie (dane zostają) | `docker compose down` |
| Zatrzymanie i usunięcie danych bazy | `docker compose down -v` |

Po `docker compose down -v` baza jest pusta, a backend przy kolejnym starcie znowu zakłada administratora z `.env`.

## Praca z przeładowaniem kodu (bez przebudowy obrazów)

Baza zostaje w Dockerze, a backend i frontend działają lokalnie i same przeładowują się po każdej zmianie w kodzie. Jeśli kontenery `backend` i `frontend` działają, najpierw je zatrzymaj, żeby zwolnić porty:

```bash
docker compose stop backend frontend
```

```bash
docker compose up -d mongo
```

Backend, w katalogu `backend/` (czyta konfigurację z głównego `.env`):

```bash
uv sync
```

```bash
uv run uvicorn app.main:app --reload
```

Frontend, w katalogu `frontend/`:

```bash
npm install
```

```bash
npm run dev
```

Aplikacja jest wtedy pod http://localhost:5173. Vite przekazuje `/api` do backendu na porcie 8000.

## Testy i sprawdzanie kodu

Backend, w katalogu `backend/`. Testy logowania korzystają z prawdziwego MongoDB, więc baza musi działać (`docker compose up -d mongo`). Testy używają osobnej bazy `mitreai_test` i czyszczą ją po każdym teście, więc nie ruszają Twoich danych.

```bash
uv run pytest
```

```bash
uv run ruff check . && uv run ruff format --check .
```

Frontend, w katalogu `frontend/`:

```bash
npm run lint && npm run build
```

## Gdy coś nie działa

| Objaw | Przyczyna i rozwiązanie |
|---|---|
| `failed to connect to the docker API` | Silnik Dockera nie działa. Uruchom Docker Desktop i poczekaj, aż pokaże „Engine running”. |
| `env file .env not found` | Brak pliku `.env`. Zrób krok 1 i 2 z „Pierwszego uruchomienia”. |
| Backend nie wstaje, w `docker compose logs backend` jest błąd o `jwt_secret` | `JWT_SECRET` jest pusty albo krótszy niż 32 znaki. |
| W logach backendu: „Brak konta administratora” | W bazie nie ma admina, a `ADMIN_EMAIL` lub `ADMIN_PASSWORD` jest pusty. Uzupełnij `.env` i zrestartuj backend: `docker compose restart backend`. |
| Hasło administratora z `.env` nie działa | Admin dostaje hasło z `.env` tylko przy pierwszym starcie. Późniejsza zmiana `.env` nie zmienia hasła w bazie. Żeby założyć admina od nowa: `docker compose down -v` (usuwa wszystkie dane), potem `docker compose up -d`. |
| `port is already allocated` | Port jest zajęty przez inny program. Zmień `FRONTEND_PORT`, `BACKEND_PORT`, `MONGO_PORT` lub `RAG_PORT` w `.env` (np. `RAG_PORT=8002`, gdy 8001 zajmuje inny projekt). |
| Testy kończą się `ServerSelectionTimeoutError` | MongoDB nie działa. Uruchom `docker compose up -d mongo`. |
| Wysłanie promptu zwraca 422 „Nieznany model” | Nazwa modelu nie jest na liście `AVAILABLE_MODELS`. Sprawdź `GET /api/models`. |
| Strona `/register` pokazuje „Rejestracja jest wyłączona” | W `.env` jest `REGISTRATION_ENABLED=false`. Ustaw `true` i zrestartuj backend: `docker compose up -d backend`. |
| Docker Desktop od razu się zamyka z błędem o pliku `dockerInference` | Po poprzedniej sesji został zablokowany plik gniazda. Zamknij Docker Desktop, przemianuj katalog `%LOCALAPPDATA%\Docker\run` (np. na `run.stary`) i uruchom Dockera ponownie; założy nowy katalog. |
| Frontend pokazuje „Backend niedostępny” | Backend nie działa albo jeszcze startuje. Sprawdź `docker compose ps` i `docker compose logs backend`. |
| Odpowiedź w czacie: „Serwis analizy MITRE ATT&CK jest chwilowo niedostępny” | Kontener `rag` jeszcze startuje (pierwszy start pobiera model) albo padł. Sprawdź `docker compose logs rag`. |
| Wysłanie promptu kończy się komunikatem „Model nie odpowiada. Spróbuj ponownie za chwilę.” (HTTP 502) | Dostawca modelu rzucił nieprzewidziany wyjątek. Szczegóły są w `docker compose logs backend`. Wiadomość nie została zapisana, tekst wraca do pola i można go wysłać ponownie. |
| Karty pokazują komunikat, że Gemini nie odpowiedział | Brak klucza w `rag/.env`, limit darmowego progu albo przeciążenie Google. Pokazane są wyniki samego wyszukiwania; spróbuj za chwilę. |
