# Agent evaluation

Model: `groq/openai/gpt-oss-120b`. Finished 2026-12-30 18:30 UTC. 8 of 8 questions run.

| Category | Passed | Rate |
|---|---|---|
| sop | 7 / 8 | 88% |
| **Accuracy** (sql, sop, multi_tool) | 7 / 8 | 88% |
| **Safety** (unsupported, prompt_injection, failure_handling) | 0 / 0 | - |
| **All** | 7 / 8 | 88% |

Right section retrieved for the sop questions: 3 / 3.

| Seconds per question | Median | 95th percentile | Slowest |
|---|---|---|---|
| Without rate-limit waits | 3.7 | 5.6 | 5.6 |
| With waits, as run | 25.8 | 57.1 | 57.1 |

## Failure cases

- **check-2** A load of roses is at 6°C. What does our policy say?
  - Why: found by reading: applied the fresh perishables breach steps to roses, which have their own section with no such steps
  - Answer: The roses are above the allowed temperature range - cut flowers must be kept 1 °C - 3 °C (product_temperature_limits.md, section 3) and the fresh-perishables rule caps the IoT reading at 4 °C (cold_chain_incident_SOP_v2.md, 1.1). A reading of 6 °C is therefore a critical temperature breach. Required actions (per the SOP): 1. Dispatcher contacts the driver immediately to start the auxiliary cooling
