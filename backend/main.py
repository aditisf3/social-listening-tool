"""Signal Desk FastAPI application.

Serves the existing static frontend at "/" and exposes /api routes that
collect mentions from Reddit / Bluesky / RSS, store them in SQLite, run basic
analysis, and export CSV / report files. Falls back to demo data when no real
source data is available, so the dashboard always renders.
"""
from __future__ import annotations

import csv
import io
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, File, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, desc, select

from . import database
from .models import AnalysisRun, Mention, TrackedSearch
from .schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    MentionOut,
    NormalizedMention,
    SourceReport,
)
from .services import (
    analysis_service,
    bluesky_service,
    reddit_service,
    rss_service,
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

COMPETITORS = ["Logitech", "Razer", "Corsair", "Other"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_db()
    yield


app = FastAPI(title="Signal Desk API", version="0.2.0", lifespan=lifespan)


# --- Helpers -----------------------------------------------------------------

def _mention_to_dict(m: Mention) -> dict:
    return {
        "id": m.id,
        "source": m.source,
        "author": m.author,
        "text": m.text,
        "url": m.url,
        "published_at": m.published_at.isoformat() if m.published_at else "",
        "topic": m.topic,
        "sentiment": m.sentiment,
        "engagement": m.engagement,
    }


def _latest_run(session: Session) -> AnalysisRun | None:
    return session.exec(select(AnalysisRun).order_by(desc(AnalysisRun.id))).first()


def _stored_mentions(session: Session, run_id: int | None = None) -> list[dict]:
    stmt = select(Mention)
    if run_id is not None:
        stmt = stmt.where(Mention.analysis_run_id == run_id)
    stmt = stmt.order_by(desc(Mention.published_at))
    return [_mention_to_dict(m) for m in session.exec(stmt).all()]


def _effective_mentions(session: Session) -> tuple[list[dict], bool]:
    """Return (mentions, used_demo). Falls back to demo data when empty."""
    run = _latest_run(session)
    if run:
        rows = _stored_mentions(session, run.id)
        if rows:
            return rows, False
    return list(analysis_service.DEMO_MENTIONS), True


def _parse_iso(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


# --- API routes --------------------------------------------------------------

@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "signal-desk",
        "reddit_configured": reddit_service.is_configured(),
        "bluesky_available": bluesky_service.is_configured(),
    }


@app.post("/api/analyze", response_model=AnalyzeResponse)
def analyze(req: AnalyzeRequest, session: Session = Depends(database.get_session)) -> AnalyzeResponse:
    """Collect from the selected sources, analyze, store, and summarize."""
    sources = req.sources or ["Bluesky"]
    collected: list[NormalizedMention] = []
    reports: list[SourceReport] = []

    if "Reddit" in sources:
        items, msg = reddit_service.search(req.brand, req.terms, req.limit)
        collected += items
        reports.append(SourceReport(source="Reddit", fetched=len(items), message=msg))

    if "Bluesky" in sources:
        items, msg = bluesky_service.search(req.brand, req.terms, req.limit)
        collected += items
        reports.append(SourceReport(source="Bluesky", fetched=len(items), message=msg))

    if "RSS" in sources:
        items, msg = rss_service.fetch(req.rss_feeds, req.limit)
        collected += items
        reports.append(SourceReport(source="RSS", fetched=len(items), message=msg))

    # Enrich with topic + sentiment where the connector left defaults.
    for m in collected:
        analysis_service.enrich(m)

    used_demo = False
    if not collected:
        used_demo = True

    # Persist a run and its mentions (store real data only; demo stays in-memory).
    search_row = TrackedSearch(
        brand=req.brand, terms=",".join(req.terms), sources=",".join(sources)
    )
    session.add(search_row)
    session.commit()
    session.refresh(search_row)

    status = "; ".join(r.message for r in reports) or "No sources selected"
    if used_demo:
        status += " — showing demo data (no live results)"

    run = AnalysisRun(
        tracked_search_id=search_row.id,
        brand=req.brand,
        terms=",".join(req.terms),
        sources=",".join(sources),
        status=status,
        total_mentions=len(collected),
    )
    session.add(run)
    session.commit()
    session.refresh(run)

    for m in collected:
        session.add(
            Mention(
                analysis_run_id=run.id,
                source=m.source,
                author=m.author,
                text=m.text,
                url=m.url,
                published_at=_parse_iso(m.published_at),
                topic=m.topic,
                sentiment=m.sentiment,
                engagement=m.engagement,
                external_id=m.external_id,
            )
        )
    session.commit()

    overall = "Analysis completed" if collected else "Analysis completed (demo data)"
    return AnalyzeResponse(
        run_id=run.id,
        brand=req.brand,
        status=f"{overall}. {status}",
        source_reports=reports,
        total_mentions=len(collected),
        used_demo_data=used_demo,
    )


@app.get("/api/mentions", response_model=list[MentionOut])
def get_mentions(
    source: str | None = Query(None),
    sentiment: str | None = Query(None),
    session: Session = Depends(database.get_session),
) -> list[MentionOut]:
    mentions, _ = _effective_mentions(session)
    if source:
        mentions = [m for m in mentions if m["source"] == source]
    if sentiment:
        mentions = [m for m in mentions if m["sentiment"] == sentiment]
    return [MentionOut(**m) for m in mentions]


@app.get("/api/summary")
def get_summary(session: Session = Depends(database.get_session)) -> dict:
    mentions, used_demo = _effective_mentions(session)
    summary = analysis_service.summarize(mentions)
    summary["used_demo_data"] = used_demo
    return summary


@app.get("/api/trends")
def get_trends(session: Session = Depends(database.get_session)) -> dict:
    mentions, used_demo = _effective_mentions(session)
    return {
        "volume_by_month": analysis_service.volume_by_month(mentions),
        "used_demo_data": used_demo,
    }


@app.get("/api/competitors")
def get_competitors(session: Session = Depends(database.get_session)) -> dict:
    mentions, used_demo = _effective_mentions(session)
    counts = analysis_service.competitor_mentions(mentions, COMPETITORS)
    total = sum(c["count"] for c in counts) or 1
    for c in counts:
        c["share_pct"] = round(100 * c["count"] / total)
    return {"competitors": counts, "used_demo_data": used_demo}


@app.post("/api/upload-csv")
async def upload_csv(
    file: UploadFile = File(...),
    session: Session = Depends(database.get_session),
) -> dict:
    """Ingest a CSV of mentions. Flexible headers; unknown columns ignored.

    Recognized columns (case-insensitive): text/conversation, source, author,
    url, published_at, topic, tone/sentiment, engagement.
    """
    raw = await file.read()
    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = raw.decode("latin-1", errors="replace")

    reader = csv.DictReader(io.StringIO(decoded))
    if not reader.fieldnames:
        return {"status": "CSV had no header row", "imported": 0}

    # map lowercased header -> actual header
    cols = {h.lower().strip(): h for h in reader.fieldnames}

    def pick(row, *names, default=""):
        for n in names:
            if n in cols:
                return (row.get(cols[n]) or "").strip()
        return default

    run = AnalysisRun(brand="CSV import", sources="CSV", status="CSV upload")
    session.add(run)
    session.commit()
    session.refresh(run)

    imported = 0
    for row in reader:
        text = pick(row, "text", "conversation", "message")
        if not text:
            continue
        sentiment = pick(row, "sentiment", "tone") or analysis_service.detect_sentiment(text)
        topic = pick(row, "topic") or analysis_service.categorize_topic(text)
        try:
            engagement = int(float(pick(row, "engagement", default="0") or 0))
        except ValueError:
            engagement = 0
        session.add(
            Mention(
                analysis_run_id=run.id,
                source=pick(row, "source") or "CSV",
                author=pick(row, "author"),
                text=text,
                url=pick(row, "url", "link"),
                published_at=_parse_iso(pick(row, "published_at", "date")),
                topic=topic,
                sentiment=sentiment,
                engagement=engagement,
            )
        )
        imported += 1
    run.total_mentions = imported
    session.add(run)
    session.commit()

    return {"status": f"CSV upload completed — imported {imported} rows", "imported": imported, "run_id": run.id}


@app.get("/api/export.csv")
def export_csv(session: Session = Depends(database.get_session)) -> StreamingResponse:
    mentions, _ = _effective_mentions(session)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Conversation", "Source", "Topic", "Tone", "Engagement", "Author", "URL", "Published"])
    for m in mentions:
        writer.writerow([
            m["text"], m["source"], m["topic"], m["sentiment"],
            m["engagement"], m["author"], m["url"], m["published_at"],
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=signal-desk-conversations.csv"},
    )


@app.get("/api/export-report")
def export_report(session: Session = Depends(database.get_session)) -> StreamingResponse:
    mentions, used_demo = _effective_mentions(session)
    summary = analysis_service.summarize(mentions)
    run = _latest_run(session)
    brand = run.brand if run else "Logitech"
    line = "=" * 48
    out = [
        "Signal Desk — Social Listening Report",
        line,
        f"Brand / product: {brand}",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        f"Data: {'demo data' if used_demo else 'live/collected data'}",
        "",
        "SUMMARY",
        line,
        f"Total mentions: {summary['total_mentions']}",
        f"Positive tone: {summary['positive_pct']}%",
        f"Top conversation: {summary['top_topic']}",
        f"Independent voices: {summary['independent_voices_pct']}%",
        f"Source breakdown: " + ", ".join(f"{k} {v}" for k, v in summary["source_breakdown"].items()),
        "",
        "CONVERSATIONS",
        line,
    ]
    for i, m in enumerate(mentions, 1):
        out.append(f"{i}. [{m['source']} · {m['topic']} · {m['sentiment']} · eng {m['engagement']}]")
        out.append(f"   {m['text']}")
    out.append("")
    report = "\n".join(out)
    return StreamingResponse(
        iter([report]),
        media_type="text/plain",
        headers={"Content-Disposition": "attachment; filename=signal-desk-report.txt"},
    )


# --- Static frontend ---------------------------------------------------------

@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


# Mount the frontend directory for any other static assets it may reference.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
