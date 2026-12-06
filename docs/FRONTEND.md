# Dokumentacja frontendu MitreAI

Frontend to aplikacja SPA napisana w **React 19**, **TypeScript** i **Vite 8**, bez ciężkich bibliotek UI — style bazują na **CSS Modules** i zmiennych CSS (`src/styles/global.css`). W produkcji aplikacja jest budowana w dwuetapowym `Dockerfile` (`node:24-alpine` → `nginx:1.28-alpine`) i serwowana przez **nginx**, który przekierowuje ruch `/api/` do kontenera `backend` (dzięki temu frontend i API działają pod jednym adresem bez CORS).

---

## 1. Stack i narzędzia

| Element | Narzędzie |
|---|---|
| Biblioteka UI i routing | React 19, React Router 8 |
| Bundler i serwer dev | Vite 8 (proxy `/api` → `http://localhost:8000`) |
| Język i stylowanie | TypeScript, CSS Modules |
| Linter i build | `oxlint` (`npm run lint`), `tsc -b && vite build` (`npm run build`) |
| Serwer produkcyjny | `nginx` ([frontend/nginx.conf](../frontend/nginx.conf), timeout proxy `150s` dla zapytań LLM) |

---

## 2. Struktura `frontend/src/`

```text
frontend/src/
├── main.tsx                    # punkt wejścia, AuthProvider + RouterProvider
├── router.tsx                  # definicja tras aplikacji
├── pages/                      # widoki podpięte pod adresy URL
│   ├── ChatPage.tsx            # główny widok czatu (nowa rozmowa / istniejąca rozmowa)
│   ├── LoginPage.tsx           # logowanie e-mailem i hasłem
│   ├── RegisterPage.tsx        # rejestracja (respektuje REGISTRATION_ENABLED)
│   └── NotFoundPage.tsx        # strona 404
├── components/
│   ├── layout/                 # AppLayout (układ z panelem bocznym i menu mobilnym), Sidebar
│   ├── auth/                   # RequireAuth, AuthCard, AccountPanel
│   ├── conversations/          # ConversationList, ConversationListItem (zmiana nazwy, usuwanie)
│   ├── chat/                   # MessageList, MessageBubble, AnalysisView, ChatComposer, ModelSelect
│   ├── system/                 # BackendStatusBadge (wskaźnik stanu API, bazy i RAG)
│   └── ui/                     # Button, TextInput, StatusBadge, FormError, Icons
├── context/                    # stan współdzielony: AuthProvider, ConversationsProvider
├── hooks/                      # useAuth, useAuthOptions, useBackendHealth, useChat, useConversations, useModels
├── api/                        # client.ts (fetch + Bearer token + 401), authApi, conversationsApi, messagesApi, modelsApi, healthApi
├── types/                      # typy TypeScript: analysis.ts, auth.ts, chat.ts, health.ts
└── styles/                     # global.css (motyw, zmienne kolorów i odstępów)
```

---

## 3. Routing i kluczowe widoki

| Trasa | Dostęp | Opis |
|---|---|---|
| `/` | Zalogowany (`RequireAuth`) | Nowa rozmowa — ekran powitalny z polem opisu i wyborem modelu |
| `/c/:conversationId` | Zalogowany (`RequireAuth`) | Istniejąca rozmowa z historią wiadomości; nieistniejąca/cudza pokazuje komunikat „Nie znaleziono rozmowy” |
| `/login` | Publiczny | Formularz logowania; pyta `/api/auth/options`, żeby pokazać link rejestracji tylko gdy jest włączona |
| `/register` | Publiczny | Rejestracja konta (walidacja długości hasła i zgodności powtórzenia) albo informacja o wyłączonej rejestracji |
| `*` | Publiczny | Widok 404 |

---

## 4. Jak działają główne mechanizmy

### Sesja i komunikacja z API (`AuthProvider`, `api/client.ts`)
- Po logowaniu lub rejestracji token JWT zapisywany jest w `localStorage` (klucz `mitreai.accessToken`), a `apiRequest()` dokleja nagłówek `Authorization: Bearer <token>` do każdego żądania.
- Gdy serwer zwróci `401`, `client.ts` emituje zdarzenie `mitreai:unauthorized`, na które reaguje `AuthProvider` — czyści token i przenosi użytkownika na `/login`.
- Pasek stanu (`BackendStatusBadge`) odpytuje `/api/health` i informuje, czy system jest gotowy (`online`), czy kontener `rag` jeszcze się uruchamia (`rag-loading`), czy działa tryb bez RAG (`mock`) albo wystąpił problem z bazą/backendem.

### Przepływ czatu (`useChat`, `ChatPage`, `ConversationsProvider`)
- `ConversationsProvider` utrzymuje wspólną listę rozmów dla panelu bocznego (`Sidebar`) i widoku czatu.
- Wysłanie promptu (`useChat.send`):
  1. Natychmiast wyświetla wiadomość użytkownika i animowany wskaźnik pisania.
  2. Na `/` najpierw zakłada rozmowę (`POST /api/conversations`), a następnie wysyła wiadomość jako `FormData` (`POST /api/conversations/{id}/messages`).
  3. Podmienia tymczasowy stan na zapisane wiadomości z serwera, aktualizuje tytuł oraz kolejność na liście rozmów i przechodzi na `/c/<id>`.
  4. W przypadku błędu (np. `502` z backendu) cofa tymczasową wiadomość, wyświetla komunikat błędu i przywraca tekst do pola wpisywania.
- Pod polem wpisywania (`ChatPage.tsx`) zmienia się podpowiedź w zależności od wybranego modelu: przy `attack-search` informuje o trybie lokalnym bez historii, a przy `attack-gemini` ostrzega przed wklejaniem poufnych danych produkcyjnych.

### Renderowanie wyników analizy (`MessageBubble`, `AnalysisView`)
- `MessageBubble` sprawdza przez `asAnalysis()` ([types/analysis.ts](../frontend/src/types/analysis.ts)), czy pole `analysis` wiadomości asystenta ma strukturę odpowiedzi RAG. Jeśli tak, renderuje `AnalysisView`; w przeciwnym razie wyświetla zwykły tekst.
- `AnalysisView` prezentuje:
  - rozwijaną sekcję **interpretacji i zapytań** z kroku 1 (gdy użyto wzbogacenia Gemini),
  - ogólne podsumowanie (`llm.summary`) lub komunikat trybu awaryjnego (`llm.message`),
  - listę **rozpoznanych typów urządzeń** (z linkami do MITRE ATT&CK),
  - **karty technik** o równej pełnej szerokości kolumny (`760px` — zarówno dla `attack-gemini`, jak i `attack-search`): ID i nazwa z linkiem do MITRE, tagi taktyk, uzasadnienie modelu, strategie wykrywania oraz rozwijaną listę mitygacji z opisem wdrożenia i standardami (IEC 62443, NIST),
  - stopkę z wersją ATT&CK, nazwą modelu i zastrzeżeniem o konieczności weryfikacji przez analityka.
- Wszystkie etykiety wewnątrz `AnalysisView` automatycznie przełączają się między **polskim** (`language === 'pl'` lub brak pola) a **angielskim** (dla zapytań po angielsku lub w innym języku obcym).

### Responsywność i znane ograniczenia UI
- Poniżej szerokości `768px` panel boczny chowa się za przyciskiem menu w górnym pasku.
- Archiwum rozmów jest gotowe w API, ale nie ma jeszcze przełącznika w interfejsie; potwierdzanie usunięcia i błędy akcji na liście rozmów używają natywnych okien przeglądarki (`confirm` / `alert`).
- Frontend nie posiada obecnie testów automatycznych (weryfikowany przez `oxlint`, `tsc -b` oraz testy ręczne w przeglądarce).
