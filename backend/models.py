"""SQLModel ORM models (database tables) for Signal Desk.

Tables:
- TrackedSearch : a saved search (brand + terms + selected sources)
- AnalysisRun   : one execution of an analysis for a tracked search
- Mention       : a collected item (post/article/comment) in normalized form

A Mention carries all the normalized fields the spec asks for: source/platform,
author, text, url, published_at, topic, sentiment, engagement, plus links back
to the search and run that produced it.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TrackedSearch(SQLModel, table=True):
    __tablename__ = "tracked_searches"

    id: Optional[int] = Field(default=None, primary_key=True)
    brand: str = Field(index=True)
    terms: str = ""  # comma-separated search terms
    sources: str = ""  # comma-separated selected sources
    created_at: datetime = Field(default_factory=_utcnow)


class AnalysisRun(SQLModel, table=True):
    __tablename__ = "analysis_runs"

    id: Optional[int] = Field(default=None, primary_key=True)
    tracked_search_id: Optional[int] = Field(
        default=None, foreign_key="tracked_searches.id", index=True
    )
    brand: str = ""
    terms: str = ""
    sources: str = ""
    status: str = ""  # human-readable summary of the run
    total_mentions: int = 0
    created_at: datetime = Field(default_factory=_utcnow)


class Mention(SQLModel, table=True):
    __tablename__ = "mentions"

    id: Optional[int] = Field(default=None, primary_key=True)
    analysis_run_id: Optional[int] = Field(
        default=None, foreign_key="analysis_runs.id", index=True
    )

    # Normalized fields (shared across Reddit / Bluesky / RSS / CSV)
    source: str = Field(index=True)  # Reddit | Bluesky | RSS | CSV
    author: str = ""
    text: str = ""
    url: str = ""
    published_at: Optional[datetime] = Field(default=None, index=True)
    topic: str = Field(default="Other", index=True)
    sentiment: str = Field(default="Mixed", index=True)  # Positive|Mixed|Negative
    engagement: int = 0

    # De-duplication key: a stable identity for the item within a source.
    external_id: str = Field(default="", index=True)
    collected_at: datetime = Field(default_factory=_utcnow)
