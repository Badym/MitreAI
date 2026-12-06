# MitreAI

**MitreAI** to aplikacja czatu wspierająca analizę bezpieczeństwa systemów przemysłowych (ICS/OT). Na podstawie opisu komponentu (urządzenie, protokół, sposób dostępu), potencjalnego zagrożenia lub objawów incydentu wskazuje pasujące techniki **MITRE ATT&CK for ICS (v20.1)** wraz z uzasadnieniem, strategiami wykrywania oraz mitygacjami (m.in. ze standardami IEC 62443 i NIST).

Odpowiedzi generuje dwuetapowy silnik RAG (wyszukiwanie semantyczne `BAAI/bge-m3` + wybór i uzasadnienie przez Google Gemini z walidacją względem bazy STIX) albo w pełni lokalny tryb wyszukiwania `attack-search` bez wysyłania danych poza serwer.

```mermaid
flowchart LR
    U["Przeglądarka"] --> FE["frontend\nReact + Vite + nginx (:8080)"]
    FE -- "/api/..." --> BE["backend\nFastAPI + Beanie (:8000)"]
    BE --> DB[("mongo\nMongoDB 8.0 (:27017)")]
    BE -- "POST /api/analyze" --> RAG["rag\nATT&CK 20.1 + bge-m3 + Gemini (:8001)"]
```

## Dokumentacja

| Dokument | Zawartość |
|---|---|
| [docs/URUCHOMIENIE.md](docs/URUCHOMIENIE.md) | Konfiguracja `.env` i `rag/.env`, uruchomienie w Dockerze i lokalnie, testy, ewaluacja, rozwiązywanie problemów |
| [docs/BACKEND.md](docs/BACKEND.md) | Szczegółowa dokumentacja backendu: architektura warstwowa, model danych MongoDB, pełna referencja API, bezpieczeństwo, integracja RAG, testy |
| [docs/RAG.md](docs/RAG.md) | Szczegółowa dokumentacja serwisu RAG: baza STIX ATT&CK 20.1, embeddingi `bge-m3`, fuzja RRF, pipeline Gemini, zabezpieczenia, ewaluacja |
| [docs/FRONTEND.md](docs/FRONTEND.md) | Omówienie frontendu: struktura React/Vite, routing, przepływ czatu i renderowanie kart technik |

## Szybki start

1. Skopiuj konfigurację i uzupełnij `JWT_SECRET` (`openssl rand -hex 32`), `ADMIN_EMAIL`, `ADMIN_PASSWORD` oraz (opcjonalnie dla Gemini) klucz w `rag/.env`:
   ```bash
   cp .env.example .env
   cp rag/.env.example rag/.env
   ```
2. Uruchom kontenery:
   ```bash
   docker compose up --build -d
   ```
3. Otwórz aplikację pod **http://localhost:8080** (Swagger API: **http://localhost:8080/api/docs**).

Szczegółowa instrukcja uruchomienia i pierwszego startu (pobieranie modelu `bge-m3`) znajduje się w [docs/URUCHOMIENIE.md](docs/URUCHOMIENIE.md).
