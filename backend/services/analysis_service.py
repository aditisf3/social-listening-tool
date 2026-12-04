"""Lightweight analysis: sentiment, topic categorization, and aggregations.

Deliberately dependency-free (no ML model download) so it runs anywhere. The
sentiment and topic classifiers are simple keyword/lexicon heuristics — enough
for a prototype and easy to swap for a real model later.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime

from ..schemas import NormalizedMention

# --- Sentiment ---------------------------------------------------------------

_POSITIVE = {
    "love", "great", "excellent", "amazing", "awesome", "good", "better",
    "best", "comfortable", "reliable", "solid", "polished", "smooth", "fast",
    "responsive", "recommend", "happy", "impressed", "quality", "nice", "quiet",
    "consistent", "wonderful", "perfect", "favorite", "favourite", "enjoy",
}
_NEGATIVE = {
    "bad", "terrible", "awful", "hate", "slow", "broken", "buggy", "annoying",
    "disappointed", "disappointing", "poor", "worse", "worst", "complicated",
    "difficult", "expensive", "overpriced", "problem", "issue", "fails",
    "failed", "wish", "lacking", "frustrating", "clunky", "uncomfortable",
}


def detect_sentiment(text: str) -> str:
    """Return 'Positive', 'Negative', or 'Mixed' for a piece of text."""
    if not text:
        return "Mixed"
    words = {w.strip(".,!?;:'\"()").lower() for w in text.split()}
    pos = len(words & _POSITIVE)
    neg = len(words & _NEGATIVE)
    if pos > neg:
        return "Positive"
    if neg > pos:
        return "Negative"
    return "Mixed"


# --- Topics ------------------------------------------------------------------

TOPICS = ["Performance", "Comfort & design", "Price & value", "Software & setup", "Other"]

_TOPIC_KEYWORDS = {
    "Performance": {
        "performance", "fast", "speed", "responsive", "battery", "latency",
        "wireless", "lag", "fps", "powerful", "reliable", "consistent",
    },
    "Comfort & design": {
        "comfort", "comfortable", "design", "ergonomic", "build", "feel",
        "weight", "quiet", "keys", "look", "material", "grip",
    },
    "Price & value": {
        "price", "value", "cost", "expensive", "cheap", "affordable", "worth",
        "deal", "budget", "money", "overpriced",
    },
    "Software & setup": {
        "software", "setup", "install", "driver", "app", "configure", "profile",
        "onboarding", "update", "firmware", "settings",
    },
}


def categorize_topic(text: str) -> str:
    """Assign a topic by keyword overlap; fall back to 'Other'."""
    if not text:
        return "Other"
    words = {w.strip(".,!?;:'\"()").lower() for w in text.split()}
    best_topic, best_score = "Other", 0
    for topic, kws in _TOPIC_KEYWORDS.items():
        score = len(words & kws)
        if score > best_score:
            best_topic, best_score = topic, score
    return best_topic


def enrich(m: NormalizedMention) -> NormalizedMention:
    """Fill topic/sentiment if a connector left them blank/default."""
    if not m.topic or m.topic == "Other":
        m.topic = categorize_topic(m.text)
    if not m.sentiment:
        m.sentiment = detect_sentiment(m.text)
    return m


# --- Aggregations ------------------------------------------------------------

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _parse_dt(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def summarize(mentions: list[dict]) -> dict:
    """Compute the Overview metrics from a list of mention dicts."""
    total = len(mentions)
    if total == 0:
        return {
            "total_mentions": 0,
            "positive_pct": 0,
            "top_topic": "—",
            "independent_voices_pct": 0,
            "source_breakdown": {},
            "sentiment_breakdown": {"Positive": 0, "Mixed": 0, "Negative": 0},
        }
    sentiments = Counter(m.get("sentiment", "Mixed") for m in mentions)
    topics = Counter(m.get("topic", "Other") for m in mentions)
    sources = Counter(m.get("source", "Unknown") for m in mentions)
    positive_pct = round(100 * sentiments.get("Positive", 0) / total)
    # "Independent voices" = share from social sources (Reddit/Bluesky) vs. news/CSV.
    independent = sum(
        1 for m in mentions if m.get("source") in ("Reddit", "Bluesky")
    )
    independent_pct = round(100 * independent / total)
    top_topic = topics.most_common(1)[0][0]
    return {
        "total_mentions": total,
        "positive_pct": positive_pct,
        "top_topic": top_topic,
        "independent_voices_pct": independent_pct,
        "source_breakdown": dict(sources),
        "sentiment_breakdown": {
            "Positive": sentiments.get("Positive", 0),
            "Mixed": sentiments.get("Mixed", 0),
            "Negative": sentiments.get("Negative", 0),
        },
    }


def volume_by_month(mentions: list[dict]) -> list[dict]:
    """Conversation volume grouped by calendar month (chronological)."""
    counts: Counter = Counter()
    for m in mentions:
        dt = _parse_dt(m.get("published_at", ""))
        if dt:
            counts[(dt.year, dt.month)] += 1
    if not counts:
        return []
    ordered = sorted(counts.items())
    return [
        {"month": f"{_MONTHS[mo - 1]} {yr}", "count": c}
        for (yr, mo), c in ordered
    ]


def competitor_mentions(mentions: list[dict], competitors: list[str]) -> list[dict]:
    """Count how often each competitor name appears across mention text."""
    result = []
    for name in competitors:
        needle = name.lower()
        count = sum(1 for m in mentions if needle in m.get("text", "").lower())
        result.append({"name": name, "count": count})
    return result


# --- Demo data (fallback) ----------------------------------------------------

DEMO_MENTIONS: list[dict] = [
    {"source": "Bluesky", "author": "jordan.m", "text": "The wireless response on the new mouse is noticeably better. Battery life is the part I keep coming back to.", "url": "", "published_at": "2026-11-02T10:00:00+00:00", "topic": "Performance", "sentiment": "Positive", "engagement": 216},
    {"source": "RSS", "author": "Riley S.", "text": "Great hardware, but the setup experience still takes too many steps for a first-time user.", "url": "", "published_at": "2026-10-20T10:00:00+00:00", "topic": "Software & setup", "sentiment": "Mixed", "engagement": 59},
    {"source": "Bluesky", "author": "casey", "text": "Logitech continues to be one of the most comfortable options for long gaming sessions.", "url": "", "published_at": "2026-09-15T10:00:00+00:00", "topic": "Comfort & design", "sentiment": "Positive", "engagement": 143},
    {"source": "RSS", "author": "TechDaily", "text": "The price is higher than some competitors, but the product feels more polished out of the box.", "url": "", "published_at": "2026-08-11T10:00:00+00:00", "topic": "Price & value", "sentiment": "Mixed", "engagement": 88},
    {"source": "Bluesky", "author": "sam", "text": "I switched from Razer because the battery performance was more consistent on Logitech.", "url": "", "published_at": "2026-07-19T10:00:00+00:00", "topic": "Performance", "sentiment": "Positive", "engagement": 121},
    {"source": "CSV", "author": "survey", "text": "The hardware is great; I just wish the software made device profiles easier to find.", "url": "", "published_at": "2026-06-30T10:00:00+00:00", "topic": "Software & setup", "sentiment": "Negative", "engagement": 74},
    {"source": "CSV", "author": "survey", "text": "The new keyboard feels solid and the keys are quieter than expected.", "url": "", "published_at": "2026-10-05T10:00:00+00:00", "topic": "Comfort & design", "sentiment": "Positive", "engagement": 102},
    {"source": "Bluesky", "author": "alex", "text": "Razer has more customization, but Logitech feels like the safer everyday choice.", "url": "", "published_at": "2026-11-10T10:00:00+00:00", "topic": "Price & value", "sentiment": "Positive", "engagement": 96},
]
