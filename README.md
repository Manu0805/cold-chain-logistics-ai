# Cold Chain Logistics AI Assistant

Ask a legacy SQL Server fleet database, live weather and company procedures questions in plain English. Built by following Krish Naik's "AI Forward Deployed Engineer" project video.

```
Streamlit UI -> LangGraph agent -> SQL Server view (read-only login)
                                -> Open-Meteo live weather
                                -> Pinecone SOP search
             -> audit log in SQL Server
```

- [Setup and deployment, step by step](docs/instructions.md)
- [Technical design](docs/technical_design.md)
- [Business pitch outline](docs/business_pitch.md)

## Layout

| Path | Purpose |
|---|---|
| `scripts/` | One-off jobs: sample data, legacy load, security setup, SOP sync |
| `sql/security.sql` | View, audit table and restricted logins |
| `src/agent_tools.py` | The three agent tools |
| `src/orchestrator.py` | The LangGraph agent; also a terminal chat |
| `src/ui.py` | Streamlit chat and audit pages |
| `data/policy/` | SOP files (fictional) |
| `tests/` | `pytest`; database tests skip if SQL Server is not running |

The Kaggle CSV is not included. `scripts/generate_sample_data.py` makes **synthetic** data with the same columns.
