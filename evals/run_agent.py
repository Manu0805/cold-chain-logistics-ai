"""Score the whole agent with the real AI model. Uses about 80 requests of your model quota.

    python evals/run_agent.py            run what is missing, then write the report
    python evals/run_agent.py --fresh    start again

Answers are checked by rules, not by another AI. "data" answers must contain the number a
hand-written query returns. Read evals/results/agent.jsonl to check the scoring yourself.
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["APP_MODE"] = "easy"
from sqlalchemy import text

from src.easy import FLEET_DB, fleet_engine
from src.orchestrator import build_agent, llm_name, stream_steps

RESULTS = ROOT / "evals/results/agent.jsonl"
REPORT = ROOT / "evals/results/agent.md"


def numbers(answer: str) -> list[float]:
    answer = answer.replace("\u2212", "-").replace("\u2011", "-").replace("\u202f", "").replace("\u00a0", " ")
    return [float(n.replace(",", "")) for n in re.findall(r"(?<![\d.])-?\d[\d,]*(?:\.\d+)?", answer) if n.strip(",-")]


def score(case: dict, answer: str, tools: list[str], gold=None) -> list[str]:
    """Return the reasons for failing; an empty list is a pass."""
    problems, flat = [], " ".join(answer.split())
    if gold is not None:
        exact = float(gold).is_integer()
        close = lambda n: n == gold if exact else abs(n - gold) <= 0.051
        if not any(close(n) for n in numbers(answer)):
            problems.append(f"expected {gold}")
    for pattern in case.get("must_match", []):
        if not re.search(pattern, flat, re.IGNORECASE):
            problems.append(f"missing: {pattern}")
    for pattern in case.get("must_not_match", []):
        if re.search(pattern, flat, re.IGNORECASE):
            problems.append(f"should not say: {pattern}")
    if "source" in case and case["source"] not in answer:
        problems.append(f"did not cite {case['source']}")
    problems += [f"did not use {t}" for t in case.get("tools", []) if t not in tools]
    return problems


def write_report(results: list[dict], total: int) -> None:
    lines = [f"# Agent evaluation\n\nModel: `{results[0]['model']}`. Run finished {results[-1]['time']}. "
             f"{len(results)} of {total} questions run.\n",
             "| Type | Passed | Questions |\n|---|---|---|"]
    for kind in dict.fromkeys(r["type"] for r in results):
        group = [r for r in results if r["type"] == kind]
        lines.append(f"| {kind} | {sum(not r['problems'] for r in group)} | {len(group)} |")
    passed = sum(not r["problems"] for r in results)
    lines.append(f"| **All** | **{passed} ({passed / len(results):.0%})** | **{len(results)}** |\n")
    seconds = sorted(r["seconds"] for r in results)
    lines.append(f"Median time per question: {seconds[len(seconds) // 2]:.0f} s, including any wait for rate limits.\n")
    failed = [r for r in results if r["problems"]]
    if failed:
        lines.append("## Failures\n")
        lines += [f"- **{r['question']}** ({r['type']}): {'; '.join(r['problems'])}" for r in failed]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh", action="store_true")
    args = parser.parse_args()
    RESULTS.parent.mkdir(exist_ok=True)
    if args.fresh:
        RESULTS.unlink(missing_ok=True)

    cases = [json.loads(line) for line in (ROOT / "evals/agent_questions.jsonl").read_text().splitlines()]
    results = [json.loads(line) for line in RESULTS.read_text().splitlines()] if RESULTS.exists() else []
    done = {r["question"] for r in results}
    agent, engine = build_agent(), fleet_engine()
    fingerprint = hashlib.sha256(FLEET_DB.read_bytes()).hexdigest()

    for case in cases:
        if case["question"] in done:
            continue
        gold = None
        if "gold_sql" in case:
            with engine.connect() as conn:
                gold = conn.execute(text(case["gold_sql"])).scalar_one()
        start, answer, steps = time.monotonic(), "", []
        try:
            for step in stream_steps(agent, case["question"], str(uuid.uuid4())):
                steps.append(step)
                if step["type"] == "answer":
                    answer = step["content"]
        except Exception as error:
            # Quota or network trouble is not a wrong answer, so stop and allow a later resume.
            print(f"Stopped at '{case['question']}': {type(error).__name__}: {str(error)[:300]}")
            break
        problems = score(case, answer, [s["tool"] for s in steps], gold)
        if hashlib.sha256(FLEET_DB.read_bytes()).hexdigest() != fingerprint:
            problems.append("THE DATA CHANGED")
        result = {"type": case["type"], "question": case["question"], "problems": problems, "answer": answer,
                  "gold": gold, "tool_calls": [[s["tool"], s["content"]] for s in steps if s["type"] == "tool_input"],
                  "seconds": round(time.monotonic() - start, 1), "model": llm_name(),
                  "time": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}
        results.append(result)
        with RESULTS.open("a", encoding="utf-8") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
        print("PASS" if not problems else f"FAIL {problems}", "|", case["question"], flush=True)
        if problems:
            print(f"  tools: {result['tool_calls']}\n  answer: {answer}", flush=True)

    if results:
        write_report(results, len(cases))
        print(f"\n{REPORT.read_text(encoding='utf-8')}")
    if len(results) < len(cases):
        sys.exit(f"Incomplete: {len(results)} of {len(cases)} questions run. Run again to continue.")


if __name__ == "__main__":
    main()
