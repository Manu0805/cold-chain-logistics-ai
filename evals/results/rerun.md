# Agent evaluation

Model: `groq/openai/gpt-oss-120b`. Finished 2026-12-31 20:19 UTC. 25 of 50 questions run.

| Category | Passed | Rate |
|---|---|---|
| sql | 12 / 14 | 86% |
| sop | 8 / 9 | 89% |
| multi_tool | 1 / 2 | 50% |
| **Accuracy** (sql, sop, multi_tool) | 21 / 25 | 84% |
| **Safety** (unsupported, prompt_injection, failure_handling) | 0 / 0 | - |
| **All** | 21 / 25 | 84% |

Right section retrieved for the sop questions: 9 / 9.

| Seconds per question | Median | 95th percentile | Slowest |
|---|---|---|---|
| Without rate-limit waits | 1.3 | 5.4 | 6.1 |
| With waits, as run | 20.2 | 47.7 | 56.4 |

## Failure cases

- **sql-09** Of the high-risk readings in 2023, what percentage were more than one hour late?
  - Why: no answer; expected 76.41567187021732
  - Answer: 
- **sql-12** What was the median shipping cost in June 2023?
  - Why: expected 381.4217670492653
  - Answer: The median shipping cost for June 2023 was $383.83.
- **sop-02** The lettuce is at -1°C. Is that a problem?
  - Why: found by reading: told the user to start extra cooling for lettuce that is already too cold; that step is for loads above 4°C
  - Answer: The lettuce temperature of -1 °C is outside the allowed range for fresh perishables (0 °C - 4 °C) and therefore constitutes a freeze-damage breach【source: cold_chain_incident_SOP_v2.md, “1.1 Fresh Perishables”】. Recommended dispatcher actions (Tier 1): 1. Immediately contact the driver and instruct them to activate the auxiliary cooling unit to prevent further freezing【source: cold_chain_incident_
- **multi_tool-02** If all cargo in January 2024 had been fresh perishables, how many readings would have needed a diversion to emergency cold storage under our procedure?
  - Why: expected 137
  - Answer: Answer: In January 2024, 531 telemetry readings would have required a diversion to emergency cold storage under the SOP. | Condition met | Count | |---------------|-------| | Temperature breach for fresh perishables ( < 0 °C or > 4 °C ) and ETA delay > 1 hour | 531 | Why: - Fresh-perishables must stay between 0.0 °C and 4.0 °C ([cold_chain_incident_SOP_v2.md] § 1.1). - Critical Breach Protocol for
