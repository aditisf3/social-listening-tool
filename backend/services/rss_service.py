"""RSS connector. Fetches and parses user-provided RSS/Atom feed URLs.

Extracts title, summary, author, publication date, URL, and source, then
normalizes into the shared mention format. Uses feedparser (standard Python
RSS/Atom parser).
"""
from __future__ import annotations

from calendar import timegm
from datetime import datetime, timezone

import feedparser

from ..schemas import NormalizedMention


def _struct_to_iso(struct_time) -> str:
    if not struct_time:
        return ""
    try:
        return datetime.fromtimestamp(timegm(struct_time), tz=timezone.utc).isoformat()
    except (ValueError, OverflowError, TypeError):
        return ""


def _clean(text: str) -> str:
    """Strip HTML tags crudely from a summary."""
    import re

    return re.sub(r"<[^>]+>", "", text or "").strip()


def fetch(feed_urls: list[str], limit_per_feed: int = 25) -> tuple[list[NormalizedMention], str]:
    """Fetch and parse the given RSS feed URLs. Returns (mentions, message)."""
    urls = [u.strip() for u in feed_urls if u and u.strip()]
    if not urls:
        return [], "No RSS feeds added"

    mentions: list[NormalizedMention] = []
    errors = 0
    for url in urls:
        try:
            parsed = feedparser.parse(url)
        except Exception:  # feedparser is defensive, but be safe
            errors += 1
            continue
        if getattr(parsed, "bozo", False) and not parsed.entries:
            errors += 1
            continue
        feed_title = (parsed.feed or {}).get("title", "") if hasattr(parsed, "feed") else ""
        for entry in parsed.entries[:limit_per_feed]:
            title = entry.get("title", "") or ""
            summary = _clean(entry.get("summary", "") or entry.get("description", ""))
            text = (title + "\n\n" + summary).strip() if summary else title
            if not text:
                continue
            published = _struct_to_iso(
                entry.get("published_parsed") or entry.get("updated_parsed")
            )
            mentions.append(
                NormalizedMention(
                    source="RSS",
                    author=entry.get("author", "") or feed_title or "",
                    text=text,
                    url=entry.get("link", "") or "",
                    published_at=published,
                    engagement=0,  # RSS has no native engagement signal
                    external_id=entry.get("id", "") or entry.get("link", "") or "",
                )
            )

    if not mentions and errors:
        return [], f"RSS fetch failed for {errors} feed(s)"
    return mentions, f"RSS fetch completed ({len(mentions)} items from {len(urls)} feed(s))"
