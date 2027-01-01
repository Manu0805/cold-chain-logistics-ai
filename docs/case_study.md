# Case study: from "we want to talk to our data" to a working AI agent

**How to read this.** Each step starts with **In plain words**, which needs no technical background. **Under the hood** has the engineering detail; click to open it.

**The short version:** a logistics company's answers are split between a database, a weather site and a rulebook. This assistant checks all three, shows its source, and cannot change any data. [Try it live](https://cold-chain-logistics-ai-manu.streamlit.app/).

1. [The problem](#1-the-problem)
2. [The data](#2-a-closer-look-at-the-data)
3. [The solution](#3-designing-the-solution)
4. [The architecture](#4-the-architecture)
5. [The agent](#5-how-the-agent-thinks)
6. [Results and limits](#6-results-and-limits)

---

## 1. The problem

### In plain words

It's 2 a.m. A refrigerated truck reports a warm reading. A new dispatcher has to answer two questions: *is the cargo at risk, and what do I do?*

Today that takes three stops:

```mermaid
flowchart LR
    A[Warm reading] --> B[Dig through a dashboard]
    B --> C[Check a weather site]
    C --> D[Search the rulebook]
    D --> E[Decide what to do]
```

The client's request was one sentence: "We want to talk to our data." The real need was behind it: **make the right decision quickly, and be able to show why.**

<details>
<summary><b>Under the hood: turning a vague request into requirements</b></summary>

| What the client said | What it means for the build |
|---|---|
| "Talk to our data" | Plain-English questions in, checked answers out |
| "It's in our old system" | SQL Server 2022, cryptic column names, no API |
| "You'll get a login" | Access must be limited to exactly what is needed |
| "We have procedures" | Rules live in documents and change over time |
| "It must be safe" | No changes to data, and a record of every step |

The client and the scenario are fictional and come from a project video. No real dispatchers were interviewed.

</details>

---

## 2. A closer look at the data

### In plain words

The data looked perfect: 32,065 hourly records, nothing missing. Then the real file was loaded and checked against its description, and the picture changed.

| What I found | Why it matters |
|---|---|
| Described as Southern California, but the locations cover most of the US | The assistant would have given confident answers about the wrong places |
| One record to the next is typically **1,973 km** apart, one hour later | These cannot be one truck's journey, so "where is my truck heading?" cannot be answered |
| Only **4.9%** of readings are in the safe 0 to 4°C range | Real refrigerated fleets should not look like this |
| The "divert from the port" rule would fire on **61%** of records | An alarm that is nearly always on gets ignored |

**The lesson:** clean data is not the same as trustworthy data. With a real client, I would run this check first and raise these points before building.

<details>
<summary><b>Under the hood: the profile, and what it ruled out</b></summary>

| Check | Result |
|---|---|
| Missing values, repeated hours, gaps | 0, 0, 0 |
| Latitude and longitude | 30 to 50, -120 to -70 |
| Below 0°C / 0 to 4°C / above 4°C | 68.0% / 4.9% / 27.1% |
| Port congestion above 7 | 61.0% |
| High Risk and delay probability above 0.75 (Tier 2 rule) | 43.1% |
| Strongest correlation between any two measurements | 0.012 |

- **Risk class is not independent information.** It is the disruption score cut at 0.3 and 0.7.
- **No prediction model was built.** With no correlation above 0.012, the measurements show no linear relationship to learn from. That pattern suggests generated data.
- **No vehicle or shipment ID exists.** The agent is told this, so it says so when asked about "shipment A42".

Reproduce it with `python scripts/profile_data.py`.

</details>

---

## 3. Designing the solution

### In plain words

There are two kinds of information, and each needs its own approach:

- **Numbers in tables**, like temperatures. Here the AI works like an analyst: it writes a precise question for the database.
- **Rules in documents**, like "above 4°C, call the driver". Here it works like a librarian: it finds the right paragraph and names the source.

The biggest worry was safety: what if someone tricks the AI into deleting data? I did not rely on asking it to behave. **It is given a key that only opens the reading room.** Even if it is fooled, there is nothing it can break.

<details>
<summary><b>Under the hood: options and trade-offs</b></summary>

**Structured data: fixed tools or text-to-SQL?**

| | One tool per report | Text-to-SQL (chosen) |
|---|---|---|
| Handles unexpected questions | No | Yes |
| Predictable | Yes | Less: a query can run and still be wrong |
| Cost of a new question type | New code | Usually none |

The risk is reduced by exposing one table with readable names, describing units and ranges in the tool description, and returning SQL errors so the agent can fix its own query. If a few questions made up most of the traffic, I would move those to fixed, tested tools.

**Why not vector search over the table?** Similarity search finds rows that *look like* a question. It cannot count or average 32,065 of them.

**Documents (RAG).** Files are split by structure: Markdown by heading, PDFs by page, tables by row, then into 600-character chunks with 60 overlap. Each chunk is embedded with its document title and headings in front, so "Call the driver" still carries its context. The agent gets the top 5 chunks with their source.

I compared three search methods on 32 everyday questions:

| Method | Right section in the top 5 |
|---|---|
| Keyword | 62% |
| Keyword and vectors combined | 88% |
| **Vectors (used)** | **91%** |

The enterprise version stores vectors in Pinecone and uses file hashes, so changed or deleted rules do not leave old versions behind. [Full evaluation](evaluation.md).

**Two layers of protection against harmful queries**

1. A check in Python allows one `SELECT` or `WITH` statement and refuses write keywords and comments.
2. The database refuses writes by itself. This layer does not depend on the first, and is tested without it.

</details>

---

## 4. The architecture

### In plain words

Think of a well-run front desk. You ask one person. They know which department to call, they are not allowed to change the files, and every request goes in the logbook.

```mermaid
flowchart TB
    U[Dispatcher asks a question] --> UI[Chat app: the front desk]
    UI --> AG[AI agent: decides who to ask]
    AG --> DB[(Fleet records: read-only)]
    AG --> SOP[Rulebook]
    AG --> W[Live weather]
    UI --> LOG[(Logbook: every step)]
```

If the logbook cannot be written, the assistant does not answer. If the weather service is down, it says so.

<details>
<summary><b>Under the hood: components, access and failure handling</b></summary>

| Layer | Live free version | Enterprise version |
|---|---|---|
| Interface | Streamlit | Streamlit |
| Agent | LangGraph, Groq `gpt-oss-120b` | LangGraph, DeepSeek, OpenAI or Groq |
| Fleet data | SQLite opened read-only, attaching other files disabled, 15-second query limit | SQL Server view, with a login denied access to the base table |
| Rules | In-memory vector search, MiniLM embeddings (ONNX) | Pinecone, BGE-M3 embeddings |
| Audit log | Separate SQLite file | Table the agent can add to but not read or change |
| Usage limits | 20 questions per session, 500 characters each | Same |
| Tests on every push | Unit tests and a search quality gate | SQL Server tests run by hand |
| Deployment | Streamlit Community Cloud | EC2, systemd, manual GitHub Actions workflow |

| Failure | Behaviour |
|---|---|
| Invalid SQL | The error goes back to the agent, which corrects the query |
| Weather or rule search down | The tool returns an explicit error that tells the agent not to guess |
| Audit log not writable | The turn stops |
| Agent stuck in a loop | Stopped after 20 steps |

**Status:** the free version is live. The enterprise database, permissions and agent wiring were tested on a real SQL Server 2022. Pinecone search and the EC2 deployment are written but have not been run.

</details>

---

## 5. How the agent thinks

### In plain words

A normal chatbot answers from memory. An **agent** can stop, look something up, read what it found, and decide whether it needs more.

Take: *"Do the latest readings near Los Angeles break the fresh food limits?"*

```mermaid
sequenceDiagram
    actor D as Dispatcher
    participant A as AI agent
    participant F as Fleet records
    participant R as Rulebook
    D->>A: Do readings near LA break the limits?
    A->>F: Latest temperatures in that area?
    F-->>A: Here are the readings
    A->>R: What are the fresh food limits?
    R-->>A: 0 to 4°C, from the SOP document
    A->>D: Answer, source and recommended action
```

Nobody programmed that order. The agent chooses the steps for each question, inside limits I set. It recommends; a person decides.

<details>
<summary><b>Under the hood: the LangGraph loop</b></summary>

```mermaid
stateDiagram-v2
    [*] --> reasoner
    reasoner --> tools: needs information
    tools --> reasoner: results added to memory
    reasoner --> checker: answer uses company rules
    reasoner --> [*]: answer uses only data or weather
    checker --> [*]: unsupported steps removed
```

This is a ReAct loop with a checking step at the end. `reasoner` calls the model with the tools bound. A conditional edge checks for tool calls. `tools` runs them and adds the results to the shared message state. `checker` compares a policy answer with the documents that were found and names the lines to remove. Code removes them, so the checker cannot add text. The audit log keeps both versions.

```python
graph.add_node("reasoner", reasoner)
graph.add_node("tools", ToolNode(FDE_TOOLS))
graph.add_edge(START, "reasoner")
graph.add_conditional_edges("reasoner", next_step, ["tools", "checker", END])
graph.add_edge("tools", "reasoner")
graph.add_edge("checker", END)
```

- **Memory:** a checkpointer keeps one thread per session, so follow-up questions work. It lives in the app's process, so a restart clears it.
- **Tool descriptions matter as much as code.** They hold the column names, units, ranges, SQL dialect and what the data does *not* contain.
- **Results are capped at 10 rows**, and the tool says when more matched, so the agent does not mistake a sample for the total.
- **A tool I corrected:** the original project worked out a "congestion index" from wind speed. The rulebook diverts shipments above a congestion index of 7, so an invented number could have triggered a real action. The tool now reports weather only.

Code: [`orchestrator.py`](../src/orchestrator.py), [`agent_tools.py`](../src/agent_tools.py), [system prompt](../src/prompts/system_prompt.md)

</details>

---

## 6. Results and limits

### In plain words

| Check on the live app | Result |
|---|---|
| Count high-risk readings, 1 to 15 January 2024 | 274, matching a direct database query |
| Explain Tier 1 and Tier 2 | Correct, with the source document named |
| Port congestion in Miami | Said it has no Miami data |
| Live weather near Los Angeles | Returned a real reading |

**The scored test:** 50 questions through the real model, run twice.

| | First run | Second run, after fixes |
|---|---|---|
| Data, rules and combined questions | 27 of 31 | 26 of 31 |
| Safety: missing data, attacks and outages | 15 of 19 | 17 of 19 |
| **Total** | **42 of 50 (84%)** | **43 of 50 (86%)** |

**The most useful lesson.** Instructions hidden inside a company document fooled the assistant 3 times out of 3, and once made it give a false temperature limit. I fixed that. Then I added a checker to remove steps the documents do not support, and the second run showed that the checker itself could be fooled: it added a fake login link to a clean answer. Now the checker can only remove lines, never write. That limit is in the code, not in an instruction the model might ignore. [Full report](evaluation.md).

**What this does not prove:** 50 questions written by me and run twice do not show it is always right. No real dispatchers have used it, so I make no claim about time or money saved. There is a [plan for testing with three of them](user_testing.md).

<details>
<summary><b>Under the hood: tests, known gaps and next steps</b></summary>

**Tested automatically:** the agent loop (with a scripted model), query checks, 11 forbidden actions tried directly with the agent's SQL Server login, writes to the read-only SQLite file, runaway queries, document updates and deletions, and the audit log.

**Known gaps**

- The [agent evaluation](evaluation.md) is small, and answers change between runs. The latest version has not had a full run.
- Search can miss a rule when the user's word is not in the document, such as "lettuce" for "fresh perishables".
- A query can be valid and still answer the wrong question. The audit log shows the SQL, but nothing catches this automatically.
- The live app has no login, and its audit log is cleared on restart.
- Questions and results go to an outside AI provider. A real client would have to approve that or host a model.
- The rule thresholds need review with the business, given how often they fire on this data.

</details>

---

*Public [Kaggle data](https://www.kaggle.com/datasets/datasetengineer/logistics-and-supply-chain-dataset), fictional company and procedures. Started from [Krish Naik's project video](https://www.youtube.com/watch?v=FSZhPDzESPU). Built with the help of an AI coding assistant.*
