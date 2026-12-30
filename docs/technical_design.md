# Technical design

This describes enterprise mode. Easy mode swaps SQL Server for a read-only SQLite file, Pinecone for in-memory vector search with a small ONNX model, and database logins for one audit password.

## Problem

A logistics company keeps its fleet telemetry in a legacy SQL Server database. Staff can only use it through complex dashboards and must look up procedures by hand. They want to ask questions in plain language.

## Design decisions

| Decision | Reason |
|---|---|
| Text-to-SQL, not one tool per report | Questions vary too much to list. The agent sees SQL errors and corrects itself. |
| Vector search for SOPs | Staff will not use the document's exact words. |
| Security in the database | Prompt injection cannot get past missing permissions. |
| Audit log in the client's database | No trace data goes to an outside service. |
| One Pinecone index per embedding model | Vectors from different models cannot be compared. |

## Agent loop

```mermaid
flowchart LR
    Start --> Reasoner
    Reasoner -->|needs data| Tools
    Tools --> Reasoner
    Reasoner -->|data answer| Answer
    Reasoner -->|policy answer| Checker
    Checker -->|unsupported steps removed| Answer
```

A turn stops after 20 steps. Conversation memory is held in the app process, so a restart clears it.

## Failure behaviour

| Failure | Result |
|---|---|
| Bad SQL | The error goes back to the agent, which retries |
| Weather or SOP search down | The agent is told not to guess |
| Audit log not writable | The turn stops; nothing is answered without a record |

## Data access

| Login | Can do |
|---|---|
| `usr_fde_ro` (agent) | Read `VW_ACTIVE_FLEET`; add audit rows |
| `usr_fde_auditor` | Read the audit log |
| `sa` | Setup scripts only; not stored on the app server |

The agent's queries are also checked in Python: one statement, starting with `SELECT` or `WITH`, with no write keywords. An administrator can still alter the audit log.

Questions and tool results are sent to the chosen LLM provider, and SOP text is stored in Pinecone. Get the client's approval for both before using real data.

## SOP sync

Each file's hash is stored in `.cache/`. Changed files have their old chunks deleted and are uploaded again; removed files are deleted. Markdown is split by heading, PDF by page, and tables by row.

## About the dataset

Kaggle describes it as Southern California data, but its coordinates cover latitude 30 to 50 and longitude -120 to -70. It has one row per hour and no vehicle or shipment ID, so a single truck cannot be tracked. Cargo temperatures run from -10 to 40°C, so many readings break the 0 to 4°C limit.

## Differences from the video

- Uses its own database, not `master`.
- The audit page uses a read-only auditor login instead of `sa`.
- The weather tool does not return a "congestion index". The video derives one from wind speed, and the SOP's "above 7, divert" rule could then act on a made-up number.
- The SOP's exact wording, the 0.75 delay threshold and the diversion site are invented where the video does not give them clearly.
