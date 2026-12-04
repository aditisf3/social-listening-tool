# Signal Desk — Social Listening Tool

A full-stack social listening dashboard. A **FastAPI** backend collects public
mentions from **Reddit**, **Bluesky**, and **RSS** feeds (plus **CSV** upload),
stores them in **SQLite**, runs basic sentiment + topic analysis, and serves the
existing **Signal Desk** dashboard. The UI falls back to built-in demo data when
no live results or credentials are available, so it always renders.

> ⚠️ **Never commit `.env`.** It holds your credentials and is gitignored.
> `.env.example` lists the variable names only — never real secrets.

## Project structure

```
backend/
  main.py               FastAPI app, routes, CSV/report export, serves frontend
  database.py           SQLite engine/session + config (reads .env)
  models.py             SQLModel tables (tracked searches, runs, mentions)
  schemas.py            Pydantic schemas + the shared normalized mention shape
  services/
    reddit_service.py   Reddit connector (OAuth; isolated here)
    bluesky_service.py  Bluesky public-read connector (no credentials needed)
    rss_service.py      RSS/Atom feed fetch + parse (feedparser)
    analysis_service.py Sentiment, topic categorization, aggregations, demo data
  tests_smoke.py        In-process smoke tests (no network required)
frontend/
  index.html            The dashboard (unchanged design; wired to the API)
requirements.txt
.env.example
render.yaml             Render deployment (Python web service)
```

## Local setup

**1. Create and activate a virtual environment**

```bash
cd social-listening-tool
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
```

**2. Install requirements**

```bash
pip install -r requirements.txt
```

**3. Copy the env template and fill in what you have**

```bash
cp .env.example .env
```

Open `.env` and set values. Everything is optional for a first run:

- **Reddit credentials** go here:
  ```
  REDDIT_CLIENT_ID=...
  REDDIT_CLIENT_SECRET=...
  REDDIT_USER_AGENT=signal-desk/0.2 by your_reddit_username
  ```
  Create a **script** app at <https://www.reddit.com/prefs/apps> to get the id
  and secret. If these are blank, the Reddit connector is skipped with the
  message **“Reddit credentials not configured”** — it never crashes.
- **Bluesky** needs nothing — public search works without credentials.
- **Database**: `DATABASE_URL` defaults to a local `signal_desk.db` file.

**4. Run the backend**

```bash
uvicorn backend.main:app --reload
```

**5. Open the frontend**

Visit <http://127.0.0.1:8000> — the backend serves the dashboard at `/` and the
API under `/api`.

### How to add RSS feeds

The dashboard has an **RSS feeds** row under “Data sources”:

1. Paste a feed URL (e.g. `https://hnrss.org/newest`) into the RSS input and
   click **Add feed** (or press Enter). Add as many as you like.
2. Each feed appears as a removable chip; click the ✕ to remove one.
3. Make sure the **RSS feeds** source toggle is selected, then click
   **Run analysis** — the added feeds are sent with the request.
4. If a feed can’t be reached, its chip turns red and a clear message appears
   (e.g. *“RSS fetch failed for 1 feed(s)”*). With none added you’ll see
   *“No RSS feeds added”*.

The feed list is kept for the current browser session (via `sessionStorage`),
so it survives page reloads until you close the tab. Under the hood the URLs are
sent in the `rss_feeds` field of `POST /api/analyze`.

## API routes

| Method | Path                 | Purpose |
|--------|----------------------|---------|
| GET    | `/api/health`        | Health + whether Reddit is configured |
| POST   | `/api/analyze`       | Collect from selected sources, analyze, store |
| GET    | `/api/mentions`      | Stored mentions (filter by `source`/`sentiment`) |
| GET    | `/api/summary`       | Overview metrics |
| GET    | `/api/trends`        | Conversation volume by month |
| GET    | `/api/competitors`   | Competitor mention share |
| POST   | `/api/upload-csv`    | Import a CSV of mentions |
| GET    | `/api/export.csv`    | Download conversations as CSV |
| GET    | `/api/export-report` | Download a readable text report |

All sources normalize to one shape:
`{source, author, text, url, published_at, topic, sentiment, engagement}`.

## Tests

```bash
source .venv/bin/activate
python -m backend.tests_smoke
```

Covers health, Reddit-missing-credentials handling, RSS parsing, sentiment/
topic, analyze, mentions/summary/trends/competitors, CSV upload, and exports —
all without live network calls.

## Deploy to Render

`render.yaml` defines a **free-tier Python web service** that installs
`requirements.txt`, starts FastAPI with Uvicorn, serves the frontend at `/`,
exposes `/api`, and passes the `/api/health` health check.

1. Log in at <https://render.com> with GitHub.
2. **New → Blueprint**, select this repo (branch `main`), and apply.
3. (Optional) In **Environment**, add `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`,
   and `REDDIT_USER_AGENT`. Leave them unset to run with Bluesky/RSS/CSV only —
   Reddit then reports "Reddit credentials not configured" and the other
   sources keep working.
4. Render gives you a public URL. Bluesky, RSS, and CSV work with no secrets.

> **Free-tier storage is temporary.** This blueprint uses **no persistent disk**
> (disks are a paid Render feature). The SQLite database lives at
> `/tmp/signal_desk.db`, which is writable but **ephemeral**: stored mentions
> and analysis runs **reset whenever the service restarts or redeploys**. That
> is fine for a demo — just re-run an analysis to repopulate. For durable
> storage, upgrade to a plan with a persistent disk and point `DATABASE_URL`
> at a mounted path (e.g. `sqlite:////var/data/signal_desk.db`).
>
> The free tier also **sleeps after inactivity**; the first request after an
> idle period takes ~30–50s to wake the service.

## Notes on live data

The connectors call real external services, so live collection needs an
internet-connected host (local or Render). When a source returns nothing (no
network, no credentials, or no feeds), the dashboard shows the built-in demo
data and says so, rather than failing.
