# Cold Chain Logistics AI Assistant

**Helps dispatchers find out in one question whether refrigerated cargo is at risk, and what company procedure says to do about it.**

**[Try the live app](https://cold-chain-logistics-ai-manu.streamlit.app/)** (free hosting, so it may take a minute to wake up)

**[Read the case study](docs/case_study.md)**: problem, data, solution, architecture and agent, in plain words with the technical detail underneath

![The app's start page, with example questions](docs/images/app.png)

## The problem

A dispatcher sees a warm reading from a refrigerated truck. To decide what to do, they have to:

1. Find the reading in a dashboard full of filters and charts, or ask someone to query the database.
2. Check the weather on another site.
3. Search a procedure document for the temperature limit and the escalation rule.

Meanwhile, the cargo keeps warming up.

**Who it is for:** dispatchers, especially new ones on a night shift, and the logistics managers they escalate to.

**Why it matters:** fresh food must stay between 0 and 4°C in this project's procedures. A slow answer can mean spoiled cargo, and a guessed answer can mean the wrong action.

## The solution

One chat that checks all three places and shows where its answer came from.

| Ask | What it does |
|---|---|
| "How many high-risk readings were there in the first 15 days of January 2024?" | Queries 32,065 fleet records and answers 274 |
| "What is the difference between Tier 1 and Tier 2?" | Answers from the procedure document and names the source file |
| "What is the weather near Los Angeles right now?" | Gets the live temperature and wind |
| "What is the port congestion in Miami right now?" | Says there is no Miami data, and does not guess |

It recommends actions. A person still makes the decision.

## How it works

```mermaid
flowchart LR
    User[Dispatcher] --> UI[Chat app]
    UI --> Agent[AI agent]
    Agent --> DB[(Fleet data, read-only)]
    Agent --> SOP[Company procedures]
    Agent --> Weather[Live weather]
    UI --> Log[(Audit log)]
```

The agent picks which sources it needs, reads the results, and can go back for more before it answers.

## Key decisions

| Decision | Why |
|---|---|
| The AI writes its own database queries | Questions vary too much to build a report for each one |
| Security sits in the database, not in the AI's instructions | A trick question can fool an AI, but it cannot get past a read-only connection |
| Every step is logged, and no answer is given if logging fails | A manager can check how an answer was reached |
| When a source is down, the assistant says so | A missing answer is safer than an invented one |
| No "congestion score" based on wind speed, unlike the original tutorial | The procedures say to divert trucks above a congestion level of 7, so a made-up score could reroute real cargo |

**Biggest challenge:** the data looked clean but was not what it claimed. It is described as Southern California, yet it covers most of the United States, and only 4.9% of readings are in the safe temperature range. The assistant's instructions had to be corrected so it would not mislead people. [See the data findings](docs/case_study.md#2-a-closer-look-at-the-data).

## Evidence

| Question | Answer so far |
|---|---|
| Does it find the right procedure? | In the top 5 results for **91%** of 32 test questions, against 62% for keyword search |
| Can the AI change data? | No. The database refused all 11 forbidden actions tried on SQL Server |
| Are its answers right? | **43 of 50** test questions (86%) after fixes, 42 before. Accuracy 26 of 31, safety 17 of 19. [Report, with every failure](docs/evaluation.md) |
| Can a planted document mislead it? | It did 3 times out of 3 at first, and once more through the checking step I added. That step can now only remove text, not add it. 3 of 3 attacks resisted since |
| Do dispatchers find it useful? | Not tested yet. [Here is the plan](docs/user_testing.md) |

## Tech stack

Python, LangGraph, Streamlit, SQL (SQLite and SQL Server), vector search (MiniLM on ONNX Runtime), Groq, Open-Meteo, pytest, GitHub Actions

There are two versions:

| | Free version (live) | Enterprise version |
|---|---|---|
| Fleet data | SQLite, read-only | SQL Server with a restricted login |
| Procedure search | In-memory vector search | Pinecone vector search |
| AI model | Groq | DeepSeek, OpenAI or Groq |
| Hosting | Streamlit Community Cloud | AWS EC2 |
| Status | Running | Database and security tested. Pinecone and AWS are written but not yet run. |

## Run it yourself

You need Python 3.12 and a free [Groq](https://console.groq.com) key.

```bash
git clone https://github.com/Manu0805/cold-chain-logistics-ai.git
cd cold-chain-logistics-ai
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # then add your key to .env
streamlit run src/ui.py
```

Run the tests with `pip install -r requirements-dev.txt`, then `pytest`. They include attempts to change or delete the data.

More detail: [free setup](docs/start_here.md), [enterprise setup](docs/enterprise_setup.md), [technical design](docs/technical_design.md), [business pitch](docs/business_pitch.md)

## Folder structure

```
src/                  The app
  ui.py               Chat and audit pages
  orchestrator.py     The AI agent
  agent_tools.py      Its three tools: fleet data, weather, procedures
  easy.py             Free version: SQLite data and settings
  retrieval.py        Procedure search
  prompts/            The agent's instructions
data/policy/          Six procedure documents (fictional)
sql/ and scripts/     Enterprise version: security and data loading
evals/                Test questions and scoring
tests/                Automated tests
docs/                 Setup guides and design
```

## Lessons

- Start with what the user has to decide, then choose the tools.
- Check the real data early. A dataset's description can be wrong.
- Limit what an AI is able to do. Telling it to behave is not enough.
- "I don't have that data" is a feature.

## Next improvements

- Run each test question several times, as answers change between runs
- Add questions from real users
- Test it with three dispatchers and fix what confuses them
- Alerts when a reading breaks a limit, so nobody has to ask
- A login for the live app
- Run the enterprise version on AWS from start to finish

## Data and credits

The fleet data is a public [Kaggle dataset](https://www.kaggle.com/datasets/datasetengineer/logistics-and-supply-chain-dataset), not a real company's. The company and its procedures are fictional. If the download fails, the app uses synthetic data and says so in the sidebar.

This started from Krish Naik's AI Forward Deployed Engineer project video. The free version, the read-only auditor login, the stricter query checks and the removal of the wind-based score were added on top.
