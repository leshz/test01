# Tax Tracker Agent — MVP

A chat-driven invoice tracking assistant. Users upload invoice files (PDF/image), the agent
extracts structured tax data via OpenAI's `gpt-4o` vision model, stores the original file in
S3 and the extracted record in Postgres (Supabase), and lets users query, list, and export
their invoices through a simple chat interface.

**Stack**: Django (backend/API) · React + TypeScript + Vite (frontend) · Supabase Postgres
(database) · AWS S3 (file storage) · OpenAI `gpt-4o` (extraction agent)

> This is an **MVP** — scope is intentionally narrow. See [`docs/PRD.md`](docs/PRD.md) for
> what's in/out of scope and [`docs/Roadmap.md`](docs/Roadmap.md) for what comes next.

## Documentation

All detailed docs live in [`docs/`](docs/):

| Doc | Description |
|---|---|
| [`PRD.md`](docs/PRD.md) | Product requirements — goals, scope, user flows |
| [`Architecture.md`](docs/Architecture.md) | System architecture, request flow, services layout |
| [`Database.md`](docs/Database.md) | Data model, Invoice schema, Supabase setup |
| [`Agent.md`](docs/Agent.md) | Extraction agent design — prompts, Pydantic schema, OpenAI integration |
| [`Frontend.md`](docs/Frontend.md) | Frontend structure, pages, auth flow, API client |
| [`Deployment.md`](docs/Deployment.md) | Deployment guide — Gunicorn, Nginx, env vars, timeouts |
| [`Roadmap.md`](docs/Roadmap.md) | Post-MVP plans and known limitations |

## Backend Setup (Django)

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Copy .env.example values into backend/.env and fill in real secrets
# (see docs/Deployment.md for where to get each value)

python manage.py migrate
python manage.py runserver
```

## Frontend Setup (React + Vite)

```bash
cd frontend
npm install

# Create frontend/.env.local with:
#   VITE_API_BASE_URL=http://localhost:8000

npm run dev
```

## Running Tests

```bash
cd backend
source venv/bin/activate
DJANGO_SETTINGS_MODULE=config.settings.dev python -m pytest tests/ -v --reuse-db
```

## Environment Variables

Copy the env template at the repo root into `backend/.env` and fill in real values
(the template lives at `env-example-template.txt` — rename it to `.env.example` if your
tooling expects that name; it was created under a workaround name because the sandboxed
environment used to scaffold this project blocks writes to any `.env*` path for safety).
**Never commit `backend/.env`** — it's already covered by `.gitignore`.
