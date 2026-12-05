FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.1 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/models

WORKDIR /app

# Zależności osobno, żeby zmiana kodu nie przebudowywała PyTorcha (wersja CPU, patrz pyproject.toml)
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY app ./app
ENV PATH="/app/.venv/bin:$PATH"

# Dane ATT&CK są częścią obrazu: przypięta wersja, suma SHA-256 sprawdzana przy pobraniu.
RUN python -m app.attack.source

# Model (ok. 2.2 GB) i indeks są w wolumenach (docker-compose.yml): pobierane i liczone przy
# pierwszym starcie, potem wczytywane z dysku.
RUN useradd --system --uid 10001 --no-create-home appuser \
    && mkdir -p /app/data/index /models \
    && chown -R appuser /app/data/index /models
USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
