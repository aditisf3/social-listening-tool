"""Pydantic request/response schemas and the shared normalized mention shape."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class NormalizedMention(BaseModel):
    """The single shared format every source connector returns.

    Matches the spec:
    {source, author, text, url, published_at, topic, sentiment, engagement}
    """

    source: str  # Reddit | Bluesky | RSS | CSV
    author: str = ""
    text: str = ""
    url: str = ""
    published_at: str = ""  # ISO 8601 string ("" if unknown)
    topic: str = "Other"
    sentiment: str = "Mixed"  # Positive | Mixed | Negative
    engagement: int = 0
    external_id: str = ""


class AnalyzeRequest(BaseModel):
    brand: str = Field(default="", description="Brand or product name")
    terms: list[str] = Field(default_factory=list, description="Search terms")
    sources: list[str] = Field(
        default_factory=list, description="e.g. ['Reddit','Bluesky','RSS']"
    )
    rss_feeds: list[str] = Field(
        default_factory=list, description="RSS feed URLs to fetch"
    )
    limit: int = Field(default=25, ge=1, le=100)


class SourceReport(BaseModel):
    source: str
    fetched: int = 0
    message: str = ""


class AnalyzeResponse(BaseModel):
    run_id: Optional[int] = None
    brand: str = ""
    status: str = ""  # overall human-readable status
    source_reports: list[SourceReport] = Field(default_factory=list)
    total_mentions: int = 0
    used_demo_data: bool = False


class MentionOut(BaseModel):
    id: Optional[int] = None
    source: str
    author: str = ""
    text: str = ""
    url: str = ""
    published_at: str = ""
    topic: str = "Other"
    sentiment: str = "Mixed"
    engagement: int = 0
