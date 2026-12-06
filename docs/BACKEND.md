# Dokumentacja backendu MitreAI

Backend MitreAI to warstwowe API HTTP napisane w **FastAPI (Python 3.13)** z bazą **MongoDB 8.0** (ODM **Beanie**). Odpowiada za uwierzytelnianie i role użytkowników, zarządzanie rozmowami oraz wiadomościami, weryfikację stanu systemu i komunikację z serwisem RAG (`rag/`).

---

## 1. Stack technologiczny

| Element | Technologia / biblioteka | Zastosowanie |
|---|---|---|
| Framework API | FastAPI + Uvicorn | Endpointy REST, walidacja Pydantic, dokumentacja OpenAPI/Swagger (`/api/docs`) |
| Środowisko i pakiety | Python 3.13, `uv` (`pyproject.toml`, `uv.lock`) | Powtarzalne budowanie i uruchamianie |
| Baza danych i ODM | MongoDB 8.0, `pymongo` (async), Beanie | Kolekcje dokumentów i automatyczne indeksy przy starcie |
| Bezpieczeństwo | `pwdlib[argon2]` (Argon2), `PyJWT` (HS256) | Hashowanie haseł i podpisywanie tokenów JWT |
| Klient HTTP | `httpx` (async) | Wywołania serwisu RAG (`/api/analyze`, `/api/health`) |
| Konfiguracja | `pydantic-settings` | Odczyt `.env` i zmiennych środowiskowych (`SecretStr`, `EmailStr`) |
| Jakość kodu i testy | `pytest`, `pytest-asyncio`, `ruff` | 84 testy automatyczne, linting i formatowanie |

---

## 2. Architektura i struktura katalogów

Backend jest podzielony na wyraźne warstwy o jednokierunkowym przepływie zależności:

```mermaid
flowchart LR
    HTTP["Klient / nginx (/api/...)"] --> CTRL["controllers/\n(FastAPI Router)"]
    CTRL --> SVC["services/\n(logika biznesowa)"]
    SVC --> REPO["repositories/\n(zapytania MongoDB)"]
    SVC --> LLM["llm/\n(RagProvider / MockProvider)"]
    REPO --> MODEL["models/\n(Beanie Document)"]
    MODEL --> DB[("MongoDB 8.0")]
    LLM --> RAG["Serwis RAG\n(POST /api/analyze)"]
```

### Struktura `backend/`

```text
backend/
├── Dockerfile                  # python:3.13-slim + uv, uruchamiany jako nieuprzywilejowany appuser
├── pyproject.toml              # zależności, konfiguracja pytest i ruff
├── app/
│   ├── main.py                 # create_app(), lifespan (inicjalizacja bazy i konta admina)
│   ├── dependencies.py         # graf Depends: Settings -> Repositories -> Services -> CurrentUser/AdminUser
│   ├── core/
│   │   ├── config.py           # klasa Settings (pydantic-settings, cache @lru_cache)
│   │   ├── database.py         # create_client() i init_database() (Beanie + kolekcje)
│   │   ├── security.py         # Argon2 (run_in_threadpool), JWT HS256, limity haseł (8-128 znaków)
│   │   ├── exceptions.py       # hierarchia błędów domenowych (AppError)
│   │   └── error_handlers.py   # mapowanie AppError -> kod HTTP + {"detail": "..."}
│   ├── controllers/            # endpointy HTTP (bez logiki biznesowej i zapytań DB)
│   │   ├── health_controller.py
│   │   ├── auth_controller.py
│   │   ├── user_controller.py
│   │   ├── model_controller.py
│   │   ├── conversation_controller.py
│   │   └── message_controller.py
│   ├── services/               # logika biznesowa, reguły uprawnień i integralności
│   │   ├── health_service.py
│   │   ├── auth_service.py
│   │   ├── user_service.py
│   │   ├── model_service.py
│   │   ├── conversation_service.py
│   │   └── message_service.py
│   ├── repositories/           # enkapsulacja operacji MongoDB ($set, $inc, indeksy)
│   │   ├── health_repository.py
│   │   ├── user_repository.py
│   │   ├── conversation_repository.py
│   │   └── message_repository.py
│   ├── llm/                    # warstwa dostawców modeli
│   │   ├── provider.py         # protokół LLMProvider i dataclass ModelReply
│   │   ├── rag_provider.py     # klient HTTP do serwisu RAG + tekstowe reply_text()
│   │   └── mock_provider.py    # atrapa używana, gdy RAG_URL nie jest ustawiony
│   ├── models/                 # dokumenty MongoDB (Beanie)
│   │   ├── common.py           # utc_now()
│   │   ├── user.py
│   │   ├── conversation.py
│   │   ├── message.py
│   │   └── document_file.py
│   └── schemas/                # modele Pydantic żądań i odpowiedzi API
└── tests/                      # 84 testy integracyjne i jednostkowe (baza mitreai_test)
```

### Wstrzykiwanie zależności (`app/dependencies.py`)
Wszystkie warstwy są łączone w jednym miejscu przez `FastAPI Depends`:
1. `SettingsDep` → konfiguracja (`get_settings()`).
2. `DatabaseDep` → uchwyt `AsyncDatabase` zapisany w `app.state.database` podczas `lifespan`.
3. Repozytoria (`UserRepositoryDep`, `ConversationRepositoryDep`, `MessageRepositoryDep`, `HealthRepositoryDep`) i dostawca modelu (`LLMProviderDep` — `RagProvider`, jeśli ustawiono `RAG_URL`, inaczej `MockProvider`).
4. Serwisy (`AuthServiceDep`, `UserServiceDep`, `ConversationServiceDep`, `MessageServiceDep`, `ModelServiceDep`, `HealthServiceDep`).
5. Zależności uwierzytelniania: `CurrentUserDep` (wymaga ważnego Bearer JWT i aktywnego konta) oraz `AdminUserDep` (dodatkowo wymaga `role == "admin"`).

Taki podział pozwala w testach podmieniać dowolny komponent (np. dostawcę LLM lub repozytorium healthchecku) przez `app.dependency_overrides`.

---

## 3. Model danych (MongoDB / Beanie)

Kolekcje i indeksy są rejestrowane przy starcie w `app/core/database.py`. Wszystkie znaczniki czasu są zapisywane w UTC (`utc_now()`).

### Kolekcja `users` (`app/models/user.py`)

| Pole | Typ | Domyślnie / opis |
|---|---|---|
| `_id` | `ObjectId` | Identyfikator konta |
| `email` | `EmailStr` | Zawsze normalizowany do małych liter (`strip().lower()`) |
| `password_hash` | `str` | Hash Argon2 |
| `display_name` | `str` | Nazwa wyświetlana (1–100 znaków) |
| `role` | `UserRole` (`"admin"` \| `"user"`) | Domyślnie `"user"` |
| `is_active` | `bool` | Domyślnie `True`; dezaktywacja natychmiast odcina dostęp |
| `token_version` | `int` | Domyślnie `0`; inkrementowana (`$inc`) przy każdej zmianie hasła |
| `created_at` | `datetime` | Data utworzenia (UTC) |
| `last_login_at` | `datetime \| None` | Czas ostatniego logowania lub rejestracji |

- **Indeks:** `email` (unikalny, `ASCENDING`).

### Kolekcja `conversations` (`app/models/conversation.py`)

| Pole | Typ | Domyślnie / opis |
|---|---|---|
| `_id` | `ObjectId` | Identyfikator rozmowy |
| `user_id` | `ObjectId` | Właściciel rozmowy (każdy dostęp sprawdza zgodność z zalogowanym użytkownikiem) |
| `title` | `str` | Domyślnie `""`; uzupełniany z pierwszej linii pierwszego promptu (max 60 znaków) |
| `model` | `str` | Nazwa aktywnego modelu (np. `"attack-gemini"`, `"attack-search"`) |
| `created_at` | `datetime` | Data utworzenia (UTC) |
| `updated_at` | `datetime` | Aktualizowana wyłącznie po nowej wiadomości (sortowanie panelu bocznego) |
| `is_archived` | `bool` | Domyślnie `False` |

- **Indeks:** `(user_id ASC, updated_at DESC)`.

### Kolekcja `messages` (`app/models/message.py`)

| Pole | Typ | Domyślnie / opis |
|---|---|---|
| `_id` | `ObjectId` | Identyfikator wiadomości (dodatkowe kryterium sortowania przy identycznym `created_at`) |
| `conversation_id` | `ObjectId` | Powiązana rozmowa |
| `role` | `MessageRole` (`"user"` \| `"assistant"`) | Nadawca wiadomości |
| `content` | `str` | Treść promptu albo tekstowe podsumowanie odpowiedzi (`reply_text`) |
| `model` | `str \| None` | Model użyty do wygenerowania odpowiedzi (dla `assistant`) |
| `tokens_in` / `tokens_out` | `int \| None` | Zużycie tokenów LLM (jeśli zwrócone przez dostawcę) |
| `analysis` | `dict[str, Any] \| None` | Pełny JSON z serwisu RAG (`POST /api/analyze`), z którego frontend rysuje karty technik |
| `created_at` | `datetime` | Data zapisu (UTC) |

- **Indeks:** `(conversation_id ASC, created_at ASC)`.

### Kolekcja `documents` (`app/models/document_file.py`)

Przygotowana pod przyszłą obsługę plików dołączanych do promptu (GridFS):
- Pola: `message_id`, `filename`, `content_type`, `size_bytes`, `gridfs_id`, `created_at`.
- **Indeks:** `message_id ASC`.

---

## 4. Referencja API

Wszystkie endpointy mają prefiks `/api`. Interaktywna dokumentacja Swagger znajduje się pod `/api/docs` (ReDoc: `/api/redoc`, schemat OpenAPI: `/api/openapi.json`).

### 4.1. Stan systemu (`health`)

| Metoda | Ścieżka | Dostęp | Opis |
|---|---|---|---|
| `GET` | `/api/health` | Publiczny | Sprawdza połączenie z MongoDB (`ping`) i serwisem RAG (`GET {RAG_URL}/api/health`, timeout 2 s). Zwraca `200` gdy baza działa (`{"status": "ok", "database": "ok", "rag": "ok" \| "unavailable" \| "mock"}`), lub `503` gdy baza nie odpowiada. |

### 4.2. Uwierzytelnianie i rejestracja (`auth`)

| Metoda | Ścieżka | Dostęp | Opis |
|---|---|---|---|
| `POST` | `/api/auth/login` | Publiczny | Formularz OAuth2 (`username` = e-mail, `password`). Zwraca `200` z `{"access_token": "...", "token_type": "bearer"}`. |
| `POST` | `/api/auth/register` | Publiczny | JSON `{"email", "password", "display_name"}` (`extra="forbid"` — odrzuca np. pole `role` kodem `422`). Zakłada konto z rolą `user` i zwraca `201` z tokenem. Gdy `REGISTRATION_ENABLED=false` → `403`. |
| `GET` | `/api/auth/options` | Publiczny | Zwraca `{"registration_enabled": bool}` dla ekranu logowania/rejestracji. |
| `GET` | `/api/auth/me` | Zalogowany | Zwraca `UserResponse` bieżącego użytkownika. |

### 4.3. Zarządzanie kontami (`users`)

| Metoda | Ścieżka | Dostęp | Opis |
|---|---|---|---|
| `POST` | `/api/users` | Admin | Tworzy konto (`email`, `password` 8–128 znaków, `display_name`, opcjonalnie `role`). `201` lub `409` przy duplikacie e-maila. |
| `GET` | `/api/users` | Admin | Lista wszystkich kont od najstarszego. |
| `GET` | `/api/users/{user_id}` | Admin | Szczegóły pojedynczego konta (`404`, jeśli nie istnieje). |
| `PATCH` | `/api/users/{user_id}` | Admin | Częściowa aktualizacja (`display_name`, `role`, `is_active`, `password`). Zapis atomowy (`$set`, a przy zmianie hasła także `$inc: {token_version: 1}`). Admin nie może zablokować ani zdegradować samego siebie (`409`). |

### 4.4. Modele językowe (`models`)

| Metoda | Ścieżka | Dostęp | Opis |
|---|---|---|---|
| `GET` | `/api/models` | Zalogowany | Lista dostępnych modeli z `AVAILABLE_MODELS` z flagą `is_default: true` przy pierwszym modelu na liście. |

### 4.5. Rozmowy (`conversations`)

| Metoda | Ścieżka | Dostęp | Opis |
|---|---|---|---|
| `GET` | `/api/conversations` | Zalogowany | Lista własnych rozmów posortowana po `updated_at DESC`. Parametr `?archived=true` zwraca archiwum (domyślnie `false`). |
| `POST` | `/api/conversations` | Zalogowany | Tworzy nową rozmowę (JSON: opcjonalne `title` max 200 znaków, opcjonalny `model` — domyślnie pierwszy z `AVAILABLE_MODELS`). Zwraca `201`. |
| `GET` | `/api/conversations/{conversation_id}` | Właściciel | Szczegóły rozmowy (`404`, jeśli nie istnieje lub należy do innego użytkownika — dotyczy także admina). |
| `PATCH` | `/api/conversations/{conversation_id}` | Właściciel | Częściowa aktualizacja (`title`, `model`, `is_archived`) przez `$set` bez upsertu (`404`, jeśli rozmowę w międzyczasie usunięto). |
| `DELETE` | `/api/conversations/{conversation_id}` | Właściciel | Kaskadowo usuwa najpierw wszystkie wiadomości rozmowy, a następnie samą rozmowę (`204`). |

### 4.6. Wiadomości (`messages`)

| Metoda | Ścieżka | Dostęp | Opis |
|---|---|---|---|
| `GET` | `/api/conversations/{conversation_id}/messages` | Właściciel | Zwraca wiadomości rozmowy w kolejności chronologicznej (`created_at ASC, _id ASC`). |
| `POST` | `/api/conversations/{conversation_id}/messages` | Właściciel | Przyjmuje formularz (`multipart/form-data` lub `application/x-www-form-urlencoded`): `content` (1–20 000 znaków, musi zawierać widoczny tekst) oraz opcjonalny `model`. Zwraca `201` z obiektem `{"user_message", "assistant_message", "conversation"}`. |

---

## 5. Kluczowe mechanizmy bezpieczeństwa i logiki

### 5.1. Uwierzytelnianie i hasła (`AuthService`, `core/security.py`)
- **Argon2 poza event loopem:** `hash_password()` i `verify_password()` działają przez `run_in_threadpool`, dzięki czemu kosztowne obliczeniowo hashowanie nie blokuje innych żądań FastAPI.
- **Ochrona przed timing attack i DoS:**
  - Hasła dłuższe niż `128` znaków są odrzucane przed wywołaniem Argon2 tym samym komunikatem `401`.
  - Gdy konto dla podanego e-maila nie istnieje, weryfikacja i tak jest wykonywana na `DUMMY_PASSWORD_HASH`, a błąd dla złego e-maila i złego hasła jest identyczny („Nieprawidłowy e-mail lub hasło”).
- **Natychmiastowe unieważnianie sesji:** Token JWT (HS256) zawiera `sub` (ID użytkownika), `ver` (wersję tokenu), `iat` i `exp` (`JWT_EXPIRE_MINUTES`, domyślnie 60 min). Każde żądanie do chronionego endpointu sprawdza w bazie, czy `user.is_active` jest `True` oraz czy `claims.version == user.token_version`. Zmiana hasła lub dezaktywacja konta natychmiast odcina wszystkie wcześniej wydane tokeny.
- **Spójność równoczesnych operacji:** Logowanie aktualizuje w bazie wyłącznie `last_login_at` (`$set`), a `PATCH /api/users/{id}` używa `$set` + `$inc`, dzięki czemu równoczesna zmiana hasła lub dezaktywacja konta nie nadpisują się nawzajem.
- **Inicjalizacja administratora przy starcie (`ensure_admin_exists`):** Jeśli w bazie nie ma aktywnego konta `admin` i podano `ADMIN_EMAIL` + `ADMIN_PASSWORD`, backend tworzy konto przy starcie. Jeśli adres z `ADMIN_EMAIL` jest już zajęty przez zwykłe konto `user`, backend nie podnosi mu automatycznie uprawnień (loguje ostrzeżenie i startuje dalej).

### 5.2. Przepływ wysyłania wiadomości (`MessageService.send_message`)
1. Weryfikuje własność rozmowy i poprawność wybranego modelu (`ModelService.resolve` → `422`, jeśli spoza `AVAILABLE_MODELS`).
2. Pobiera ostatnie `LLM_HISTORY_LIMIT - 1` wiadomości z bazy (domyślnie `19`, razem z nowym promptem max `20`) i przekazuje je dostawcy `LLMProvider.generate(model, history)`.
3. **Zapis dopiero po odpowiedzi:** Jeśli dostawca rzuci `ModelUnavailableError` lub nieprzewidziany wyjątek, backend zwraca `502` i niczego nie zapisuje — w historii nie zostają „osierocone” wiadomości użytkownika bez odpowiedzi, a frontend pozwala wysłać ten sam tekst ponownie. Inne błędy domenowe (`AppError`) zachowują swój oryginalny kod HTTP.
4. Po uzyskaniu odpowiedzi zapisuje obie wiadomości (`user` i `assistant`, wraz z `model`, `tokens_in`, `tokens_out` i `analysis`), a następnie atomowo aktualizuje rozmowę (`updated_at`, `model` oraz `title` — wyłącznie gdy dotychczasowy tytuł jest pusty).
5. Jeśli użytkownik usunął rozmowę w czasie oczekiwania na model, `register_message` zgłasza `NotFoundError`, a serwis usuwa zapisane przed chwilą wiadomości, aby nie zostawiać ich bez rozmowy.

### 5.3. Integracja z serwisem RAG (`app/llm/rag_provider.py`)
- Gdy zmienna `RAG_URL` jest ustawiona (w `docker-compose.yml`: `http://rag:8000`), `get_llm_provider()` zwraca `RagProvider`; bez niej używa atrapy `MockProvider`.
- Wybór trybu na podstawie modelu:
  - `attack-search` (`SEARCH_ONLY_MODEL`) → wysyła `{"text": ..., "input_type": "auto", "use_llm": false}` **bez historii rozmowy**.
  - Każdy inny model (np. `attack-gemini`) → wysyła `use_llm: true` oraz do `6` ostatnich wcześniejszych wiadomości (`MAX_HISTORY_MESSAGES = 6`), z pominięciem komunikatów o niedostępności (`UNAVAILABLE`).
- Pełny wynik JSON zapisuje w polu `analysis`, a funkcja `reply_text(analysis)` generuje zwięzłą wersję tekstową do pola `content` (w języku dopasowanym do `analysis["language"]` — PL lub EN), która służy zarówno jako podgląd tekstowy, jak i kontekst historii dla kolejnych tur.
- Gdy serwis RAG jest chwilowo nieosiągalny (np. jeszcze ładuje model `bge-m3` po starcie kontenera), `RagProvider` łapie `httpx.HTTPError` / `ValueError`, loguje ostrzeżenie i zwraca czytelny komunikat `UNAVAILABLE` (zamiast błędu `502`), a przy kolejnych wiadomościach pomija ten komunikat przy budowaniu historii.

### 5.4. Obsługa błędów domenowych (`core/exceptions.py`, `core/error_handlers.py`)

Każdy błąd aplikacji zwraca JSON `{"detail": "komunikat"}` z odpowiednim kodem HTTP:

| Wyjątek domenowy | Kod HTTP | Kiedy występuje |
|---|---|---|
| `AuthenticationError` | `401` | Brak/wygasły/unieważniony token, błędny login/hasło, nieaktywne konto (z nagłówkiem `WWW-Authenticate: Bearer`) |
| `PermissionDeniedError` | `403` | Próba operacji admina przez zwykłego użytkownika; rejestracja przy `REGISTRATION_ENABLED=false` |
| `NotFoundError` | `404` | Zasób nie istnieje albo należy do innego użytkownika |
| `ConflictError` / `EmailTakenError` | `409` | Duplikat e-maila; próba zablokowania lub degradacji własnego konta admina |
| `InvalidRequestError` / błędy Pydantic | `422` | Pusty/niewidoczny prompt, prompt > 20 000 znaków, nieznany model, błędne pola wejściowe |
| `ModelUnavailableError` | `502` | Awaria lub nieprzewidziany wyjątek dostawcy modelu |

---

## 6. Konfiguracja (`app/core/config.py`)

Ustawienia są czytane ze zmiennych środowiskowych oraz plików `../.env` i `.env`:

| Zmienna | Domyślnie | Opis |
|---|---|---|
| `MONGO_URL` | `mongodb://localhost:27017` | Adres MongoDB (w Dockerze nadpisywany na `mongodb://mongo:27017`) |
| `MONGO_DB` | `mitreai` | Nazwa bazy danych |
| `MONGO_TIMEOUT_MS` | `5000` | Timeout połączenia z MongoDB [ms] |
| `JWT_SECRET` | *(wymagane, min. 32 znaki)* | Sekret podpisu tokenów JWT |
| `JWT_EXPIRE_MINUTES` | `60` | Czas ważności tokenu JWT [min] |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | `None` | Dane początkowego konta administratora |
| `REGISTRATION_ENABLED` | `true` | Czy publiczny endpoint `/api/auth/register` jest aktywny |
| `AVAILABLE_MODELS` | `["mock-small","mock-large"]` (w `.env.example`: `["attack-gemini","attack-search"]`) | Lista JSON dostępnych modeli; pierwszy jest domyślny |
| `LLM_HISTORY_LIMIT` | `20` | Maksymalna liczba ostatnich wiadomości (razem z nowym promptem) przekazywana do `LLMProvider` |
| `RAG_URL` | `None` | Adres serwisu RAG (w Dockerze: `http://rag:8000`); brak = `MockProvider` |
| `RAG_TIMEOUT_S` | `120.0` | Timeout żądania do `POST /api/analyze` [s] |

---

## 7. Testy

Backend posiada **84 testy automatyczne** (`uv run pytest` w katalogu `backend/`). Testy integracyjne korzystają z prawdziwego MongoDB w osobnej bazie `mitreai_test` (czyszczonej po każdym teście), a dostawca modelu jest podmieniany przez `FakeLLMProvider` (`tests/fakes.py`), dzięki czemu testy są szybkie (~15 s) i nie łączą się z serwisem RAG ani API Google.

| Plik testowy | Zakres weryfikacji |
|---|---|
| `test_health.py` | `/api/health` (`200`, `503`), status RAG (`ok`, `unavailable`, `mock`), dostępność Swaggera |
| `test_security.py` | Argon2, wersjonowanie JWT, tokeny wygasłe/uszkodzone/podpisane innym kluczem |
| `test_auth.py` | Inicjalizacja admina bez duplikatów, zajęty `ADMIN_EMAIL`, logowanie (case-insensitive, timing/długość hasła), `/me`, dezaktywacja, brak cofania resetu hasła |
| `test_registration.py` | Rejestracja, duplikaty (również równoległe), odrzucenie pola `role`, `/api/auth/options`, blokada `403` |
| `test_user_repository.py` | Mapowanie duplikatu indeksu `email` na `EmailTakenError` |
| `test_users.py` | CRUD kont admina, `403` dla zwykłego użytkownika, reset hasła unieważniający tokeny, ochrona przed samoblokadą |
| `test_conversations.py` | Model domyślny, izolacja właściciela (`404`), zmiana tytułu/modelu, archiwum, kaskadowe usuwanie, brak upsertu usuniętej rozmowy |
| `test_messages.py` | Wysyłanie promptu, przekazywanie historii, tytuł z promptu, walidacja pustych i niewidocznych znaków (`\x1c`), kolejność, wyścig z usunięciem rozmowy |
| `test_model_failures.py` | Obsługa błędów dostawcy (`502`, brak zapisu wiadomości), limity historii (w tym `LLM_HISTORY_LIMIT=1`) |
| `test_llm.py`, `test_rag_provider.py` | `MockProvider`, `RagProvider` (mock HTTP: historia, tryb `attack-search`, filtrowanie `UNAVAILABLE`, brak wyjątku przy awarii RAG, `reply_text` w PL i EN) |

---

## 8. Znane ograniczenia

- **Brak refresh tokenów i wylogowanie po stronie klienta:** token JWT jest przechowywany w `localStorage` i pozostaje ważny do wygaśnięcia (`JWT_EXPIRE_MINUTES`, domyślnie 60 min), chyba że admin zmieni hasło lub dezaktywuje konto. W środowisku produkcyjnym warto rozważyć ciasteczka `httpOnly` oraz rate-limiting logowania i rejestracji.
- **Rejestracja bez weryfikacji e-maila:** duplikat zwraca `409`; przed wystawieniem aplikacji publicznie zaleca się ustawienie `REGISTRATION_ENABLED=false` lub dodanie weryfikacji adresu.
- **Brak stronicowania:** listy kont, rozmów i wiadomości są zwracane w całości.
- **Załączniki (GridFS):** kolekcja `documents` i formularz `FormData` w `POST /api/conversations/{id}/messages` są przygotowane pod obsługę plików, ale sam upload nie jest jeszcze zaimplementowany.
