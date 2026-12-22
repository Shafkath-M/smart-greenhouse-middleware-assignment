# Collaborative Smart Greenhouse

**Module:** SCS2314 Middleware Architecture — Group Assignment  
A 5-node fault-tolerant distributed greenhouse system (`hub`, `zone-a`, `zone-b`, `zone-c`, `zone-d`) built with Python, FastAPI, `httpx`, SQLite, and Docker Compose.

## Team Members

| Name | Index Number | Email | Role |
| :--- | :--- | :--- | :--- |
| `<Name>` | `<Index>` | `<email>` | Member 1 — Time & Ordering |
| `<Name>` | `<Index>` | `<email>` | Member 2 — Consensus (Raft) |
| `<Name>` | `<Index>` | `<email>` | Member 3 — Fault Tolerance & Transport |
| `<Name>` | `<Index>` | `<email>` | Member 4 — Replication & Consistency |

## Links

- **Git Repository:** `<ADD_GITHUB_REPO_URL>`
- **Demo Video (Unlisted YouTube, ≤15 min):** `<ADD_YOUTUBE_URL>`

## Prerequisites

- Docker & Docker Compose v2 (`docker compose`)
- Python 3.11 or 3.12 (for running client and fault scripts)

## Quick Start

```bash
docker compose up --build
```

To reset all persisted container volumes and start completely fresh:

```bash
docker compose down -v
docker compose up --build
```

## Fault Demo Commands

> Python fault-injection scripts (`scripts/fault_*.py`) will be added in Sprint 6 and run identically on Windows and Linux.