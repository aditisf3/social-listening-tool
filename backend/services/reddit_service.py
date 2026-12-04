"""Reddit connector (isolated here, per spec).

Uses the official Reddit OAuth API with the application-only ("client
credentials") flow — no user login. Requires:
    REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET, REDDIT_USER_AGENT

If credentials are missing, returns ([], "Reddit credentials not configured")
instead of raising, so the rest of the analysis still runs.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

import httpx

from ..schemas import NormalizedMention

TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
SEARCH_URL = "https://oauth.reddit.com/search"


def is_configured() -> bool:
    return bool(
        os.getenv("REDDIT_CLIENT_ID") and os.getenv("REDDIT_CLIENT_SECRET")
    )


def _epoch_to_iso(epoch: float | None) -> str:
    if not epoch:
        return ""
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()


def _build_query(brand: str, terms: list[str]) -> str:
    parts = [brand.strip()] if brand.strip() else []
    parts += [t.strip() for t in terms if t.strip()]
    # OR the terms together so we get any matching discussion.
    return " OR ".join(f'"{p}"' if " " in p else p for p in parts) or "news"


def search(brand: str, terms: list[str], limit: int = 25) -> tuple[list[NormalizedMention], str]:
    """Search public Reddit posts. Returns (mentions, status_message)."""
    if not is_configured():
        return [], "Reddit credentials not configured"

    client_id = os.getenv("REDDIT_CLIENT_ID", "")
    client_secret = os.getenv("REDDIT_CLIENT_SECRET", "")
    user_agent = os.getenv("REDDIT_USER_AGENT", "signal-desk/0.2")
    query = _build_query(brand, terms)

    try:
        with httpx.Client(timeout=20) as client:
            token_resp = client.post(
                TOKEN_URL,
                data={"grant_type": "client_credentials"},
                auth=(client_id, client_secret),
                headers={"User-Agent": user_agent},
            )
            token_resp.raise_for_status()
            token = token_resp.json().get("access_token")
            if not token:
                return [], "Reddit authentication failed"

            resp = client.get(
                SEARCH_URL,
                params={"q": query, "limit": min(max(limit, 1), 100), "sort": "new", "type": "link"},
                headers={"User-Agent": user_agent, "Authorization": f"Bearer {token}"},
            )
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        return [], f"Reddit request failed: {type(exc).__name__}"

    mentions: list[NormalizedMention] = []
    for child in data.get("data", {}).get("children", []):
        d = child.get("data", {})
        title = d.get("title", "") or ""
        body = d.get("selftext", "") or ""
        text = (title + "\n\n" + body).strip()
        if not text:
            continue
        permalink = d.get("permalink", "")
        mentions.append(
            NormalizedMention(
                source="Reddit",
                author=d.get("author", "") or "",
                text=text,
                url=f"https://www.reddit.com{permalink}" if permalink else "",
                published_at=_epoch_to_iso(d.get("created_utc")),
                engagement=int(d.get("score", 0) or 0) + int(d.get("num_comments", 0) or 0),
                external_id=str(d.get("id", "")),
            )
        )
    return mentions, f"Reddit search completed ({len(mentions)} results)"
