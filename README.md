# Groww Review Pulse Agent

Turns public Groww Play Store reviews into a weekly one-page pulse (themes, verbatim quotes, action ideas) delivered via Google Docs and Gmail MCP.

| | |
| --- | --- |
| Product | Groww |
| Package | `com.nextbillion.groww` |
| Locale | `en_IN` |

## Docs

- [Problem statement](docs/problemstatement.md)
- [Architecture](docs/architecture.md)
- [Phase-wise plan](docs/phasewiseimpplan.md)
- [Public export ingest rules](docs/public-export.md) — **public exports only; no login scraping**
- [Docs index](docs/README.md)

## Layout

```text
docs/           design + plans
data/raw/       public review exports (gitignored if large)
data/processed/ normalized, scrubbed corpus
frontend/       weekly pulse viewer (Vite + React)
src/            orchestrator, ingest, privacy, themes, synthesize, validate, deliver
prompts/        LLM prompts (later phases)
config/         pulse.yaml
```

## Frontend

Scannable weekly pulse UI (themes, quotes, actions):

```bash
cd frontend
npm install
npm run dev
```

Open the local URL Vite prints. Sample data lives in `frontend/public/pulse.json` (mirrors `data/processed/pulse_draft.json`).

## Config

Runtime knobs live in [`config/pulse.yaml`](config/pulse.yaml). Load and validate with:

```bash
python -c "from src.config import load_pulse_config; print(load_pulse_config())"
```

Invalid `window_weeks` (not in 8–12) or `max_cluster` > 5 is rejected on load.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
pytest tests/test_phase0.py -q
```

## Ingest (operators)

Place a **public** Groww review export under `data/raw/`. See [docs/public-export.md](docs/public-export.md). Do not scrape behind store logins.

```bash
# One weekly run (Phase 6) — ingest → themes → synthesize → validate → Docs → mail
# Requires: public export in data/raw/, deliver.doc_id + email_to, MCP_AUTH_TOKEN
# Local machines: set PULSE_MCP_URL to the public Railway /mcp URL
python -m src.orchestrator --export data/raw/groww_reviews.json
# → pulse artifacts + delivery_receipt.json + run_status.json

# Dry-run (full pipeline, no live MCP writes)
python -m src.orchestrator --export data/raw/groww_reviews.json --dry-run

# Insight only (stop after validate)
python -m src.orchestrator --export data/raw/groww_reviews.json --skip-deliver

pytest tests/test_phase1.py tests/test_phase2.py tests/test_phase3.py tests/test_phase4.py tests/test_phase5.py tests/test_phase6.py -q
```

## MCP (Phase 5–6)

Docs + email go through [reimagined-spoon](https://github.com/aravind060324-dotcom/reimagined-spoon) (Streamable HTTP). Details: [docs/mcp-deliver.md](docs/mcp-deliver.md).
