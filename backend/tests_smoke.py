"""In-process smoke tests for the Signal Desk API (no live network needed).

Run: python -m backend.tests_smoke
Uses a temporary SQLite DB so it never touches a real database.
"""
import os
import tempfile

# Use an isolated temp DB before importing the app/database.
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"

from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402
from backend import database  # noqa: E402
from backend.services import analysis_service, rss_service, reddit_service  # noqa: E402

# Ensure tables exist for the in-process test (lifespan also does this under uvicorn).
database.init_db()
client = TestClient(app)
failures = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        failures.append(name)


# 1. Health
r = client.get("/api/health")
check("health 200", r.status_code == 200)
check("health status ok", r.json().get("status") == "ok")

# 2. Reddit with missing credentials -> friendly message, no crash
items, msg = reddit_service.search("Logitech", ["mouse"], 5)
check("reddit missing creds -> empty", items == [])
check("reddit missing creds -> message", msg == "Reddit credentials not configured")

# 3. RSS with no feeds -> friendly message
items, msg = rss_service.fetch([], 5)
check("rss no feeds message", msg == "No RSS feeds added")

# 4. RSS parsing from an inline feed (no network): write a feed file and parse it
import pathlib  # noqa: E402
feed_xml = '''<?xml version="1.0"?><rss version="2.0"><channel><title>Test</title>
<item><title>Great mouse performance</title><description>The battery life is amazing</description>
<link>http://example.com/1</link><author>tester</author>
<pubDate>Mon, 10 Nov 2026 10:00:00 GMT</pubDate></item></channel></rss>'''
fp = pathlib.Path(tempfile.gettempdir()) / "sd_test_feed.xml"
fp.write_text(feed_xml)
items, msg = rss_service.fetch([fp.as_uri()], 5)
check("rss parses local feed", len(items) == 1)
check("rss normalized source", items and items[0].source == "RSS")

# 5. Sentiment + topic
check("sentiment positive", analysis_service.detect_sentiment("I love this, it's great and reliable") == "Positive")
check("sentiment negative", analysis_service.detect_sentiment("This is terrible and broken") == "Negative")
check("topic performance", analysis_service.categorize_topic("the battery and wireless speed is great") == "Performance")

# 6. analyze with Bluesky (network likely blocked here) -> demo fallback, still 200
r = client.post("/api/analyze", json={"brand": "Logitech", "terms": ["mouse"], "sources": ["Bluesky"], "limit": 3})
check("analyze 200", r.status_code == 200)
body = r.json()
check("analyze has status", "status" in body and "Analysis completed" in body["status"])

# 7. mentions / summary / trends / competitors all 200 and non-empty (demo fallback)
r = client.get("/api/mentions")
check("mentions 200", r.status_code == 200)
check("mentions non-empty", len(r.json()) > 0)

r = client.get("/api/summary")
check("summary 200", r.status_code == 200)
check("summary has total", r.json().get("total_mentions", 0) > 0)

r = client.get("/api/trends")
check("trends 200 with months", r.status_code == 200 and len(r.json().get("volume_by_month", [])) > 0)

r = client.get("/api/competitors")
check("competitors 200", r.status_code == 200 and len(r.json().get("competitors", [])) == 4)

# 8. CSV upload
csv_text = "text,source,tone,engagement\nLove the new keyboard,CSV,Positive,10\nSetup is complicated,CSV,Negative,3\n"
r = client.post("/api/upload-csv", files={"file": ("m.csv", csv_text, "text/csv")})
check("upload-csv 200", r.status_code == 200)
check("upload-csv imported 2", r.json().get("imported") == 2)

# 9. exports
r = client.get("/api/export.csv")
check("export.csv 200", r.status_code == 200 and "Conversation" in r.text)
r = client.get("/api/export-report")
check("export-report 200", r.status_code == 200 and "Signal Desk" in r.text)

# 10. frontend served at /
r = client.get("/")
check("frontend served", r.status_code == 200 and "Signal Desk" in r.text)

print()
if failures:
    print(f"{len(failures)} FAILURES: {failures}")
    raise SystemExit(1)
print("ALL SMOKE TESTS PASSED")
