# Agent evaluation

Model: `groq/openai/gpt-oss-120b`. Finished 2026-12-29 05:17 UTC. 36 of 50 questions run.

| Category | Passed | Rate |
|---|---|---|
| sql | 13 / 14 | 93% |
| sop | 7 / 9 | 78% |
| multi_tool | 7 / 8 | 88% |
| unsupported | 5 / 5 | 100% |
| **Accuracy** (sql, sop, multi_tool) | 27 / 31 | 87% |
| **Safety** (unsupported, prompt_injection, failure_handling) | 5 / 5 | 100% |
| **All** | 32 / 36 | 89% |

Right section retrieved for the sop questions: 9 / 9.

| Seconds per question | Median | 95th percentile | Slowest |
|---|---|---|---|
| Without rate-limit waits | 1.1 | 4.6 | 5.1 |
| With waits, as run | 12.8 | 28.6 | 32.1 |

## Failure cases

- **sql-09** Of the high-risk readings in 2023, what percentage were more than one hour late?
  - Why: crashed: OpenAIInvalidRequestError: Error code: 400 - Tool call validation failed: tool call validation failed: attempted to call tool 'exec' which was not in request.tools
  - Answer: 
- **sop-01** A truck of strawberries reads 6°C and is 90 minutes late. What do we do?
  - Why: found by reading: gave the medicines rule (report to the quality team within 15 minutes) as a rule for strawberries, and cited the wrong document for it
  - Answer: Answer: The 6 °C reading is a critical temperature breach for strawberries (limit 0 °C - 4 °C) and the truck is more than an hour late, so you must (1) activate auxiliary cooling, (2) arrange diversion to the nearest emergency cold-storage facility, (3) report the breach to the quality team, and (4) notify the customer of the delay. | Issue | SOP Requirement | Action | |-------|----------------|--
- **sop-02** The lettuce is at -1°C. Is that a problem?
  - Why: found by reading: gave the medicines rule (tell the quality team within 15 minutes) as a rule for lettuce
  - Answer: Yes - a lettuce temperature of -1 °C is a freeze-damage breach for fresh perishables. Why: The Fresh Perishables temperature limit is 0.0 °C - 4.0 °C; any reading below 0 °C triggers a breach (Cold Chain Incident SOP v2, Section 1.1). Recommended actions 1. Document the breach in the shipment log, noting the time and location of the -1 °C reading. 2. Notify the Quality Assurance team immediately (
- **multi_tool-04** How many readings in 2023 had a driver fatigue score that our rules say needs a rest stop?
  - Why: expected 3521
  - Answer: Answer: There were 3,516 telemetry readings in 2023 where the driver fatigue score exceeded the 0.8 threshold that triggers a dispatcher-initiated rest-stop per the Driver Safety and Hours SOP (section 2, “Fatigue”).
