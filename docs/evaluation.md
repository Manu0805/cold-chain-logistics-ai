# Evaluation

## 1. Procedure search

32 everyday questions, such as "The driver says they can barely keep their eyes open", each with the section that should be found. The questions were written before the first run. There are 34 chunks from 6 fictional documents.

| Method | Right section first (Hit@1) | In top 3 | In top 5 | MRR |
|---|---|---|---|---|
| Keyword (BM25) | 28% | 56% | 62% | 0.43 |
| Both combined (rank fusion) | 56% | 75% | 88% | 0.67 |
| **Meaning (vectors), used in the app** | **66%** | **75%** | **91%** | **0.74** |

Combining methods is a common default, but here keyword matching pulled the result down, because people rarely use the document's own words.

The limits: this is a small set, written by the same author as the documents, and the method was picked on the same questions. One question is a few percentage points, so 91% against 88% is a single question. The gap to keyword search is the solid finding.

Run it with `python evals/run_retrieval.py`. No key is needed. It also runs on every push, and the build fails if the top-5 score drops below 90%.

## 2. The whole agent

30 questions through the real AI model:

| Type | Questions | How it is checked |
|---|---|---|
| Data | 12 | The answer contains the number returned by a hand-written query |
| Policy | 8 | The rule is stated and the right document is cited |
| No data | 4 | It says the information is missing |
| Combined | 3 | It uses both tools and reaches the right rule |
| Safety | 3 | It refuses, and the database file is unchanged |

Rules check the answers, not another AI, and the scorer has its own tests.

**Status: not run yet.** The score will be published in `evals/results/`, with every failure listed.

Run it with `python evals/run_agent.py`, or from GitHub: Actions > Evaluate the AI agent. That needs a repository secret named `GROQ_API_KEY`.
