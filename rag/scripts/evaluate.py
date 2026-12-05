"""Ocena jakości wyszukiwania na zbiorze scenariuszy z poprawnymi odpowiedziami.

Uruchomienie (z katalogu rag/):
    uv run python -m scripts.evaluate ŚCIEŻKA/eval_queries.jsonl

Każda linia pliku to scenariusz w JSON:
    {"id": "T01", "input_type": "threat", "target": "technique",
     "en": "...", "pl": "...", "relevant": ["T0843"]}
target = "technique": oceniamy listę technik; target = "asset": listę assetów (dla komponentów).

Miary (im bliżej 1, tym lepiej):
- recall@k - jaka część poprawnych odpowiedzi jest w pierwszych k wynikach,
- MRR - 1 / pozycja pierwszej poprawnej odpowiedzi (1 = pierwsza, 0.5 = druga...),
- nDCG@10 - jak wysoko na liście top-10 stoją poprawne odpowiedzi (kara za niskie pozycje).

Liczby z małego, niezweryfikowanego zbioru służą do porównywania wariantów i wyłapania
regresji, nie do twierdzeń w stylu „system ma 80% trafności”.
"""

import json
import math
import sys
import time
from pathlib import Path

import numpy as np

from app.core.config import get_settings
from app.search.schemas import InputType, SearchRequest
from app.services import build_services_from_settings


def metrics(ranked: list[str], relevant: set[str]) -> dict[str, float]:
    first_hit = next((i for i, doc_id in enumerate(ranked) if doc_id in relevant), None)
    dcg = sum(1 / math.log2(i + 2) for i, doc_id in enumerate(ranked[:10]) if doc_id in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(len(relevant), 10)))
    return {
        "recall@1": len(set(ranked[:1]) & relevant) / len(relevant),
        "recall@5": len(set(ranked[:5]) & relevant) / len(relevant),
        "recall@10": len(set(ranked[:10]) & relevant) / len(relevant),
        "mrr": 0.0 if first_hit is None else 1 / (first_hit + 1),
        "ndcg@10": dcg / ideal,
    }


def main(eval_path: Path) -> None:
    scenarios = [
        json.loads(line) for line in eval_path.read_text(encoding="utf-8").splitlines() if line
    ]
    services = build_services_from_settings(get_settings())
    search = services.search

    rows: dict[tuple[str, str], list[dict[str, float]]] = {}
    started = time.perf_counter()
    for scenario in scenarios:
        relevant = set(scenario["relevant"])
        for lang in ("en", "pl"):
            if scenario["target"] == "asset":
                request = SearchRequest(
                    text=scenario[lang], input_type=InputType.COMPONENT, top_k=10
                )
                # Ocena rankingu wszystkich assetów, jak w badaniach.
                query = search._embedder.encode_query(request.text)
                ranked = [asset_id for asset_id, _ in search._assets.search(query, top_k=18)]
            else:
                request = SearchRequest(
                    text=scenario[lang], input_type=InputType(scenario["input_type"]), top_k=10
                )
                ranked = [hit.id for hit in search.search(request).techniques]
            rows.setdefault((scenario["target"], lang), []).append(metrics(ranked, relevant))
    elapsed = time.perf_counter() - started
    queries = sum(len(r) for r in rows.values())

    print(f"\n{queries} zapytań, średnio {1000 * elapsed / queries:.0f} ms na zapytanie\n")
    columns = ["recall@1", "recall@5", "recall@10", "mrr", "ndcg@10"]
    print(f"{'cel':<10} {'język':<6} {'n':>3} " + " ".join(f"{c:>9}" for c in columns))
    for (target, lang), values in sorted(rows.items()):
        means = [np.mean([v[c] for v in values]) for c in columns]
        print(f"{target:<10} {lang:<6} {len(values):>3} " + " ".join(f"{m:>9.3f}" for m in means))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Użycie: uv run python -m scripts.evaluate ŚCIEŻKA/eval_queries.jsonl")
    main(Path(sys.argv[1]))
