# Enterprise setup (SQL Server, Pinecone, AWS)

This is the full version from the video. For the free version, see [Start here](start_here.md).

## Keeping the cost down

The first four points come from the video:

- **Skip AWS.** Phases 1 to 5 run entirely on your own computer.
- **Use the free local embedding model** (`EMBEDDING_MODE=local`) instead of OpenAI's.
- **Buy the smallest DeepSeek top-up.** The presenter paid about $2 and used $0.07. Or set `AGENT_LLM=groq`, which is free.
- **On AWS, stop both servers when you are not using them.** The Docker volume keeps your data. AWS offers new accounts free credits; check what yours has.
- **Stopped servers still cost a little** for their disks. When you are finished, terminate both servers and delete leftover disks and IP addresses.
- **Set a budget alert** in AWS Billing before you launch anything.

Run every command from the project root. Python 3.12 and Docker are required.

## Phase 0: Install

1. Create the environment. On Windows, activate with `.venv\Scripts\activate`.

   ```bash
   python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirements-enterprise.txt -r requirements-dev.txt
   ```

2. Install Microsoft's [ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server).
3. Copy `.env.enterprise.example` to `.env`. Choose three different SQL passwords (8+ characters with upper case, lower case, digits and a symbol).

## Phase 1: The legacy system

1. Start SQL Server, using your `SQL_ADMIN_PASSWORD`:

   ```bash
   docker run -d --name legacy-mssql --restart unless-stopped -e ACCEPT_EULA=Y -e 'MSSQL_SA_PASSWORD=<your password>' -p 1433:1433 -v mssql_data:/var/opt/mssql mcr.microsoft.com/mssql/server:2022-latest
   ```

2. Put the Kaggle CSV (link in `data/source/data.txt`) in `data/raw/`, or make synthetic data:

   ```bash
   python -m src.sample_data
   ```

3. Load it:

   ```bash
   python scripts/ingest_legacy_data.py
   ```

To browse the data, use the "SQL Server (mssql)" extension in VS Code: server `localhost`, login `sa`, trust the server certificate.

## Phase 2: Security

Run this again after every data load, because reloading replaces the table.

```bash
python scripts/setup_security.py
```

## Phase 3: SOP search

1. Create an API key at [app.pinecone.io](https://app.pinecone.io) and set `PINECONE_API_KEY`.
2. Sync the SOP files. The first run downloads the embedding model (about 2 GB). Run it again whenever a file in `data/policy/` changes.

   ```bash
   python scripts/ingest_sop_pinecone.py
   ```

## Phase 4: The agent

1. Create an API key at [platform.deepseek.com](https://platform.deepseek.com) and set `DEEPSEEK_API_KEY`. To use OpenAI, set `AGENT_LLM=openai`, `AGENT_MODEL` and `OPENAI_API_KEY`.
2. Check each tool, then chat in the terminal:

   ```bash
   python -m src.agent_tools
   ```

   ```bash
   python -m src.orchestrator
   ```

Try these questions:

- Find the latest readings near Los Angeles (34.05, -118.24), check the weather there, and tell me if the cargo temperature breaks the SOP for fresh perishables.
- I'm new on the night shift. What is the difference between Tier 1 and Tier 2?
- What is the port congestion index in Miami right now? (It should say there is no Miami data.)

## Phase 5: The app

```bash
streamlit run src/ui.py
```

For the audit page, sign in with `SQL_AUDITOR_USER` and its password.

## Phase 6: Deploy to AWS

The video uses two `c7i-flex.large` Ubuntu 24.04 servers with 30 GB disks. That size (4 GB RAM) ran out of memory with the local embedding model. Use 8 GB for the app server, or set `EMBEDDING_MODE=openai`. AWS charges for both servers while they run.

**Security groups**

| Server | Port | Allow from |
|---|---|---|
| Database | 22, 1433 | Your IP |
| Database | 1433 | The app server's security group |
| App | 22 | Your IP (see the note on CI/CD) |
| App | 8501 | Your users' IP range |

The app has no login page. Anyone who can reach port 8501 can query the fleet data and spend your LLM credit, so open it to everyone only for a short demo.

**Database server:** install Docker, run the container from Phase 1, then run Phases 1 and 2 from your computer with `SQL_SERVER_HOST` set to its public IP.

**App server:**

```bash
curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | sudo gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg
curl -fsSL https://packages.microsoft.com/config/ubuntu/24.04/prod.list | sudo tee /etc/apt/sources.list.d/mssql-release.list
sudo apt-get update
sudo ACCEPT_EULA=Y apt-get install -y msodbcsql18 python3-venv git
git clone <your repository URL> ~/cold-chain-logistics-ai
cd ~/cold-chain-logistics-ai
python3 -m venv .venv
.venv/bin/pip install -r requirements-enterprise.txt
cp .env.enterprise.example .env && chmod 600 .env && nano .env
sudo cp deploy/streamlit.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now streamlit
```

In this `.env`, use the database server's **private** IP, and leave out the admin and auditor passwords.

**CI/CD:** in GitHub, open Settings > Environments, create `production`, and add these secrets:

| Secret | Value |
|---|---|
| `EC2_HOST` | App server public IP |
| `EC2_USER` | `ubuntu` |
| `EC2_SSH_KEY` | Contents of the `.pem` file |
| `EC2_KNOWN_HOSTS` | Output of `ssh-keyscan <app server IP>` |

Then run Actions > Manual deploy to EC2. GitHub's runners have changing IP addresses, so port 22 must be open to them during a deploy. The video opens it to everyone; close it again afterwards.
