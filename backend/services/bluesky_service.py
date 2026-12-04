"""Bluesky connector — public read, no credentials required.

Uses the AT Protocol AppView. Public post search is served (unauthenticated)
by api.bsky.app via app.bsky.feed.searchPosts. Only the first page is available
without credentials, which is fine for a prototype.
"""
from __future__ import annotations

import os

import httpx

from ..schemas import NormalizedMention

PUBLIC_HOST = "https://api.bsky.app"
SEARCH_PATH = "/xrpc/app.bsky.feed.searchPosts"


def _build_query(brand: str, terms: list[str]) -> str:
    # Bluesky search takes a single query string; join brand + terms loosely.
    parts = [brand.strip()] if brand.strip() else []
    parts += [t.strip() for t in terms if t.strip()]
    return " ".join(parts) or "news"


def search(brand: str, terms: list[str], limit: int = 25) -> tuple[list[NormalizedMention], str]:
    """Search public Bluesky posts. Returns (mentions, status_message)."""
    query = _build_query(brand, terms)
    params = {"q": query, "limit": min(max(limit, 1), 100)}
    try:
        with httpx.Client(timeout=20) as client:
            resp = client.get(f"{PUBLIC_HOST}{SEARCH_PATH}", params=params)
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        return [], f"Bluesky could not be reached ({type(exc).__name__})"
    except (ValueError, KeyError) as exc:
        # Malformed/unexpected JSON payload — don't crash the whole analysis.
        return [], f"Bluesky returned an unexpected response ({type(exc).__name__})"

    mentions: list[NormalizedMention] = []
    for item in data.get("posts", []):
        record = item.get("record", {}) or {}
        author = item.get("author", {}) or {}
        text = record.get("text", "") or ""
        if not text:
            continue
        uri = item.get("uri", "") or ""
        handle = author.get("handle", "") or ""
        rkey = uri.rsplit("/", 1)[-1] if uri else ""
        web_url = (
            f"https://bsky.app/profile/{handle}/post/{rkey}"
            if handle and rkey else ""
        )
        engagement = (
            int(item.get("likeCount", 0) or 0)
            + int(item.get("repostCount", 0) or 0)
            + int(item.get("replyCount", 0) or 0)
        )
        mentions.append(
            NormalizedMention(
                source="Bluesky",
                author=handle or author.get("displayName", "") or "",
                text=text,
                url=web_url,
                published_at=record.get("createdAt", "") or "",
                engagement=engagement,
                external_id=uri,
            )
        )
    return mentions, f"Bluesky search completed ({len(mentions)} results)"


def is_configured() -> bool:
    # Public read always works; credentials are optional.
    return True
