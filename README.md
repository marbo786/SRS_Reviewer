<div align="center">

# SRS Reviewer

**Find vague, conflicting and untraceable requirements before they become bugs.**

Upload a Software Requirements Specification and its PlantUML diagrams. Every finding points to the source text, every score shows how it was calculated, and AI suggestions stay proposals until a person accepts them.

[![CI](https://img.shields.io/github/actions/workflow/status/marbo786/SRS_Reviewer/ci.yml?branch=main&label=CI&logo=githubactions&logoColor=white)](https://github.com/marbo786/SRS_Reviewer/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![Node](https://img.shields.io/badge/Node-22.13%2B-339933?logo=nodedotjs&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-20232A?logo=react&logoColor=61DAFB)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue)](LICENSE)

[Features](#features) · [Quick start](#quick-start) · [How it works](#how-it-works) · [Development](#development) · [Docs](#documentation)

</div>

---

SRS Reviewer is built for software engineering students, instructors and small teams. It helps a person review a spec; it does not certify that a spec is correct or complete.

## Features

| | |
|---|---|
| 📄 **Requirements review** | Upload DOCX or text-based PDF files, check the extracted paragraphs and tables, and fix text, IDs or classifications before analysis. |
| 🧩 **Architecture checks** | Add use-case, class and sequence diagrams in PlantUML to find unresolved relationships, operation mismatches, disconnected elements and trace gaps. |
| 🎯 **Scoped analysis** | Choose requirements only, or requirements plus all three diagram types. The deterministic checks need no AI service. |
| 📊 **Explainable results** | Prioritized findings with quoted evidence and source locations, and scores that show their weights. Incomplete runs are marked partial rather than given a misleading grade. |
| ✨ **Optional AI suggestions** | Testability and conflict checks plus rewrite proposals, with validation and text diffs. You accept, edit or reject each one. |
| 🔗 **Traceability** | Confirm or reject candidate links, add manual ones, and follow impact paths into the architecture. |
| 🕓 **Revision history** | Start a new draft, rerun, and compare findings between revisions. Earlier reports and source files stay available. |
| 📤 **Sharing** | Search and filter findings, print a full report, and download the trace matrix as CSV. |

Projects are private to their owner. Multi-user projects and classroom workflows are planned but not built yet.

### Example

Say the SRS contains *"The catalog shall respond fast."*

1. Upload the document and check the extracted requirement against its source.
2. Run a requirements-only analysis. An ambiguity finding flags the statement.
3. Agree on a real response target with your stakeholders. That decision is yours, not the tool's.
4. Save the fix in a new draft and analyze again.
5. Compare the two reports to see which findings disappeared, stayed or appeared.

Try it with the [sample library SRS](frontend/public/Sample_Requirement/sample-requirements.docx), or select **Try a sample review** on the dashboard.

## Quick start

### With Docker (recommended)

```bash
cp backend/.env.example backend/.env
docker compose up --build
```

Open **http://localhost:5173**. The API is also exposed at http://localhost:8001 for debugging.

Compose runs PostgreSQL, Redis, the API, a Celery worker and dispatcher, and an nginx container that serves the built frontend.

### Without Docker

Requires **Python 3.13** and **Node 22.13+** (Node 24 recommended). Local mode uses SQLite and needs three terminals.

**1. API**

```bash
cd backend
cp .env.example .env
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m alembic upgrade head
uvicorn app.main:app --port 8000
```

**2. Analysis worker** (with the same virtual environment activated)

```bash
cd backend
python -m app.jobs.worker
```

> [!IMPORTANT]
> Without a running worker, analyses stay **queued** forever.

**3. Frontend**

```bash
cd frontend
npm ci
npm run dev
```

Open **http://localhost:5173**. Vite proxies `/api` to the API on port 8000.

### AI provider

The default `LLM_PROVIDER=mock` needs no API key. For hosted AI, set `LLM_PROVIDER=groq` and `GROQ_API_KEY` in `backend/.env`. Before you enable paid inference, set `LLM_PRICING` and the budget limits described in `.env.example`.

## How it works

```mermaid
flowchart LR
    Sources[DOCX / text PDF / PlantUML] --> Draft[Extraction preview<br/>and draft corrections]
    Draft --> Run[Sealed revision<br/>and queued analysis]
    Run --> Checks[Deterministic checks]
    Checks --> AI[Optional bounded<br/>AI checks]
    AI --> Report[Findings, trace links<br/>and scoped scores]
    Report --> Review[Human review<br/>and decisions]
    Review --> Next[New draft<br/>and comparison]
```

- **Durable jobs:** analysis runs go through a transactional outbox with worker leases, checkpoints, cancellation and recovery. A failed run never wipes the last good report.
- **Annotations, not rewrites:** review decisions and manual links are recorded as annotations. They never silently change a published score.
- **AI gateway:** redaction, output validation, scoped caching, token and cost budgets, and usage auditing. Hosted inference uses Groq. A loopback-only OpenAI-compatible adapter exists in `backend/app/llm/local_provider.py`, but its output quality with real models hasn't been evaluated.

### Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, Radix UI |
| Backend | FastAPI, SQLAlchemy 2, Alembic, Pydantic |
| Jobs | Local polling worker (SQLite) or Celery + Redis (Compose) |
| Storage | SQLite (local) or PostgreSQL 16 (Compose) |
| Parsing | python-docx, pdfplumber, a PlantUML subset parser |
| Quality | pytest, Playwright with axe accessibility checks, ruff, ESLint, pip-audit, npm audit, gitleaks |

### Project layout

```text
backend/
  app/
    routers/     HTTP endpoints
    pipeline/    SRS & UML parsers, checks, scoring
    llm/         AI providers and gateway
    jobs/        local worker, Celery app, dispatcher
    models/      SQLAlchemy models
  alembic/       database migrations
  tests/         pytest suite
frontend/
  src/pages/     routed screens
  src/components/
  tests/         Playwright browser tests
docs/            design and operations guides
scripts/         smoke tests and tooling
```

## Development

Install the backend dev tools:

```bash
cd backend
pip install -r requirements-dev.txt
```

From the repository root, lint the Python code:

```bash
ruff check .
```

Run the backend tests:

```bash
cd backend
python -m pytest tests/
```

Lint and build the frontend:

```bash
cd frontend
npm run lint
npm run build
```

Run the full HTTP and browser journey against disposable services:

```bash
python scripts/check_http_local.py --browser
```

CI also runs PostgreSQL migration tests, Compose smoke and recovery tests, dependency audits and secret scanning. See the [development guide](docs/DEVELOPMENT.md) and the [workspace guide](docs/REVIEW_WORKSPACE.md).

## Limitations

- **Scores are scoped.** They cover only the selected scope and rubric. Use them to track comparable revisions, not to prove overall quality. Results from different scopes or rule configurations aren't comparable.
- **The parsers handle a documented subset of formats.** Supported: DOCX paragraphs and tables, text PDFs, and use-case, class and sequence PlantUML. Scanned PDFs need OCR, which isn't implemented. Text boxes, nested tables and unusual PlantUML syntax aren't guaranteed to parse.
- **AI output needs a human check,** especially when a suggestion adds numbers, conditions or exceptions.
- **The tests guard against regressions.** They don't measure accuracy on real-world specs, full accessibility conformance or usability.

## Status

This is an academic prototype, demonstrated locally rather than deployed in production. Upload, extraction, analysis, review and revisions work end to end.

On the roadmap: PDF/DOCX report exports, corrected-document output, configurable rubrics, collaboration and classroom features, evaluated semantic suggestions, acceptance-test generation and production hardening. See [remaining work](docs/REMAINING_WORK.md).

## Reviewing this project with itself

`docs/diagrams/` holds use-case, class and sequence diagrams of SRS Reviewer in PlantUML. They cite the requirement IDs FR-1 to FR-23 of the project's own specification. To use them, create a project with the **Requirements and architecture** scope and upload the specification with the three files.

## Documentation

| Guide | What it covers |
|---|---|
| [Development](docs/DEVELOPMENT.md) | Setup, configuration, security model, verification |
| [Analysis contract](docs/ANALYSIS_CONTRACT.md) | What each check and score means |
| [AI safety](docs/AI_SAFETY.md) | Redaction, validation, budgets, caching |
| [Revision history](docs/REVISION_HISTORY.md) | Drafts, immutable runs, backups, retention |
| [Worker operations](docs/JOBS.md) | Job queue, leases, recovery |
| [Review workspace](docs/REVIEW_WORKSPACE.md) | The report UI and its checks |

## License

[MIT](LICENSE)


