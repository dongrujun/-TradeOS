# TradeOS Backend

FastAPI application for buyer discovery, customer asset management, CRM, outreach generation, email tracking and enterprise-brain configuration.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8010
```

The repository-level deployment guide is in `../docs/deployment.md`.
