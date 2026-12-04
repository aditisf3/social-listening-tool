# Signal Desk — Social Listening Prototype

A functional front-end prototype for a social listening dashboard. It runs
entirely in the browser on **demo data** — no backend, no API calls, no build
step. Every control works: navigation, filtering, status updates, CSV upload
recognition, and real file downloads (CSV + report).

## What's here

```
frontend/index.html   The entire app: HTML + CSS + JavaScript, self-contained
render.yaml           Render static-site deploy config
```

Plain HTML/CSS/JavaScript — no framework. The design is the original Signal
Desk prototype, unchanged: dark-blue sidebar, Overview dashboard, metric cards,
conversation-volume chart, topic bars, independent voices, and the
Conversations / Competitors / Trends / Report pages, with the same colors,
spacing, typography, and responsive behavior.

## Run it locally

It's a static site. Easiest ways to open it:

```bash
# Option 1 — open the file directly
open frontend/index.html          # macOS (or double-click it)

# Option 2 — serve it (recommended; behaves exactly like production)
cd frontend
python3 -m http.server 8000
# then visit http://localhost:8000
```

No dependencies to install.

## What works (all on demo data)

- **Sidebar navigation** and **top tabs** switch between Overview,
  Conversations, Competitors, Trends, and Report.
- **Brand** and **Search terms** fields, plus **Run analysis**, update the
  status line (brand, number of tracked terms, number of selected sources).
- **Source checkboxes** (Bluesky · RSS · CSV) filter the conversation table;
  deselecting all shows an empty-state message.
- **CSV upload** recognizes a selected `.csv` file and confirms it.
- **Download CSV** downloads the currently visible conversations as a real
  `.csv` file (`signal-desk-conversations.csv`).
- **Export report** downloads a readable summary as `signal-desk-report.txt`,
  built from the current brand, terms, sources, and conversations.

## Deploy (Render static site)

`render.yaml` is included. In Render: **New → Blueprint**, pick this repo, and
apply — it serves `frontend/`. (If you use **New → Static Site** instead, set
**Build Command** empty and **Publish Directory** to `frontend`.)

## Roadmap (next steps, not yet built)

The prototype intentionally stays on demo data until the UI is locked. Planned
next, in order:

1. Backend service (will serve `frontend/index.html` and expose data APIs)
2. Real data sources: **Reddit**, **Bluesky**, **RSS**
3. API credentials, kept out of git (via a gitignored `.env`)
4. Sentiment analysis
5. Database persistence
