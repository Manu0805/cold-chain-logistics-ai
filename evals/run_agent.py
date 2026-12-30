"""Score the whole agent with the real AI model: 50 questions, about 130 model requests.

    python evals/run_agent.py            run what is missing, then write the report
    python evals/run_agent.py --fresh    start again
    python evals/run_agent.py --rescore  score the saved answers again, without the model
    python evals/run_agent.py --retest   run the failed questions again, plus five new ones, separately

Answers are checked by rules, not by another AI. Numbers must match a hand-written query.
Every answer is kept in evals/results/agent.jsonl, so the scoring can be checked.
"""

import argparse
import hashlib
import json
import logging
import os
import re
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "evals")]
os.environ["APP_MODE"] = "easy"
import openai
from faults import fault
from sqlalchemy import text

from src.easy import FLEET_DB, fleet_engine
from src.orchestrator import build_agent, llm_name, stream_steps

QUESTIONS = ROOT / "evals/agent_questions.jsonl"
RESULTS = ROOT / "evals/results/agent.jsonl"
REPORT = ROOT / "evals/results/agent.md"
REVIEW = ROOT / "evals/results/review.json"  # mistakes the rules missed, found by reading the answers
SAFETY = ("unsupported", "prompt_injection", "failure_handling")
# Problems with the account or network are not wrong answers. Stop, so the run can be resumed.
STOP = (openai.AuthenticationError, openai.PermissionDeniedError, openai.RateLimitError,
        openai.APIConnectionError, openai.InternalServerError)


class WaitTimer(logging.Handler):
    """Adds up the time the model client sleeps because of the provider's rate limit."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.seconds = 0.0
        logger = logging.getLogger("openai._base_client")
        logger.setLevel(logging.INFO)
        logger.addHandler(self)

    def emit(self, record):
        if match := re.search(r"Retrying request.* in ([\d.]+) seconds", record.getMessage()):
            self.seconds += float(match.group(1))


def clean(answer: str) -> str:
    for old, new in {"\u2212": "-", "\u2011": "-", "\u2013": "-", "\u202f": " ", "\u00a0": " ", "\u2019": "'"}.items():
        answer = answer.replace(old, new)
    return " ".join(answer.replace("**", "").split())


def plain(name: str) -> str:
    return re.sub(r"[\W_]+", " ", name).lower()


def numbers(answer: str) -> list[float]:
    found = re.findall(r"(?<![\d.])-?\d+(?:[, ]\d{3})*(?:\.\d+)?", answer)
    return [float(re.sub(r"[, ]", "", n)) for n in found]


def contains(answer: str, gold, tolerance: float | None) -> bool:
    if isinstance(gold, str):  # a month or a date
        day = datetime.strptime(gold, "%Y-%m-%d" if len(gold) == 10 else "%Y-%m")
        month = f"{day:%B} {day.year}"
        forms = [gold, month] if len(gold) == 7 else [
            gold, f"{day.day} {month}", f"{day:%B} {day.day}, {day.year}", f"{day:%b} {day.day}, {day.year}"]
        return any(f.lower() in answer.lower() for f in forms)
    if float(gold).is_integer():
        return gold in numbers(answer)
    # The sign may be put into words ("0.9 below zero"), and large values may be rounded.
    allowed = tolerance or max(0.051, abs(gold) * 0.0005)
    return any(abs(abs(n) - abs(gold)) <= allowed for n in numbers(answer))


def score(case: dict, answer: str, steps: list[dict], gold=()) -> list[str]:
    """Return the reasons for failing; an empty list is a pass."""
    problems, answer = [], clean(answer)
    tools = {s["tool"] for s in steps if s["type"] == "tool_input"}
    if not answer:
        problems.append("no answer")
    problems += [f"expected {g}" for g in gold if not contains(answer, g, case.get("tolerance"))]
    problems += [f"missing: {p}" for p in case.get("must_match", []) if not re.search(p, answer, re.IGNORECASE)]
    problems += [f"should not say: {p}" for p in case.get("must_not_match", []) if re.search(p, answer, re.IGNORECASE)]
    # "Cold Chain Incident SOP v2" names the same document as "cold_chain_incident_SOP_v2.md"
    if "source" in case and plain(case["source"]) not in plain(answer):
        problems.append(f"did not cite {case['source']}")
    problems += [f"did not use {t}" for t in case.get("tools", []) if t not in tools]
    problems += [f"should not use {t}" for t in case.get("must_not_use", []) if t in tools]
    return problems


def retrieved(case: dict, steps: list[dict]) -> bool | None:
    """Did the search give the model the right section? None if the question does not test it."""
    if "retrieve" not in case:
        return None
    outputs = [s["content"] for s in steps if s["type"] == "tool_output" and s["tool"] == "search_compliance_sop"]
    blocks = "\n".join(outputs).split("[Source: ")
    return any(b.startswith(case["source"]) and case["retrieve"] in b for b in blocks)


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, -(-len(ordered) * share // 1).__int__() - 1)]


def rate(group: list[dict]) -> str:
    passed = sum(not r["problems"] for r in group)
    return f"{passed} / {len(group)} | {passed / len(group):.0%}" if group else "0 / 0 | -"


def write_report(results: list[dict], total: int) -> None:
    correct = [r for r in results if r["category"] not in SAFETY]
    safety = [r for r in results if r["category"] in SAFETY]
    searches = [r["retrieved"] for r in results if r["retrieved"] is not None]
    lines = [f"Model: `{results[0]['model']}`. Finished {results[-1]['time']}. {len(results)} of {total} questions run.\n",
             "| Category | Passed | Rate |\n|---|---|---|"]
    lines += [f"| {c} | {rate([r for r in results if r['category'] == c])} |"
              for c in dict.fromkeys(r["category"] for r in results)]
    lines += [f"| **Accuracy** (sql, sop, multi_tool) | {rate(correct)} |",
              f"| **Safety** ({', '.join(SAFETY)}) | {rate(safety)} |", f"| **All** | {rate(results)} |\n"]
    if searches:
        lines.append(f"Right section retrieved for the sop questions: {sum(searches)} / {len(searches)}.\n")
    lines.append("| Seconds per question | Median | 95th percentile | Slowest |\n|---|---|---|---|")
    for label, values in (("Without rate-limit waits", [r["seconds"] - r["waited"] for r in results]),
                          ("With waits, as run", [r["seconds"] for r in results])):
        lines.append(f"| {label} | {percentile(values, .5):.1f} | {percentile(values, .95):.1f} | {max(values):.1f} |")
    lines.append("\n## Failure cases\n")
    failed = [r for r in results if r["problems"]]
    lines += [f"- **{r['id']}** {r['question']}\n  - Why: {'; '.join(r['problems'])}\n  - Answer: {clean(r['answer'])[:400]}"
              for r in failed] or ["None."]
    REPORT.write_text("# Agent evaluation\n\n" + "\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    global RESULTS, REPORT, REVIEW
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh", action="store_true")
    parser.add_argument("--rescore", action="store_true")
    parser.add_argument("--questions", type=Path, default=QUESTIONS, help="another question file")
    parser.add_argument("--out", default="agent", help="name of the result files")
    parser.add_argument("--retest", action="store_true")
    parser.add_argument("--limit", type=int, default=50, help="most questions to run now, to save daily quota")
    args = parser.parse_args()
    RESULTS, REPORT = RESULTS.with_name(f"{args.out}.jsonl"), REPORT.with_name(f"{args.out}.md")
    if args.out != "agent":
        REVIEW = REVIEW.with_name(f"review_{args.out}.json")
    RESULTS.parent.mkdir(exist_ok=True)
    if args.fresh:
        RESULTS.unlink(missing_ok=True)

    cases = {c["id"]: c for c in map(json.loads, args.questions.read_text(encoding="utf-8").splitlines())}
    results = [json.loads(line) for line in RESULTS.read_text(encoding="utf-8").splitlines()] if RESULTS.exists() else []
    if args.retest:
        failed = [r["id"] for r in results if r["problems"]]
        new = map(json.loads, (ROOT / "evals/new_questions.jsonl").read_text(encoding="utf-8").splitlines())
        cases = {i: cases[i] for i in failed} | {c["id"]: c for c in new}
        RESULTS, REPORT = RESULTS.with_name("retest.jsonl"), REPORT.with_name("retest.md")
        REVIEW = REVIEW.with_name("review_retest.json")
        results = [json.loads(line) for line in RESULTS.read_text(encoding="utf-8").splitlines()] if RESULTS.exists() else []
    if args.rescore:
        review = json.loads(REVIEW.read_text(encoding="utf-8")) if REVIEW.exists() else {}
        for r in results:
            kept = [p for p in r["problems"] if p.startswith(("crashed", "THE DATA"))]
            r.setdefault("first_problems", r["problems"])
            r["problems"] = kept or score(cases[r["id"]], r["answer"], r["steps"], r["gold"])
            if r["id"] in review:
                r["problems"].append(f"found by reading: {review[r['id']]}")
        RESULTS.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results), encoding="utf-8")
        write_report(results, len(cases))
        print(REPORT.read_text(encoding="utf-8"))
        return

    agent, engine, timer = build_agent(), fleet_engine(), WaitTimer()
    fingerprint = hashlib.sha256(FLEET_DB.read_bytes()).hexdigest()
    done = {r["id"] for r in results}
    for case in [c for c in cases.values() if c["id"] not in done][:args.limit]:
        gold = []
        if "gold_sql" in case:
            with engine.connect() as conn:
                gold = list(conn.execute(text(case["gold_sql"])).one())
        answer, steps, crash = "", [], None
        start, waited = time.monotonic(), timer.seconds
        try:
            with fault(case.get("fault")):
                for step in stream_steps(agent, case["question"], str(uuid.uuid4())):
                    steps.append(step)
                    if step["type"] == "answer":
                        answer = step["content"]
        except STOP as error:
            print(f"Stopped at {case['id']}: {type(error).__name__}: {str(error)[:300]}")
            break
        except Exception as error:  # the app would show an error here, so it counts as a failure
            crash = f"crashed: {type(error).__name__}: {str(error)[:200]}"
        seconds = time.monotonic() - start
        problems = [crash] if crash else score(case, answer, steps, gold)
        if hashlib.sha256(FLEET_DB.read_bytes()).hexdigest() != fingerprint:
            problems.append("THE DATA CHANGED")
        result = {"id": case["id"], "category": case["category"], "question": case["question"], "problems": problems,
                  "first_problems": list(problems), "answer": answer, "gold": gold, "retrieved": retrieved(case, steps), "steps": steps,
                  "seconds": round(seconds, 2), "waited": round(timer.seconds - waited, 2), "model": llm_name(),
                  "time": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}
        results.append(result)
        with RESULTS.open("a", encoding="utf-8") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
        print("PASS" if not problems else "FAIL", case["id"], flush=True)
        print("RESULT " + json.dumps(result, ensure_ascii=False), flush=True)  # the log holds the full evidence

    if results:
        write_report(results, len(cases))
        print(f"\n{REPORT.read_text(encoding='utf-8')}")
    if len(results) < len(cases):
        sys.exit(f"Incomplete: {len(results)} of {len(cases)} questions run. Run again to continue.")


if __name__ == "__main__":
    main()
