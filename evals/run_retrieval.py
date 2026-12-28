"""Score procedure search. No API key needed. Run: python evals/run_retrieval.py

Hit@k: how often a correct section is in the top k. MRR: 1 if it is first, 1/2 if second, and so on.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.config import POLICY_DIR
from src.retrieval import Embedder, SopSearch
from src.sop_parser import SUPPORTED, parse_and_chunk


def first_correct(results, case) -> int | None:
    for position, chunk in enumerate(results, start=1):
        if chunk.metadata["source_file"].startswith(case["file"]) and re.search(case["section"], chunk.page_content):
            return position
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--min-hit5", type=float, default=0, help="fail if vector Hit@5 is lower")
    args = parser.parse_args()

    cases = [json.loads(line) for line in (ROOT / "evals/retrieval_questions.jsonl").read_text().splitlines()]
    chunks = [c for p in sorted(POLICY_DIR.iterdir()) if p.suffix.lower() in SUPPORTED for c in parse_and_chunk(p)]
    search = SopSearch(chunks, Embedder())
    print(f"{len(cases)} questions, {len(chunks)} chunks from {len({c.metadata['source_file'] for c in chunks})} documents\n")
    print("| Method | Hit@1 | Hit@3 | Hit@5 | MRR |\n|---|---|---|---|---|")
    for method in ("keyword", "hybrid", "vector"):
        ranks = [first_correct(search.search(c["question"], k=5, method=method), c) for c in cases]
        hit = lambda k: sum(r is not None and r <= k for r in ranks) / len(cases)
        mrr = sum(1 / r for r in ranks if r) / len(cases)
        print(f"| {method} | {hit(1):.0%} | {hit(3):.0%} | {hit(5):.0%} | {mrr:.2f} |")
        misses = [c["question"] for c, r in zip(cases, ranks) if r is None]
        if misses:
            print(f"<!-- {method} missed: {misses} -->")
    if hit(5) < args.min_hit5:
        sys.exit(f"Vector Hit@5 is {hit(5):.0%}, below the required {args.min_hit5:.0%}")


if __name__ == "__main__":
    main()
