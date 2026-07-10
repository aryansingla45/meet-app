# Meet FastAPI backend

## Setup

```bash
cd backend
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -e ".[dev]"
```

Uses the root `.env` (`DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, OAuth keys, …).

## Run API

```bash
uvicorn app.main:app --reload --port 3001
```

## Run worker

```bash
arq app.workers.sync.WorkerSettings
```

## Migrate / seed

```bash
alembic upgrade head
python scripts/seed.py
```

## Tests

```bash
pytest
```
