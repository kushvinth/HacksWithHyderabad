# CFO-Memory

Memory-powered 13-week cash-flow and working-capital copilot for small businesses and Indian MSMEs.

## Stack
- **Backend:** Python + FastAPI (`backend/`)
- **Orchestration & MCP Host:** LangGraph + `langchain.mcp` multi-client host
- **Financial Truth:** PostgreSQL + SQLAlchemy (`Decimal` currency arithmetic)
- **Experiential Memory:** Vectorize Hindsight (`retain`, `recall`, `reflect`)
- **Ingestion:** Docling + Polars (+ PaddleOCR fallback)
- **Frontend:** Next.js (`frontend/`)

## Local Quick Start
```bash
cp .env.example .env
docker compose up --build
```

Run backend tests locally:
```bash
cd backend
python3 -m pytest
```
