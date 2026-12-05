# Stan projektu MitreAI

Ten plik opisuje, co już działa, jak to działa i co zostało do zrobienia. Jest aktualizowany przy każdej zmianie w projekcie.

- Ostatnia aktualizacja: 2026-12-03
- Gałąź robocza backendu: `feature/backend`
- Plan całości: [PLAN_BACKEND.md](PLAN_BACKEND.md), uruchamianie: [URUCHOMIENIE.md](URUCHOMIENIE.md)

## Postęp

| Etap | Stan |
|---|---|
| 1. Szkielet: trzy kontenery, warstwy backendu, pages i components we frontendzie | zrobione |
| 2. Baza: połączenie z MongoDB, modele kolekcji z indeksami | zrobione |
| 3. Logowanie: hasła, JWT, konto admina, formularz i ochrona tras we frontendzie | zrobione |
| 4. Zakładanie i edycja kont przez administratora (API) | zrobione |
| 5. Rozmowy: tworzenie, lista, zmiana tytułu i modelu, archiwizacja, usuwanie (API) | zrobione |
| 6. Wiadomości: wysyłanie promptu, atrapa modelu, lista modeli (API) | zrobione |
| 7. Dokumenty: pliki dołączane do promptu (GridFS) | do zrobienia (czeka na decyzję o typach plików i limicie) |
| 8. Frontend czatu: lista rozmów, czat, wybór modelu, menu na telefon | zrobione |
| 9. Frontend: panel administratora (zakładanie i edycja kont) | niepotrzebny na razie: konta zakłada się przez rejestrację, admin ma Swaggera |
| 10. Rejestracja: API z wyłącznikiem w `.env`, strona `/register` | zrobione |
| RAG 1. Serwis `rag/`: dane ATT&CK for ICS 20.1, baza wiedzy, API do przeglądania ([rag/README.md](../rag/README.md)) | zrobione |
| RAG 2. Wyszukiwanie po opisie: bge-m3, `POST /api/search` w serwisie `rag/` | zrobione |
| RAG 4. Warstwa LLM: Gemini wybiera i uzasadnia techniki, `POST /api/analyze` w serwisie `rag/` | zrobione |
| RAG 5. Wzbogacenie opisu: Gemini -> wyszukiwanie -> Gemini, ocena na prawdziwych incydentach | zrobione |
| RAG 3. Podpięcie do czatu: kontener `rag` w docker-compose, provider w backendzie, karty technik we frontendzie | zrobione |
| 11. Odporność czatu na błędy modelu: zapis dopiero po odpowiedzi, 502 przy błędzie dostawcy, limit historii | zrobione |

## Dostępne endpointy

| Metoda | Ścieżka | Dostęp | Co robi |
|---|---|---|---|
| GET | `/api/health` | publiczny | Stan aplikacji i bazy: 200 albo 503, gdy baza nie odpowiada |
| POST | `/api/auth/login` | publiczny | Logowanie (formularz: `username` = e-mail, `password`), zwraca token JWT |
| POST | `/api/auth/register` | publiczny | Rejestracja (JSON: `email`, `password`, `display_name`), zakłada konto `user` i zwraca token; 403, gdy rejestracja wyłączona |
| GET | `/api/auth/options` | publiczny | Czy rejestracja jest włączona (`registration_enabled`) |
| GET | `/api/auth/me` | zalogowany | Dane zalogowanego użytkownika |
| POST | `/api/users` | admin | Załóż konto (e-mail, hasło min. 8 znaków, nazwa, rola) |
| GET | `/api/users` | admin | Lista kont, od najstarszego |
| GET | `/api/users/{id}` | admin | Szczegóły konta |
| PATCH | `/api/users/{id}` | admin | Zmień nazwę, rolę, aktywność lub hasło |
| GET | `/api/models` | zalogowany | Dostępne modele z oznaczeniem domyślnego |
| GET | `/api/conversations` | zalogowany | Moje rozmowy, od ostatnio aktywnej; `?archived=true` pokazuje archiwum |
| POST | `/api/conversations` | zalogowany | Nowa rozmowa (opcjonalnie `title`, `model`) |
| GET | `/api/conversations/{id}` | właściciel | Szczegóły rozmowy |
| PATCH | `/api/conversations/{id}` | właściciel | Zmień tytuł, model, archiwizuj |
| DELETE | `/api/conversations/{id}` | właściciel | Usuń rozmowę razem z wiadomościami |
| GET | `/api/conversations/{id}/messages` | właściciel | Wiadomości rozmowy, od najstarszej |
| POST | `/api/conversations/{id}/messages` | właściciel | Wyślij prompt (formularz: `content`, opcjonalnie `model`), zwraca obie wiadomości i rozmowę |

Pełna dokumentacja z możliwością wywołania: http://localhost:8080/api/docs

### Kody błędów

Każdy błąd aplikacji ma postać `{"detail": "komunikat po polsku"}`.

| Kod | Kiedy |
|---|---|
| 401 | brak tokenu, token nieważny lub wygasły, złe dane logowania, konto nieaktywne |
| 403 | zwykły użytkownik próbuje operacji administratora; rejestracja przy `REGISTRATION_ENABLED=false` |
| 404 | zasób nie istnieje albo należy do innego użytkownika |
| 409 | e-mail jest już zajęty; admin próbuje zablokować siebie albo odebrać sobie rolę |
| 422 | błędne dane wejściowe (np. za krótkie hasło, pusty prompt, nieznany model, dodatkowe pole `role` w rejestracji). Przy błędach walidacji FastAPI `detail` jest listą pól; frontend pokazuje wtedy „Sprawdź poprawność wpisanych danych”. |
| 502 | dostawca modelu zgłosił `ModelUnavailableError` albo rzucił nieprzewidziany wyjątek; wiadomość nie jest zapisywana |

## Jak to działa

### Droga żądania

```
przeglądarka --> nginx (kontener frontend, :8080)
                   |-- /api/...  --> backend FastAPI (:8000) --> MongoDB (:27017)
                   '-- reszta    --> zbudowana aplikacja React (index.html)
```

Frontend i API są pod jednym adresem, więc przeglądarka nie potrzebuje CORS. nginx zwraca `index.html` dla każdego nieznanego adresu, dzięki czemu odświeżenie np. `/login` działa.

### Warstwy backendu

Każde żądanie przechodzi przez warstwy w jednym kierunku:

| Warstwa | Katalog | Odpowiada za | Nie robi |
|---|---|---|---|
| Kontroler | `app/controllers/` | przyjęcie żądania, wywołanie serwisu, kształt odpowiedzi | logiki, zapytań do bazy |
| Serwis | `app/services/` | logika biznesowa, zgłaszanie błędów domenowych | nic nie wie o HTTP |
| Repozytorium | `app/repositories/` | zapytania do MongoDB | logiki |
| Integracja z modelami | `app/llm/` | wywołania modeli: `RagProvider` (serwis `rag`) albo atrapa `MockProvider` | logiki rozmów, zapisu w bazie |
| Model | `app/models/` | kształt dokumentów w kolekcjach i indeksy | |
| Schemat | `app/schemas/` | kształt i walidacja danych wejściowych oraz wyjściowych API | |

Pozostałe elementy:

- `app/dependencies.py` tworzy obiekty i łączy warstwy przez `Depends`, w kolejności: konfiguracja → repozytoria → serwisy → zalogowany użytkownik. W testach dowolną warstwę można podmienić przez `app.dependency_overrides`.
- `app/core/exceptions.py` zawiera błędy domenowe (`AuthenticationError`, `PermissionDeniedError`, `NotFoundError`, `ConflictError`, `InvalidRequestError`). Serwis zgłasza błąd, a `app/core/error_handlers.py` zamienia go na kod HTTP z polem `detail`.
- `app/core/config.py` czyta konfigurację ze zmiennych środowiskowych i pliku `.env`.

### Logowanie

1. Użytkownik wysyła e-mail i hasło z formularza na `/login`. Frontend robi `POST /api/auth/login` jako formularz (`username`, `password`).
2. `AuthService.login`:
   - zamienia e-mail na małe litery i szuka konta,
   - od razu odrzuca hasło dłuższe niż 128 znaków (ten sam błąd 401, bez liczenia hasha),
   - sprawdza hasło przez argon2 w puli wątków (`run_in_threadpool`), żeby liczenie hasha nie blokowało innych żądań. Gdy konto nie istnieje, i tak liczy hash na sztucznym haśle, żeby czas odpowiedzi nie zdradzał, czy e-mail jest w bazie,
   - przy złym e-mailu i przy złym haśle zwraca ten sam błąd 401 „Nieprawidłowy e-mail lub hasło”,
   - odrzuca konto nieaktywne,
   - zapisuje `last_login_at` i wystawia token JWT (HS256, `sub` = id użytkownika, `ver` = wersja tokenu konta, ważny `JWT_EXPIRE_MINUTES` minut). Zapisywane jest tylko to jedno pole (`UserRepository.record_login`), a `ver` pochodzi z chwili sprawdzenia hasła. Dzięki temu zmiana hasła przez admina w trakcie czyjegoś logowania nie zostaje cofnięta, a token z takiego logowania od razu jest nieważny.
3. Frontend zapisuje token w `localStorage` (klucz `mitreai.accessToken`), pobiera `GET /api/auth/me` i zapamiętuje użytkownika w `AuthProvider`.
4. Każde kolejne żądanie z frontendu ma nagłówek `Authorization: Bearer <token>`, który dokleja `api/client.ts`.
5. Po stronie backendu chroniony endpoint korzysta z `CurrentUserDep`. Ta zależność odczytuje token, sprawdza podpis i datę ważności, ładuje użytkownika z bazy i sprawdza, czy konto jest aktywne i czy `ver` z tokenu równa się `token_version` konta. Dzięki temu dezaktywacja konta i zmiana hasła odcinają dostęp od razu, także z wcześniej wydanym tokenem.
6. Endpointy administratora korzystają z `AdminUserDep`, która dodatkowo wymaga roli `admin` (inaczej 403).
7. Po odświeżeniu strony `AuthProvider` odczytuje token z `localStorage` i pyta `/api/auth/me`. Gdy token wygasł, usuwa go i `RequireAuth` przenosi na `/login`.
8. Wylogowanie usuwa token z przeglądarki.

### Konta użytkowników

- Przy każdym starcie backend sprawdza, czy w bazie jest aktywny administrator. Jeśli nie ma, zakłada konto z `ADMIN_EMAIL` i `ADMIN_PASSWORD`. Restart nie tworzy duplikatów.
- Jeśli adres z `ADMIN_EMAIL` ma już zwykłe konto (np. ktoś je zarejestrował), backend nie nadaje mu automatycznie roli admina, bo dałoby to uprawnienia obcej osobie. Zapisuje ostrzeżenie w logach i normalnie startuje; trzeba wtedy ustawić inny `ADMIN_EMAIL` albo nadać rolę ręcznie w bazie.
- Konto można założyć samemu przez rejestrację (opis niżej) albo może je założyć administrator przez `POST /api/users`. E-mail jest zapisywany małymi literami i musi być unikalny (409 przy duplikacie).
- Zajęty e-mail jest wykrywany dwa razy: `UserService.create_user` sprawdza go przed liczeniem hasha (szybka odpowiedź 409), a unikalny indeks w bazie łapie przypadek dwóch rejestracji naraz. `UserRepository.create` zamienia błąd duplikatu indeksu `email` na `EmailTakenError` (409); duplikat innego indeksu przepuszcza dalej.
- `PATCH /api/users/{id}` zmienia tylko przesłane pola, także w bazie (`$set`, a dla wersji tokenu `$inc`), więc dwie równoczesne zmiany tego samego konta, np. dezaktywacja w czasie liczenia hasha nowego hasła, nie nadpisują się nawzajem. Nowe hasło jest od razu hashowane i zwiększa `token_version`, więc wszystkie wcześniej wydane tokeny tego konta przestają działać. Dezaktywacja (`is_active: false`) odcina dostęp natychmiast. Zmiana nazwy czy roli nie wylogowuje.
- Administrator nie może zablokować własnego konta ani odebrać sobie roli `admin` (409), żeby system nie został bez administratora.
- Kont nie da się usunąć. Zamiast tego się je dezaktywuje, a historia rozmów zostaje.

### Rejestracja

1. Ekran logowania pyta `GET /api/auth/options`. Gdy `registration_enabled` jest `true`, pokazuje link „Nie masz konta? Zarejestruj się”, w przeciwnym razie napis „Konto zakłada administrator.”.
2. Strona `/register` ma pola: nazwa wyświetlana, e-mail, hasło i powtórzenie hasła. Przed wysłaniem sprawdza, czy nazwa nie jest pusta, czy hasło ma co najmniej 8 znaków i czy oba hasła są takie same.
3. Frontend wysyła `POST /api/auth/register` (JSON). `RegisterRequest` odrzuca każde pole spoza listy, więc nie da się przez rejestrację przesłać np. `role: admin` (422).
4. `AuthService.register`:
   - przy `REGISTRATION_ENABLED=false` zgłasza `PermissionDeniedError` (403),
   - zakłada konto z rolą `user` przez `UserService.create_user` (e-mail małymi literami, hasło argon2),
   - wystawia token tą samą metodą co logowanie (`_issue_token`: zapis `last_login_at` i JWT).
5. Frontend zapisuje token i pobiera `/api/auth/me` tą samą ścieżką co przy logowaniu (`AuthProvider.startSession`), więc po rejestracji użytkownik jest od razu zalogowany i trafia na czat.
6. Przy wyłączonej rejestracji strona `/register` pokazuje kartę „Rejestracja jest wyłączona” z linkiem do logowania. Do odpowiedzi backendu pokazuje sam nagłówek, więc formularz nie mignie, zanim zastąpi go ta karta.

### Rozmowy

- Każda rozmowa ma właściciela (`user_id`). `ConversationService.get_conversation` zwraca 404, gdy rozmowa nie istnieje albo należy do kogoś innego. Wszystkie operacje na rozmowie i jej wiadomościach przechodzą przez tę metodę. Administrator też nie widzi cudzych rozmów.
- Lista jest posortowana po `updated_at` malejąco. `updated_at` zmienia się tylko przy nowej wiadomości, więc zmiana tytułu czy archiwizacja nie przestawiają kolejności.
- Archiwizacja (`is_archived: true`) chowa rozmowę z listy. Archiwum pokazuje `?archived=true`.
- Usunięcie kasuje najpierw wiadomości rozmowy, potem samą rozmowę.
- Zmiana tytułu, modelu i archiwizacja zmieniają w bazie tylko przesłane pola (`$set` bez upsertu). Rozmowa usunięta w międzyczasie nie wraca, a zmiana kończy się 404.

### Wysyłanie promptu

`MessageService.send_message`:

1. Sprawdza, czy rozmowa należy do użytkownika.
2. Ustala model: ten z formularza, a jeśli go nie ma, model rozmowy. Model spoza `AVAILABLE_MODELS` daje 422 „Nieznany model”.
3. Pobiera ostatnie wiadomości rozmowy (razem z nowym promptem najwyżej `LLM_HISTORY_LIMIT`, domyślnie 20) i przekazuje je dostawcy modelu (`LLMProvider.generate`). Nowy prompt nie jest jeszcze zapisany. `RagProvider` wysyła z tej historii do Gemini najwyżej 6 wcześniejszych wiadomości.
4. Gdy dostawca zgłosi `ModelUnavailableError` albo rzuci nieprzewidziany wyjątek, kończy żądaniem 502 i nic nie zapisuje, więc ten sam prompt można wysłać jeszcze raz. Inne błędy aplikacji zgłoszone przez dostawcę (np. `InvalidRequestError`) zachowują swój kod (np. 422). Nieprzewidziany wyjątek trafia do logów, a użytkownik widzi „Model nie odpowiada. Spróbuj ponownie za chwilę.”
5. Po odpowiedzi zapisuje wiadomość użytkownika (`role: user`) i odpowiedź (`role: assistant`) razem z nazwą modelu, tokenami i polem `analysis`.
6. Aktualizuje rozmowę: `updated_at`, model (wybrany model zostaje modelem rozmowy) i tytuł. Tytuł powstaje tylko wtedy, gdy rozmowa go jeszcze nie ma: z pierwszej linii promptu, maksymalnie 60 znaków. `ConversationRepository.register_message` zmienia tylko te pola (`$set`) i niczego nie wstawia, więc zmiana nazwy albo archiwizacja zrobiona w czasie odpowiedzi modelu zostaje. Gdy rozmowę w tym czasie usunięto, usuwa zapisane przed chwilą wiadomości i kończy 404, więc w bazie nie zostają wiadomości bez rozmowy.
7. Zwraca obie wiadomości i zaktualizowaną rozmowę, żeby frontend mógł od razu odświeżyć czat i panel boczny.

Prompt jest przesyłany jako formularz, a nie JSON, bo w kroku 7 dojdą do niego pliki. Pusty prompt (same spacje albo inne niewidoczne znaki, np. separator `\x1c`) i prompt dłuższy niż 20 000 znaków dają 422, zanim backend wywoła model.

### Modele językowe

- Lista modeli pochodzi z `AVAILABLE_MODELS` w `.env` (lista JSON). Pierwszy jest domyślny. Obsługuje ją `ModelService`: buduje listę z oznaczeniem modelu domyślnego (kontroler `/api/models` tylko ją zwraca) i sprawdza, czy wybrany model jest na liście.
- `app/llm/provider.py` definiuje interfejs `LLMProvider` z jedną metodą `generate(model, history)`, która zwraca `ModelReply` (treść, tokeny, `analysis`). `history` to ostatnie wiadomości rozmowy od najstarszej, a ostatni element to bieżący prompt.
- Dostawca nie zapisuje niczego w bazie. Gdy chce zgłosić błąd zamiast odpowiedzi, rzuca `ModelUnavailableError` z komunikatem po polsku (502, patrz „Wysyłanie promptu”).
- Gdy ustawiony jest `RAG_URL` (w docker-compose ustawia się sam), odpowiada `RagProvider` (`app/llm/rag_provider.py`):
  - wysyła ostatnią wiadomość użytkownika do serwisu `rag` (`POST /api/analyze`, `input_type: auto`),
  - model `attack-search` oznacza samo wyszukiwanie (`use_llm: false`, opis nie trafia do Google), każdy inny: wyszukiwanie + Gemini,
  - cały wynik zapisuje w `analysis` wiadomości (z niego frontend rysuje karty technik), a w `content` krótki tekst: ocena modelu i lista technik z uzasadnieniami,
  - gdy serwis `rag` nie odpowiada (np. jeszcze się uruchamia), zwraca odpowiedź „Serwis analizy … chwilowo niedostępny”, więc wiadomość nie zostaje bez odpowiedzi.
- Bez `RAG_URL` (np. backend uruchomiony bez Dockera) odpowiada atrapa `MockProvider` („Odpowiedź z modelu <nazwa>”).
- Frontend: `MessageBubble` sprawdza, czy `analysis` ma kształt wyniku RAG (`types/analysis.ts`), i wtedy zamiast tekstu pokazuje `AnalysisView`: ocenę modelu, rozpoznane typy urządzeń i karty technik (ID i nazwa z linkiem do MITRE, taktyki, uzasadnienie, mitygacje).

### Baza danych

| Kolekcja | Zawartość | Indeksy |
|---|---|---|
| `users` | konta: e-mail, hash hasła, nazwa, rola, aktywność | `email` (unikalny) |
| `conversations` | rozmowy: właściciel, tytuł, model, daty, archiwum | `(user_id, updated_at malejąco)` |
| `messages` | wiadomości: rozmowa, rola, treść, model, tokeny, `analysis` | `(conversation_id, created_at)` |
| `documents` | metadane plików dołączonych do wiadomości | `message_id` |

Kolekcje i indeksy zakłada Beanie przy starcie backendu. `documents` czeka na krok 7. Wiadomości są sortowane po `created_at`, a przy tej samej dacie po `_id`, bo Mongo zapisuje czas z dokładnością do milisekundy. Szczegóły pól: [PLAN_BACKEND.md, sekcja 5](PLAN_BACKEND.md#5-model-danych).

### Frontend

| Katalog | Zawartość |
|---|---|
| `src/pages/` | widoki pod adresami: `ChatPage` (`/` nowa rozmowa, `/c/:conversationId` istniejąca), `LoginPage` (`/login`), `RegisterPage` (`/register`), `NotFoundPage` |
| `src/components/ui/` | ogólne elementy: `Button`, `TextInput`, `StatusBadge`, `FormError`, `Icons` |
| `src/components/layout/` | `AppLayout` (układ, menu na telefon) i `Sidebar` (panel boczny jak w ChatGPT) |
| `src/components/auth/` | `AuthCard` (wspólna karta ekranów logowania i rejestracji), `RequireAuth` (przekierowuje niezalogowanych na `/login`), `AccountPanel` (nazwa, e-mail, „Wyloguj”) |
| `src/components/conversations/` | `ConversationList` i `ConversationListItem` (historia, zmiana nazwy, usuwanie) |
| `src/components/chat/` | `ChatComposer` (pole wiadomości), `MessageList` i `MessageBubble` (wiadomości), `ModelSelect` (wybór modelu) |
| `src/components/system/` | `BackendStatusBadge` (kropka stanu backendu i bazy) |
| `src/context/` | `AuthProvider` (zalogowany użytkownik) i `ConversationsProvider` (lista rozmów wspólna dla panelu i czatu) |
| `src/hooks/` | `useAuth`, `useAuthOptions` (stan rejestracji: `loading`, `enabled`, `disabled` albo `unknown`, gdy nie udało się go pobrać; do odpowiedzi ekran logowania nie pokazuje linku, a strona rejestracji formularza), `useConversations`, `useChat` (rozmowa i wysyłanie), `useModels`, `useBackendHealth` |
| `src/api/` | `client.ts` (fetch z tokenem i obsługą błędów) i po jednym pliku na zasób: `authApi`, `conversationsApi`, `messagesApi`, `modelsApi`, `healthApi` |
| `src/types/` | typy odpowiedzi API: `auth.ts`, `chat.ts`, `health.ts` |

### Czat we frontendzie

1. `AppLayout` opakowuje zalogowaną część w `ConversationsProvider`, który raz pobiera listę rozmów. Panel boczny i czat korzystają z tej samej listy, więc nowa rozmowa, nowy tytuł czy usunięcie od razu widać w obu miejscach.
2. `ChatPage` bierze `conversationId` z adresu i przekazuje go do `useChat`. Hook pobiera rozmowę i jej wiadomości. Nieistniejąca albo cudza rozmowa pokazuje „Nie znaleziono rozmowy”.
3. Wysłanie wiadomości (`useChat.send`):
   - od razu pokazuje wiadomość użytkownika i wskaźnik „pisze”,
   - na stronie `/` najpierw zakłada rozmowę (`POST /api/conversations`) z wybranym modelem,
   - wysyła prompt (`POST .../messages` jako `FormData`, gotowe pod pliki z kroku 7),
   - podmienia tymczasową wiadomość na odpowiedź z serwera i aktualizuje rozmowę na liście (tytuł, kolejność),
   - po nowej rozmowie przechodzi na `/c/<id>` bez ponownego pobierania tego, co już ma.
4. Przy błędzie tymczasowa wiadomość znika, nad polem pojawia się komunikat, a tekst wraca do pola, żeby można było wysłać go jeszcze raz.
5. Wybór modelu: domyślnie model rozmowy (dla nowej rozmowy model domyślny z `/api/models`). Zmieniony model idzie z następną wiadomością, a backend zapisuje go jako model rozmowy.
6. Stan w `useChat` jest przypisany do konkretnej rozmowy, a „ładowanie” i „pusta rozmowa” wynikają z porównania z adresem. Dzięki temu efekt tylko pobiera dane i nie ustawia stanu synchronicznie (zgodnie z regułą `set-state-in-effect`).
7. Gdy serwer odrzuci token (401), `api/client.ts` wysyła zdarzenie `mitreai:unauthorized`, a `AuthProvider` wylogowuje użytkownika i przenosi go na `/login`.
8. Na ekranach węższych niż 768 px panel boczny chowa się za przyciskiem menu i wysuwa nad treść; kliknięcie w tło albo w rozmowę go zamyka.

### Testy

83 testy backendu (`uv run pytest`). Testy z bazą działają na prawdziwym MongoDB w osobnej bazie `mitreai_test`, czyszczonej po każdym teście. Fixture'y `admin_headers`, `user_headers` i `other_user_headers` z `tests/conftest.py` dają gotowe nagłówki z tokenem.

Testy nie korzystają z modelu podpiętego w aplikacji. `tests/conftest.py` podmienia `get_llm_provider` na `FakeLLMProvider` z `tests/fakes.py`, który odpowiada „Testowa odpowiedź modelu <nazwa>” i zapisuje, z jaką historią go wywołano (fixture `llm_provider`). Atrapa potrafi też rzucić wyjątek (`llm_provider.error`), co sprawdza obsługę awarii modelu. Dzięki temu testy API nie łączą się z serwisem `rag` i są szybkie, darmowe i powtarzalne. `MockProvider` i `RagProvider` mają osobne testy w `test_llm.py` i `test_rag_provider.py`.

| Plik | Co sprawdza |
|---|---|
| `test_health.py` | health z podmienionym repozytorium, bez bazy (200, 503, Swagger pod `/api`) |
| `test_llm.py` | odpowiedź `MockProvider` z nazwą modelu |
| `test_rag_provider.py` | `RagProvider` z podmienionym serwerem HTTP: ostatnia wiadomość z historią, samo wyszukiwanie bez historii, pomijanie komunikatów o niedostępności w historii, odpowiedź zamiast błędu przy niedostępnym serwisie, tekst odpowiedzi |
| `test_security.py` | hashowanie haseł i tokeny (wersja w tokenie, stary token bez wersji, wygasły, podpisany innym kluczem, uszkodzony) |
| `test_auth.py` | admin przy starcie bez duplikatów, start przy `ADMIN_EMAIL` zajętym przez zwykłe konto, nowy admin gdy dotychczasowy jest nieaktywny, logowanie niezależne od wielkości liter, za długie hasło, te same błędy dla złego e-maila i hasła, `/me`, dezaktywacja konta, zmiana hasła w trakcie logowania nie zostaje cofnięta |
| `test_user_repository.py` | duplikat e-maila jako `EmailTakenError`, duplikat innego indeksu przepuszczony dalej |
| `test_registration.py` | rejestracja z od razu zalogowaniem i rolą `user`, późniejsze logowanie, duplikat e-maila (także inną wielkością liter i przy dwóch rejestracjach naraz), odrzucenie pola `role`, walidacja danych, `/api/auth/options`, wyłączona rejestracja (403) |
| `test_users.py` | zakładanie kont, duplikat, za krótkie hasło, 403 dla zwykłego użytkownika, dezaktywacja, reset hasła i wylogowanie starych sesji, zmiana nazwy bez wylogowania, admin nie może zablokować siebie, dezaktywacja w czasie zmiany hasła nie zostaje cofnięta, 404 |
| `test_conversations.py` | model domyślny, nieznany model, lista tylko własnych rozmów, 404 dla cudzej rozmowy, zmiana tytułu i modelu, archiwum, usuwanie z wiadomościami, zmiana rozmowy usuniętej w międzyczasie (404, rozmowa nie wraca) |
| `test_model_failures.py` | błąd modelu daje 502 i nic nie zapisuje, nieprzewidziany wyjątek dostawcy jako 502, błąd domenowy dostawcy z własnym kodem, ponowne wysłanie po awarii, limit historii przekazywanej modelowi (także limit 1) |
| `test_messages.py` | odpowiedź modelu, przekazanie modelowi historii rozmowy, tytuł z promptu i jego skracanie, wybór modelu, nieznany model, pusty prompt, prompt z samych niewidocznych znaków, tytuł z takiego promptu, kolejność wiadomości, przesuwanie rozmowy na górę listy, cudza rozmowa, lista modeli, usunięcie i zmiana nazwy rozmowy w czasie odpowiedzi modelu |

## Znane ograniczenia

- Token jest w `localStorage`. Skrypt wstrzyknięty na stronę (XSS) mógłby go odczytać. Bezpieczniejszy wariant to ciasteczko `httpOnly`.
- Wylogowanie tylko usuwa token z przeglądarki. Sam token działa do końca ważności (domyślnie 60 minut). Nie ma refresh tokenów.
- Brak limitu prób logowania i rejestracji.
- Rejestracja nie potwierdza adresu e-mail, a odpowiedź 409 zdradza, że dany e-mail ma już konto. Lokalnie to bez znaczenia; przed wystawieniem aplikacji do sieci warto ustawić `REGISTRATION_ENABLED=false` albo dodać weryfikację e-maila.
- Odpowiedzi są wyświetlane jako zwykły tekst, bez formatowania Markdown. Warto to dodać razem z prawdziwym modelem.
- Archiwum rozmów działa w API, ale nie ma go jeszcze w interfejsie.
- Usuwanie rozmowy potwierdza zwykłe okno przeglądarki (`confirm`), a błędy zmiany nazwy i usuwania pokazuje `alert`.
- Frontend nie ma testów automatycznych; jest sprawdzany ręcznie w przeglądarce.
- Listy rozmów, wiadomości i kont nie mają stronicowania.
- Czat analizuje każdą wiadomość osobno (do serwisu RAG trafia tylko ostatnia wiadomość użytkownika), więc dopytania w stylu „a co z drugim sterownikiem?” nie znają kontekstu rozmowy.
- Czat nie pyta, czy opis dotyczy urządzenia, zagrożenia czy incydentu: serwis RAG szuka obiema drogami (`input_type: auto`), a Gemini sam ocenia rodzaj opisu.
- `npm audit` zgłasza 5 podatności `high` w `picomatch`. To narzędzie używane tylko przy budowaniu, nie trafia do przeglądarki.
- Backend działa na Pythonie 3.13. Instalacja 3.12 przez uv nie działała na komputerze deweloperskim.

## Dziennik zmian

### 2026-12-05: poprawki po trzecim code review

- Prompt z samych niewidocznych znaków (np. `\x1c`) daje 422 i nie trafia do modelu. Wcześniej przechodził walidację, bo Pydantic i Python inaczej rozumieją białe znaki, a tworzenie tytułu kończyło się błędem 500 po zapisaniu wiadomości.
- `title_from_prompt` zwraca pusty tytuł zamiast rzucać wyjątek, gdy w prompcie nie ma widocznego tekstu.
- Frontend: strona `/register` do odpowiedzi backendu pokazuje sam nagłówek, więc przy wyłączonej rejestracji formularz już nie mruga.
- 2 nowe testy (razem 83); oba nie przechodziły na wcześniejszym kodzie.

### 2026-12-05: poprawki po drugim code review

- Zmiana konta przez admina zapisuje tylko przesłane pola (`$set`, `$inc` dla wersji tokenu). Wcześniej zapis całego konta po liczeniu hasha mógł cofnąć równoczesną dezaktywację.
- Zmiana tytułu, modelu i archiwizacja rozmowy przez `$set` bez upsertu: nie przywraca rozmowy usuniętej w międzyczasie (404).
- Po odpowiedzi modelu najpierw zapis wiadomości, potem rozmowy; gdy rozmowy już nie ma, wiadomości są usuwane, więc nie zostają w bazie bez rozmowy.
- Frontend: ekran logowania nie pokazuje linku „Zarejestruj się” przed odpowiedzią backendu, więc przy wyłączonej rejestracji link już nie mruga.
- `UserRepository.save` i `ConversationRepository.save` usunięte, bo nic ich już nie używa.
- 2 nowe testy (razem 81); oba nie przechodziły na wcześniejszym sposobie zapisu.

### 2026-12-05: poprawki po code review

- `LLM_HISTORY_LIMIT=1` wysyłał do modelu całą rozmowę (`limit(0)` w MongoDB to brak limitu); teraz tylko sam prompt.
- Logowanie zapisuje tylko `last_login_at` zamiast całego konta, więc nie cofa równoczesnej zmiany hasła i nie przywraca starych tokenów.
- Po odpowiedzi modelu rozmowa jest aktualizowana przez `$set` bez upsertu: usunięta w tym czasie rozmowa nie wraca (404), a zmiana nazwy i archiwizacja zostają.
- Błędy aplikacji zgłoszone przez dostawcę modelu zachowują swój kod HTTP zamiast ogólnego 502.
- Frontend: link „Zarejestruj się” widać także wtedy, gdy nie udało się pobrać `/api/auth/options`; długość hasła liczona w znakach jak w backendzie (emoji to jeden znak).
- Opis `LLM_HISTORY_LIMIT` mówi, że RAG i tak bierze najwyżej 6 wcześniejszych wiadomości.
- 5 nowych testów (razem 79); każdy z nich nie przechodził na kodzie sprzed poprawek.

### 2026-12-05: scalenie z main i odporność czatu na błędy modelu

- Gałąź z rejestracją połączona z `main` (serwis RAG, `RagProvider`, karty technik). Konflikty tylko w `.env.example` i dokumentacji.
- `MessageService` najpierw pyta model, a dopiero potem zapisuje obie wiadomości. Błąd dostawcy nie zostawia w rozmowie wiadomości bez odpowiedzi.
- Nowy błąd `ModelUnavailableError` (HTTP 502). Nieprzewidziany wyjątek dostawcy jest logowany i zamieniany na 502 „Model nie odpowiada…” zamiast 500.
- Do modelu trafia najwyżej `LLM_HISTORY_LIMIT` ostatnich wiadomości (domyślnie 20) zamiast całej rozmowy (`MessageRepository.list_recent`).
- Testy: `tests/helpers.py` ma wspólne `override_settings`, `new_conversation_id` i `send_message`; nowy plik `test_model_failures.py`. Razem 74 testy.

### 2026-12-04: wzbogacenie opisu (Gemini -> wyszukiwanie -> Gemini)

- Przed wyszukiwaniem Gemini przeformułowuje opis: jedno zdanie, jak go rozumie, rodzaj opisu, typy urządzeń z listy MITRE (np. „Siemens S7-1500” -> PLC) i 1-3 zapytania po angielsku. Wyszukiwanie łączy wyniki z oryginału i tych zapytań (RRF), potem Gemini wybiera techniki jak dotąd.
- Czat pokazuje „Jak zrozumiano opis”, a po rozwinięciu zapytania, którymi szukano.
- Nowy zbiór oceny `rag/eval/real_incidents.jsonl`: 16 prawdziwych incydentów ICS (m.in. FrostyGoop 2024, Polska 2025, wodociągi w USA 2026, Ukraina 2015-2022, Triton, Stuxnet) opisanych językiem operatora, z technikami przypisanymi przez MITRE.
- Wyniki: F1 na scenariuszach z badań 0.82 -> 0.91 (EN) i 0.85 -> 0.88 (PL); na prawdziwych incydentach 0.56 -> 0.63 (EN), PL bez zmian (0.63), a poprawne techniki częściej trafiają do kandydatów (PL 0.70 -> 0.83). Szczegóły w [rag/README.md](../rag/README.md#wzbogacenie-opisu-gemini---wyszukiwanie---gemini).
- Koszt: dwa zapytania do Gemini na wiadomość; wyłączenie: `RAG_QUERY_EXPANSION=false`.

### 2026-12-03: poprawki po code review

- Start backendu nie pada, gdy `ADMIN_EMAIL` ma już zwykłe konto; przy starcie liczy się tylko aktywny administrator.
- Hashowanie i sprawdzanie haseł (argon2) w puli wątków, więc nie blokuje innych żądań; zajęty e-mail jest odrzucany przed liczeniem hasha.
- Zmiana hasła zwiększa `token_version` konta i unieważnia wcześniej wydane tokeny.
- Logowanie odrzuca hasła dłuższe niż 128 znaków; limity długości hasła w jednym miejscu (`core/security.py`).
- `EmailTakenError` tylko dla duplikatu e-maila; mapowanie błędów na kody HTTP uwzględnia podklasy.
- Frontend: gdy konto powstanie, ale nie uda się od razu zalogować, strona rejestracji pokazuje „Konto zostało założone” z linkiem do logowania.
- 8 nowych testów (razem 63). Sprawdzone na działającej aplikacji: unieważnienie tokenu po resecie hasła, odrzucenie za długiego hasła, komunikat po symulowanym błędzie sieci.

### 2026-12-03: rejestracja

- Backend: `POST /api/auth/register` (konto `user` i od razu token), `GET /api/auth/options`, wyłącznik `REGISTRATION_ENABLED` w `.env`.
- Unikalność e-maila pilnowana przez indeks w bazie; duplikat, także przy równoczesnych rejestracjach, daje 409.
- Logowanie i rejestracja wystawiają token jedną metodą (`AuthService._issue_token`).
- Frontend: strona `/register`, link z ekranu logowania, wspólny komponent `AuthCard`, komponent `FormError`, `register()` w `AuthProvider`.
- 10 nowych testów (razem 55). Sprawdzone w przeglądarce: link na ekranie logowania, różne hasła, rejestracja z polskimi znakami i przejście na czat, tryb z wyłączoną rejestracją.

### 2026-12-03: serwis RAG, etap 3 (podpięcie do czatu)

- Kontener `rag` w `docker-compose.yml` (port `127.0.0.1:8001`, klucz Gemini z `rag/.env`, model bge-m3 i indeks w wolumenach `rag-models` i `rag-index`, więc pobierają się i liczą tylko przy pierwszym starcie).
- Backend: `RagProvider` wysyła ostatnią wiadomość użytkownika do `POST /api/analyze` serwisu `rag` i zapisuje wynik w polu `analysis` wiadomości. Modele w czacie: `attack-gemini` (wyszukiwanie + Gemini) i `attack-search` (samo wyszukiwanie, bez LLM).
- Serwis `rag`: typ opisu `auto` (szuka technik wprost i przez rozpoznane urządzenia) i flaga `use_llm`.
- Frontend: `AnalysisView` rysuje odpowiedź jako karty technik (ID i nazwa z linkiem do MITRE, taktyki, uzasadnienie, mitygacje).

### 2026-12-02: serwis RAG, etap 4 (Gemini)

- `POST /api/analyze` w serwisie `rag/`: wyszukiwanie zwraca 20 kandydatów, Gemini wybiera 1-5 pasujących i uzasadnia je w języku użytkownika. Format odpowiedzi wymuszony schematem JSON z listą dozwolonych ID; serwis dodatkowo waliduje ID, a nazwy, taktyki, linki i mitygacje bierze z bazy ATT&CK.
- Plan awaryjny: bez klucza albo gdy Gemini nie odpowie, odpowiedź zawiera 5 pierwszych wyników wyszukiwania i komunikat dla użytkownika.
- Model `gemini-3.5-flash-lite` (darmowy próg), klucz w `rag/.env` (`RAG_GEMINI_API_KEY`), wzór w `rag/.env.example`.
- Na 32 scenariuszach (PL i EN) F1 wzrosło z ok. 0.49 (top-3 z wyszukiwania) do 0.82 EN / 0.85 PL; szczegóły i zastrzeżenia w [rag/README.md](../rag/README.md#wyszukiwanie--llm-etap-4).
- Sprawdzone: 47 testów (bez łączenia z internetem), ruff, `scripts/evaluate_llm.py` z prawdziwym Gemini, ręczne zapytania po polsku.

### 2026-12-02: serwis RAG, etap 2 (wyszukiwanie)

- `POST /api/search` w serwisie `rag/`: opis komponentu, zagrożenia albo incydentu (PL lub EN) -> techniki ATT&CK uszeregowane według podobieństwa. Komponent idzie przez 3 najpodobniejsze assety i techniki, które w nie celują.
- Model `BAAI/bge-m3` (przypięta rewizja), PyTorch w wersji CPU, indeks wektorów liczony raz i zapisywany w `rag/data/index/`.
- Jakość na 46 scenariuszach z badań zgodna z wynikami eksperymentów (nDCG@10 technik: 0.79 EN, 0.74 PL); znane ograniczenia opisane w [rag/README.md](../rag/README.md#znane-ograniczenia-sprawdzone-ręcznie).
- Sprawdzone: 35 testów, ruff, ocena `scripts/evaluate.py`, ręczne zapytania po polsku do uruchomionego serwisu.

### 2026-12-01: serwis RAG, etap 1 (dane ATT&CK)

- Nowy katalog `rag/`: osobny serwis FastAPI (Python 3.13, uv), który backend będzie wołał przez HTTP zamiast atrapy modelu. Osobno, żeby model embeddingów (ok. 2 GB, PyTorch) nie trafił do obrazu backendu.
- Pobieranie przypiętej wersji ATT&CK for ICS (20.1) ze sprawdzeniem SHA-256; parser STIX do bazy wiedzy w pamięci: taktyki, techniki i podtechniki, assety, mitygacje, detekcje, przykłady procedur, techniki wycofane z następcami.
- Endpointy tylko do odczytu pod `/api/attack/...`, opis w [rag/README.md](../rag/README.md).
- Sprawdzone: 27 testów (mały plik testowy i prawdziwy plik 20.1), ruff, ręczne wywołania uruchomionego serwisu.

### 2026-11-19: porządki w backendzie

- Oznaczenie modelu domyślnego przeniesione z kontrolera `/api/models` do `ModelService`.
- Testy dostały własną atrapę modelu (`FakeLLMProvider`) podpinaną w `conftest.py`, niezależną od modelu ustawionego w aplikacji.
- Nowe testy: przekazanie modelowi całej historii rozmowy i odpowiedź `MockProvider`.

### 2026-11-17: frontend czatu

- Panel boczny: lista rozmów od ostatnio aktywnej, „Nowa rozmowa”, zmiana nazwy (ołówek, Enter zapisuje, Esc anuluje) i usuwanie (kosz).
- Czat: wiadomości jako dymki, wskaźnik „pisze”, Enter wysyła, Shift+Enter nowa linia, automatyczne przewijanie, wybór modelu.
- Adresy rozmów `/c/<id>`, odświeżenie strony wczytuje rozmowę z serwera.
- Menu na telefon (przycisk w górnym pasku), więc na wąskim ekranie widać historię i „Wyloguj”.
- Automatyczne wylogowanie, gdy serwer odrzuci token.
- Sprawdzone w przeglądarce: pierwsza wiadomość zakłada rozmowę, zmiana modelu, druga rozmowa trafia na górę, przełączanie rozmów, zmiana nazwy przetrwa odświeżenie, usunięcie otwartej rozmowy wraca na `/`, menu na telefonie. Ruch sieciowy bez zbędnych zapytań.

### 2026-11-17: konta, rozmowy, wiadomości (API)

- Konta: `POST/GET /api/users`, `GET/PATCH /api/users/{id}`, tylko dla admina; ochrona przed zablokowaniem własnego konta.
- Rozmowy: pełny CRUD z kontrolą właściciela, archiwum, kaskadowe usuwanie wiadomości.
- Wiadomości: wysyłanie promptu z odpowiedzią atrapy modelu, historia rozmowy, automatyczny tytuł.
- Modele: `GET /api/models`, lista z `AVAILABLE_MODELS`, warstwa `app/llm/` z interfejsem `LLMProvider` i `MockProvider`.
- Nowy błąd domenowy `InvalidRequestError` (422).
- Sprawdzone: 43 testy oraz scenariusz przez nginx (admin zakłada konta, użytkownik rozmawia z atrapą, drugi użytkownik nie widzi cudzej rozmowy, usuwanie).

### 2026-11-17: dokumentacja

- `docs/URUCHOMIENIE.md` i ten plik. README stał się spisem treści.

### 2026-11-17: logowanie

- Backend: hasła argon2 (`pwdlib`), tokeny JWT (`PyJWT`), `/api/auth/login`, `/api/auth/me`, konto admina przy starcie, wspólna obsługa błędów domenowych.
- Frontend: działający formularz logowania, `AuthProvider`, ochrona tras, panel konta z wylogowaniem.
- `.env` jest teraz wymagany (`JWT_SECRET`).
- Sprawdzone: testy, logowanie w przeglądarce (poprawne i błędne hasło), utrzymanie sesji po odświeżeniu, wylogowanie.

### 2026-11-17: szkielet

- Trzy kontenery: frontend (React + Vite, nginx), backend (FastAPI, Python 3.13, uv), MongoDB 8.0.
- Backend w warstwach, `/api/health`, Swagger pod `/api/docs`, modele czterech kolekcji z indeksami.
- Frontend z `pages/` i `components/`, wygląd czatu z panelem bocznym.
