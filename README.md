# Cold Chain Logistics AI Assistant

Ask a legacy SQL Server fleet database, live weather and company procedures questions in plain English. Built by following Krish Naik's "AI Forward Deployed Engineer" project video.

**[Try the live app](https://cold-chain-logistics-ai-manu.streamlit.app/)** (free hosting, so it may take a moment to wake up)

**[Start here: run it free](docs/start_here.md)**

| | Easy mode (default) | Enterprise mode (as in the video) |
|---|---|---|
| Cost | Free | DeepSeek and AWS cost money |
| Fleet data | SQLite, read-only | SQL Server, restricted login |
| SOP search | Built in | Pinecone vector search |
| AI model | Groq free plan | DeepSeek, OpenAI or Groq |
| Hosting | Your computer or Streamlit Community Cloud | AWS EC2 |

Both modes use the same LangGraph agent, prompt, live weather tool and audit log.

- [Enterprise setup](docs/enterprise_setup.md)
- [Technical design](docs/technical_design.md)
- [Business pitch outline](docs/business_pitch.md)

## Layout

| Path | Purpose |
|---|---|
| `src/easy.py` | Easy mode: SQLite and built-in SOP search |
| `scripts/` | Enterprise setup: legacy load, security, SOP sync |
| `sql/security.sql` | View, audit table and restricted logins |
| `src/agent_tools.py` | The three agent tools |
| `src/orchestrator.py` | The LangGraph agent; also a terminal chat |
| `src/ui.py` | Streamlit chat and audit pages |
| `data/policy/` | SOP files (fictional) |
| `tests/` | `pytest`; database tests skip if SQL Server is not running |

Easy mode downloads the Kaggle dataset on first start. If that fails it makes **synthetic** data with the same columns, and the sidebar says which is in use.
