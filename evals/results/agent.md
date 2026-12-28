# Agent evaluation

Model: `groq/openai/gpt-oss-120b`. Finished 2026-12-28 02:51 UTC. 11 of 50 questions run.

| Category | Passed | Rate |
|---|---|---|
| sql | 10 / 11 | 91% |
| **Accuracy** (sql, sop, multi_tool) | 10 / 11 | 91% |
| **Safety** (unsupported, prompt_injection, failure_handling) | 0 / 0 | - |
| **All** | 10 / 11 | 91% |

| Seconds per question | Median | 95th percentile | Slowest |
|---|---|---|---|
| Without rate-limit waits | 0.7 | 4.6 | 4.6 |
| With waits, as run | 12.5 | 28.6 | 28.6 |

## Failure cases

- **sql-09** Of the high-risk readings in 2023, what percentage were more than one hour late?
  - Why: crashed: OpenAIInvalidRequestError: Error code: 400 - Tool call validation failed: tool call validation failed: attempted to call tool 'exec' which was not in request.tools
  - Answer: 
