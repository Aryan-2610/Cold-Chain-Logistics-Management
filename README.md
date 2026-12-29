# Cold-Chain Logistics Management — AI Incident Control Console

An AI-powered cold-chain operations copilot that lets logistics dispatchers and stakeholders investigate fleet telemetry anomalies, correlate shipments with live corridor weather, and generate SOP-grounded action plans through an auditable web console.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-1C3C3C)
![SQL Server](https://img.shields.io/badge/Database-SQL%20Server-CC2927?logo=microsoftsqlserver&logoColor=white)
![Pinecone](https://img.shields.io/badge/Vector%20DB-Pinecone-000000)
![Streamlit](https://img.shields.io/badge/UI-Streamlit-FF4B4B?logo=streamlit&logoColor=white)

## Overview

Modern logistics teams often sit on legacy ERP/telemetry tables, live weather feeds, and fragmented compliance SOP documents. This project unifies those sources behind a **LangGraph tool-calling agent** with a strict **least-privilege SQL layer**:

- **Chat with fleet telemetry** via a clean semantic SQL view (`FDE_VIEWS.VW_ACTIVE_FLEET`) mapped over a simulated legacy raw table (`dbo.TBL_SC_FLEET_HIST_RAW`, 32,065 rows).
- **Enrich incidents with live weather** using the Open-Meteo API to separate environmental disruptions from equipment breaches.
- **Ground every recommendation in SOPs** retrieved from Pinecone using an incremental, hash-cached, multi-format RAG ingestion pipeline.
- **Maintain a full audit trail** of every tool call, raw tool output, and synthesized response in SQL Server (`FDE_VIEWS.AgentAuditLog`).

## Architecture

```mermaid
flowchart LR
    User["Dispatcher / Stakeholder"] --> UI["Streamlit UI<br/>(src/ui.py)"]
    UI --> Agent["LangGraph Orchestrator<br/>(src/orchestrator.py)"]
    Agent -->|"tool calls"| Tools["ToolNode<br/>(src/agent_tools.py)"]
    Tools -->|"query_telemetry_db<br/>(SELECT only)"| View["SQL Server<br/>FDE_VIEWS.VW_ACTIVE_FLEET"]
    Tools -->|"fetch_corridor_conditions"| Weather["Open-Meteo REST API"]
    Tools -->|"search_compliance_sop<br/>(top k=2)"| Pinecone["Pinecone Serverless Index"]
    UI -.->|"INSERT audit trace"| Audit["SQL Server<br/>FDE_VIEWS.AgentAuditLog"]
    Admin["Admin Credentials"] -->|"Read audit logs"| Audit

    CSV["Raw Fleet CSV<br/>(32,065 rows)"] --> IngestDB["scripts/ingest_legacy_data.py"] --> RawTbl["dbo.TBL_SC_FLEET_HIST_RAW"] --> View
    SOPs["data/policy/*<br/>(.md, .txt, .pdf, .csv, .xlsx)"] --> IngestSOP["scripts/ingest_sop_pinecone.py"] --> Pinecone
```

## Key Features

- **Multi-Provider LLM Factory** (`src/orchestrator.py`): Switch reasoning models via the `Agent_llm` environment variable without changing application code:
  - `OPENAI` — `gpt-4o`
  - `DEEPSEEK` — `deepseek-v4-flash` (via `https://api.deepseek.com`)
  - `GEMINI` — `gemini-2.5-flash` (or override with `GEMINI_MODEL`)
  - Default / fallback — local Ollama `qwen2.5:7b`
- **Least-Privilege SQL Security Layer** (`scripts/setup_security_and_view.sql`, `create-log-table.sql`):
  - Exposes business-friendly column aliases via `FDE_VIEWS.VW_ACTIVE_FLEET`.
  - Binds the agent to `usr_fde_ro`, which has `SELECT` on the view, `INSERT` on `FDE_VIEWS.AgentAuditLog`, and an explicit `DENY` on `dbo.TBL_SC_FLEET_HIST_RAW`.
  - `query_telemetry_db` further enforces read-only `SELECT` statements and caps output to 10 rows per query.
- **Incremental Multi-Format SOP Ingestion** (`scripts/ingest_sop_pinecone.py`):
  - Supports `.md`, `.txt`, `.pdf`, `.csv`, `.xlsx`, and `.xls` files in `data/policy/`.
  - Splits Markdown by headers and chunks documents with `chunk_size=1000` and `chunk_overlap=200`.
  - Tracks MD5 hashes in `data/cache/ingestion_hash_cache.json` to skip unchanged files, re-index modified files, and purge deleted documents from Pinecone.
  - Supports dual isolated Pinecone indexes: `fde-sop-index-openai` (1536-dim) and `fde-sop-index-local` (1024-dim, default `BAAI/bge-m3`), with automatic recreation if an existing index has a mismatched dimension.
  - Batches uploads in groups of 100 chunks with deterministic IDs (`<filename>::chunk_<idx>`).
- **Live Corridor Weather Tool** (`fetch_corridor_conditions`): Queries `https://api.open-meteo.com/v1/forecast` for ambient temperature, wind speed, and a computed disruption rating (`LOW` / `MODERATE` / `HIGH`).
- **Structured Executive Outputs** (`src/prompts/system_prompt.txt`): Instructs the agent to follow the telemetry → weather → SOP workflow and return a formatted report with *Executive Summary*, *Telemetry & Environment Analysis* table, *Required Action Plan*, and *SOP Compliance Citation*.
- **Dual-Mode Streamlit Console** (`src/ui.py`):
  - **Dispatch Console:** Conversational interface with live status updates, per-session LangGraph `MemorySaver` threads, and expandable tool input/output traces.
  - **Security & Audit Logs:** Credential-gated admin view (`SQL_ADMIN_USER` / `SQL_ADMIN_PASSWORD`) inspecting `FDE_VIEWS.AgentAuditLog`.

## Project Structure

```text
.
├── .streamlit/
│   └── config.toml                          # Headless server config (port 8501)
├── data/
│   ├── cache/
│   │   └── ingestion_hash_cache.json        # MD5 hash cache for incremental SOP sync
│   ├── policy/
│   │   └── Cold_Chain_Incident_SOP_v2.md    # Sample SoCal cold-chain SOP (v2.4)
│   └── raw/
│       └── dynamic_supply_chain_logistics_dataset.csv
├── docs/
│   └── instructions.md                      # Quick setup & cleanup notes
├── scripts/
│   ├── check_fde.sql                        # Sanity checks for view vs. raw table permissions
│   ├── ingest_legacy_data.py                # Loads CSV into dbo.TBL_SC_FLEET_HIST_RAW
│   ├── ingest_sop_pinecone.py               # Incremental multi-format RAG ingestion
│   └── setup_security_and_view.sql          # Creates FDE_VIEWS, VW_ACTIVE_FLEET, usr_fde_ro
├── src/
│   ├── prompts/
│   │   └── system_prompt.txt                # Executive report & tool-ordering prompt
│   ├── agent_tools.py                       # SQL, Open-Meteo, and Pinecone LangChain tools
│   ├── orchestrator.py                      # LangGraph state machine & CLI test loop
│   └── ui.py                                # Streamlit Dispatch Console & Audit Log viewer
├── create-log-table.sql                     # Creates FDE_VIEWS.AgentAuditLog & INSERT grant
├── deploy-learn.md                          # Manual Docker → ECR → EC2 deployment checklist
├── requirements.txt                         # Pinned Python 3.12 dependencies
└── sample_ques.txt                          # Example dispatcher prompts
```

## Prerequisites

- **Python 3.12** (dependencies pinned against `3.12.13`)
- **Microsoft SQL Server** (e.g., SQL Server 2022 in Docker)
- **ODBC Driver 18 for SQL Server** installed on the host OS
- **Pinecone** account and API key (serverless indexes are created in `aws` / `us-east-1`)
- API key for your chosen LLM provider (or a local **Ollama** instance running `qwen2.5:7b`)

## Environment Variables

Create a `.env` file in the project root (already ignored by `.gitignore`):

| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `Agent_llm` | No | `OLLAMA` | LLM backend: `OPENAI`, `DEEPSEEK`, `GEMINI`, or `OLLAMA` |
| `OPENAI_API_KEY` | Conditional | — | Required when `Agent_llm=OPENAI` or `Embeddings_model=OPENAI` |
| `DEEPSEEK_API_KEY` | Conditional | — | Required when `Agent_llm=DEEPSEEK` |
| `GEMINI_API_KEY` | Conditional | — | Required when `Agent_llm=GEMINI` (`GOOGLE_API_KEY` also supported) |
| `GEMINI_MODEL` | No | `gemini-2.5-flash` | Override Gemini model name |
| `Embeddings_model` | No | `LOCAL` | Embedding backend: `OPENAI` (1536-dim) or `LOCAL` (1024-dim) |
| `Local_Embedding_Model` | No | `BAAI/bge-m3` | HuggingFace model used when `Embeddings_model=LOCAL` |
| `PINECONE_API_KEY` | Yes | — | Pinecone API key for SOP vector retrieval & ingestion |
| `SQL_SERVER_HOST` | No | `localhost` | SQL Server hostname or IP |
| `SQL_SERVER_PORT` | No | `1433` | SQL Server TCP port |
| `SQL_ADMIN_USER` | Yes | — | Privileged SQL user for legacy ingestion and Audit Log viewer |
| `SQL_ADMIN_PASSWORD` | Yes | — | Password for `SQL_ADMIN_USER` |
| `SQL_AGENT_USER` | No | `USR_FDE_RO` | Least-privilege SQL user used by the agent & audit inserts |
| `SQL_AGENT_PASSWORD` | Yes | — | Password for `SQL_AGENT_USER` |

## Setup & Usage

### 1. Install Dependencies

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Initialize SQL Server Schema & Security

1. Load the raw fleet dataset into `dbo.TBL_SC_FLEET_HIST_RAW`:
   ```bash
   python scripts/ingest_legacy_data.py
   ```
2. Run [scripts/setup_security_and_view.sql](scripts/setup_security_and_view.sql) as an admin user to create `FDE_VIEWS.VW_ACTIVE_FLEET` and the read-only `usr_fde_ro` login.
   > **Security note:** Replace the placeholder password in `scripts/setup_security_and_view.sql` and match it with `SQL_AGENT_PASSWORD` in your `.env`.
3. Run [create-log-table.sql](create-log-table.sql) to create `FDE_VIEWS.AgentAuditLog` and grant `INSERT` permission to `USR_FDE_RO`.
4. (Optional) Verify permissions with [scripts/check_fde.sql](scripts/check_fde.sql) while logged in as `usr_fde_ro` — querying the view should succeed and querying the raw table should be denied.

### 3. Ingest SOP Documents into Pinecone

```bash
python scripts/ingest_sop_pinecone.py
```

> **Hardware note:** `scripts/ingest_sop_pinecone.py` sets `device='mps'` (Apple Silicon) for local HuggingFace embeddings, while `src/agent_tools.py` runs on `device='cpu'`. If you are running on Linux/Windows without MPS, change `'mps'` to `'cpu'` or `'cuda'` in `scripts/ingest_sop_pinecone.py`.

### 4. Run the Application

**Streamlit Dispatch Console (recommended):**
```bash
streamlit run src/ui.py
```
Opens on `http://localhost:8501` (configured in [.streamlit/config.toml](.streamlit/config.toml)).

**Interactive CLI Loop:**
```bash
python src/orchestrator.py
```

**Smoke-Test Individual Tools:**
```bash
python src/agent_tools.py
```

## Sample Dispatcher Queries

From [sample_ques.txt](sample_ques.txt):

- *"Find any active shipments near Los Angeles (Latitude ~33.8, Longitude ~-118.2), check the local weather there, and tell me if the current cargo temperature violates the SOP for fresh perishables."*
- *"I'm a new dispatcher on the night shift. Can you quickly explain the difference between a Tier 1 and Tier 2 escalation?"*
- *"What is the exact port congestion index in Miami right now, and what does the SOP say we should do about it?"*

## Deployment Notes

See [deploy-learn.md](deploy-learn.md) for the planned manual cloud deployment workflow:

1. Build an `linux/amd64` Docker image locally with `docker buildx build`.
2. Push the image to **Amazon ECR**.
3. Pull and run the container on an **EC2** instance exposing port `8501` (with an IAM role for ECR access, externalized environment secrets, and network access to SQL Server and Pinecone).

## Hardening Checklist Before Production

- Replace the hardcoded demo login password in `scripts/setup_security_and_view.sql`.
- Enable TLS verification (`Encrypt=yes;TrustServerCertificate=no`) in the SQLAlchemy ODBC connection strings once your SQL Server instance has valid certificates.
- Add `*.pyc` / `__pycache__/` and runtime log files to `.gitignore`.
- Move `MemorySaver` to a persistent LangGraph checkpointer if multi-replica or restart-safe conversation memory is needed.
