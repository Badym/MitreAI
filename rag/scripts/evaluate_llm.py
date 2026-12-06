"""Czy LLM wybiera techniki lepiej niż „weź pierwsze k wyników wyszukiwania”?

Uruchomienie (z katalogu rag/, wymaga RAG_GEMINI_API_KEY):
    uv run python -m scripts.evaluate_llm eval/eval_queries.jsonl [--limit N] [--delay S] [--auto]
    uv run python -m scripts.evaluate_llm eval/real_incidents.jsonl --auto

Zbiory scenariuszy (rag/eval/):
- eval_queries.jsonl - 32 scenariusze z badań, opisy w stylu ATT&CK (PL i EN),
- real_incidents.jsonl - 16 prawdziwych incydentów (Ukraina 2015-2022, Triton, Stuxnet,
  FrostyGoop 2024, Polska 2025, wodociągi w USA 2026...) opisanych tak, jak opisałby je
  operator albo artykuł; poprawne techniki wzięte z tego, co MITRE przypisało danemu
  incydentowi (pole source).

--auto: rodzaj opisu „auto”, jak w czacie, zamiast podanego w scenariuszu.

Porównujemy trzy warianty:
- wyszukiwanie top-5 - bez LLM (model attack-search w czacie),
- wyszukiwanie + LLM - etap 4: LLM wybiera z 20 kandydatów,
- wzbogacenie + LLM - krok 1 (LLM przeformułowuje opis), wyszukiwanie z kilku zapytań, wybór.

Dla każdego scenariusza (PL i EN) porównujemy zbiór zwróconych technik z poprawnymi:
- precyzja - jaka część zwróconych technik jest poprawna (czy system nie „dorzuca” zbędnych),
- pokrycie (recall) - jaka część poprawnych technik została zwrócona,
- F1 - średnia harmoniczna obu,
- trafienie - czy wśród zwróconych jest choć jedna poprawna.
Osobno: pokrycie kandydatów - jaka część poprawnych technik jest w ogóle wśród 20 kandydatów,
których dostaje LLM (tego, czego tam nie ma, LLM nie wybierze).

Odpowiedzi modelu zapisujemy w data/llm_eval_cache.jsonl (klucz: model + tekst + kandydaci),
więc ponowne uruchomienie nie zużywa limitu darmowego progu. --delay to pauza między
zapytaniami do API (limit zapytań na minutę).
"""

import argparse
import hashlib
import json
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np

from app.analyze.schemas import AnalyzeRequest
from app.analyze.service import FALLBACK_TOP
from app.core.config import get_settings
from app.llm.base import LLMError, LLMResult, QueryExpansion, Selection
from app.llm.prompt import prompt_fingerprint
from app.search.schemas import InputType
from app.services import build_services_from_settings


def set_metrics(returned: list[str], relevant: set[str]) -> dict[str, float]:
    hits = len(set(returned) & relevant)
    precision = hits / len(returned) if returned else 0.0
    recall = hits / len(relevant)
    f1 = 2 * precision * recall / (precision + recall) if hits else 0.0
    return {
        "precyzja": precision,
        "pokrycie": recall,
        "F1": f1,
        "trafienie": float(hits > 0),
        "liczba": float(len(returned)),
    }


class CachedLLM:
    """Opakowanie LLM z pamięcią odpowiedzi w pliku (oba kroki: expand i select)."""

    def __init__(self, llm, cache_file: Path, delay: float) -> None:
        self.llm = llm
        self.model = llm.model
        self.cache_file = cache_file
        self.delay = delay
        self.cache: dict[str, dict] = {}
        self.api_calls = 0
        if cache_file.is_file():
            for line in cache_file.read_text(encoding="utf-8").splitlines():
                entry = json.loads(line)
                self.cache[entry["key"]] = entry["result"]

    def _cached(self, raw: list, call) -> dict:
        key = hashlib.sha256(json.dumps(raw).encode()).hexdigest()
        if key not in self.cache:
            if self.api_calls:
                time.sleep(self.delay)
            self.api_calls += 1
            stored = asdict(call())
            self.cache[key] = stored
            with self.cache_file.open("a", encoding="utf-8") as file:
                file.write(json.dumps({"key": key, "result": stored}, ensure_ascii=False) + "\n")
        return self.cache[key]

    def expand(self, text, asset_names, history=None) -> QueryExpansion:
        raw = ["expand", self.model, prompt_fingerprint(), text, asset_names]
        return QueryExpansion(
            **self._cached(raw, lambda: self.llm.expand(text, asset_names, history))
        )

    def select(self, text, input_type, candidates, history=None) -> LLMResult:
        raw = [
            "select",
            self.model,
            prompt_fingerprint(),
            text,
            input_type,
            [c.id for c in candidates],
        ]
        stored = self._cached(raw, lambda: self.llm.select(text, input_type, candidates, history))
        return LLMResult(
            selections=[Selection(**s) for s in stored["selections"]],
            summary=stored["summary"],
            model=stored["model"],
            language=stored.get("language"),
            tokens_in=stored["tokens_in"],
            tokens_out=stored["tokens_out"],
        )


SYSTEMS = (f"wyszukiwanie top-{FALLBACK_TOP}", "wyszukiwanie + LLM", "wzbogacenie + LLM")
COLUMNS = ["kandydaci", "precyzja", "pokrycie", "F1", "trafienie", "liczba"]


def main(
    eval_path: Path, limit: int | None, delay: float, auto: bool, details: bool = False
) -> None:
    settings = get_settings()
    services = build_services_from_settings(settings)
    analyze = services.analyze
    if analyze._llm is None:
        raise SystemExit("Brak RAG_GEMINI_API_KEY w rag/.env")
    llm = CachedLLM(analyze._llm, settings.data_dir / "llm_eval_cache.jsonl", delay)
    analyze._llm = llm  # find_candidates woła expand przez cache

    scenarios = [
        json.loads(line)
        for line in eval_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    scenarios = [s for s in scenarios if s["target"] == "technique"][:limit]

    rows: dict[tuple[str, str], list[dict[str, float]]] = {}
    errors = 0
    for number, scenario in enumerate(scenarios, start=1):
        relevant = set(scenario["relevant"])
        for lang in ("en", "pl"):
            text = scenario[lang]
            input_type = InputType.AUTO if auto else InputType(scenario["input_type"])
            for system in SYSTEMS:
                request = AnalyzeRequest(
                    text=text, input_type=input_type, expand=system == SYSTEMS[2]
                )
                try:
                    found, expansion = analyze.find_candidates(request)
                    ranked = [hit.id for hit in found.techniques]
                    if system == SYSTEMS[0]:
                        chosen = ranked[:FALLBACK_TOP]
                    else:
                        select_type = input_type.value
                        if expansion is not None and input_type == InputType.AUTO:
                            select_type = expansion.input_type
                        result = llm.select(
                            text, select_type, [analyze._candidate(h) for h in found.techniques]
                        )
                        chosen = list(analyze._validated(result.selections, set(ranked)))
                except LLMError as error:
                    errors += 1
                    print(f"  {scenario['id']} {lang} {system}: błąd LLM ({error}) - pomijam")
                    continue
                if details and system == SYSTEMS[2]:
                    missed = relevant - set(chosen)
                    print(
                        f"    {scenario['id']} {lang}: wybrane {chosen} | brakuje {sorted(missed)}"
                        f" (poza kandydatami: {sorted(missed - set(ranked))})"
                        f" | zbędne {sorted(set(chosen) - relevant)}"
                    )
                metrics = set_metrics(chosen, relevant)
                metrics["kandydaci"] = len(set(ranked) & relevant) / len(relevant)
                rows.setdefault((system, lang), []).append(metrics)
        print(f"  {number}/{len(scenarios)} {scenario['id']}", flush=True)

    print(f"\nModel: {llm.model}; zapytań do API: {llm.api_calls}; błędów: {errors}")
    print(f"Rodzaj opisu: {'auto (jak w czacie)' if auto else 'ze scenariusza'}")
    print(f"\n{'system':<22} {'język':<6} {'n':>3} " + " ".join(f"{c:>10}" for c in COLUMNS))
    for lang in ("en", "pl"):
        for system in SYSTEMS:
            values = rows.get((system, lang), [])
            if not values:
                continue
            means = [np.mean([v[c] for v in values]) for c in COLUMNS]
            print(
                f"{system:<22} {lang:<6} {len(values):>3} " + " ".join(f"{m:>10.3f}" for m in means)
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("eval_path", type=Path)
    parser.add_argument("--limit", type=int, default=None, help="tylko pierwsze N scenariuszy")
    parser.add_argument("--delay", type=float, default=4.0, help="pauza między zapytaniami [s]")
    parser.add_argument("--auto", action="store_true", help="rodzaj opisu auto, jak w czacie")
    parser.add_argument(
        "--details", action="store_true", help="dla każdego scenariusza: co wybrano, czego brakuje"
    )
    args = parser.parse_args()
    main(args.eval_path, args.limit, args.delay, args.auto, args.details)
