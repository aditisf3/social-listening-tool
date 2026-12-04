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

from unittest.mock import patch  # noqa: E402

import httpx  # noqa: E402

from backend.main import app  # noqa: E402
from backend import database  # noqa: E402
from backend.services import (  # noqa: E402
    analysis_service,
    bluesky_service,
    reddit_service,
    rss_service,
)


# --- Test doubles for Bluesky HTTP (keeps tests hermetic: no real network) ---

class _FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class _FakeClient:
    """Stands in for httpx.Client; returns a canned Bluesky search payload."""

    payload = {
        "posts": [
            {
                "uri": "at://did:plc:test/app.bsky.feed.post/abc",
                "author": {"handle": "tester.bsky.social", "displayName": "Tester"},
                "record": {
                    "text": "Love the Logitech mouse battery performance",
                    "createdAt": "2026-11-01T00:00:00Z",
                },
                "likeCount": 5,
                "repostCount": 2,
                "replyCount": 1,
            }
        ]
    }

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def get(self, *a, **k):
        return _FakeResp(self.payload)


class _FailingClient(_FakeClient):
    """Simulates a Bluesky request that cannot be reached."""

    def get(self, *a, **k):
        raise httpx.ConnectError("simulated network failure")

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

# 5b. Bluesky connector: success path (mocked HTTP — no real network)
with patch.object(httpx, "Client", _FakeClient):
    bsky_items, bsky_msg = bluesky_service.search("Logitech", ["mouse"], 3)
check("bluesky parses mocked response", len(bsky_items) == 1)
check("bluesky normalized source", bsky_items and bsky_items[0].source == "Bluesky")
check("bluesky engagement summed", bsky_items and bsky_items[0].engagement == 8)
check("bluesky success message", "Bluesky search completed" in bsky_msg)

# 5c. Bluesky connector: network failure is handled gracefully (no crash)
with patch.object(httpx, "Client", _FailingClient):
    fail_items, fail_msg = bluesky_service.search("Logitech", ["mouse"], 3)
check("bluesky failure -> empty", fail_items == [])
check("bluesky failure -> friendly message", "could not be reached" in fail_msg)

# 6. analyze via Bluesky with mocked HTTP -> stores live mentions, 200 (deterministic)
with patch.object(httpx, "Client", _FakeClient):
    r = client.post(
        "/api/analyze",
        json={"brand": "Logitech", "terms": ["mouse"], "sources": ["Bluesky"], "limit": 3},
    )
check("analyze 200", r.status_code == 200)
body = r.json()
check("analyze has status", "status" in body and "Analysis completed" in body["status"])
check("analyze stored live (not demo)", body.get("used_demo_data") is False and body.get("total_mentions") == 1)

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
