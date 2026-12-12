"""Keyword classifier. No network, no API key -- good enough for a demo and a
sane fallback when the LLM is down."""
from __future__ import annotations

import re

from .extract import extract_contact
from .models import Category, Message, Priority, TriageResult
from .replies import draft_reply

KEYWORDS: dict[Category, tuple[str, ...]] = {
    Category.COMPLAINT: (
        "refund", "unacceptable", "disappointed", "terrible", "worst", "complain",
        "charged twice", "double charged", "never again", "cancel my", "angry", "frustrated",
    ),
    Category.SUPPORT: (
        "error", "bug", "not working", "doesn't work", "can't log", "cannot log", "login",
        "password", "crash", "broken", "issue", "help with", "how do i", "500", "timeout",
    ),
    Category.SALES: (
        "pricing", "price", "quote", "demo", "trial", "plan", "seats", "licen", "purchase",
        "buy", "subscription", "enterprise", "budget", "proposal",
    ),
    Category.PARTNERSHIP: (
        "partner", "partnership", "collaborat", "integration", "affiliate", "reseller",
        "co-market", "sponsor", "joint",
    ),
}

URGENT_HINTS = ("urgent", "asap", "immediately", "production is down", "outage", "all users", "right now")
SEATS_RE = re.compile(r"(\d{2,5})\s*(?:seats|users|licen[cs]es|people)")
HIGH_HINTS = ("today", "deadline", "blocked", "can't access", "cannot access", "charged twice", "refund")


def _score(text: str) -> dict[Category, int]:
    return {cat: sum(text.count(word) for word in words) for cat, words in KEYWORDS.items()}


def _priority(text: str, category: Category) -> Priority:
    if any(h in text for h in URGENT_HINTS):
        return Priority.URGENT
    if any(h in text for h in HIGH_HINTS) or category is Category.COMPLAINT:
        return Priority.HIGH
    seats = SEATS_RE.search(text)
    if category is Category.SALES and (seats and int(seats.group(1)) >= 50 or "enterprise" in text):
        return Priority.HIGH
    if category in (Category.SALES, Category.SUPPORT):
        return Priority.MEDIUM
    return Priority.LOW


def _first_sentence(text: str, limit: int = 160) -> str:
    sentence = re.split(r"(?<=[.!?])\s+", text.strip(), maxsplit=1)[0]
    sentence = " ".join(sentence.split())
    sentence = sentence[:1].upper() + sentence[1:]
    return sentence if len(sentence) <= limit else sentence[: limit - 1].rstrip() + "…"


GREETING_RE = re.compile(
    r"^\s*(?:hi|hello|hey|dear|good (?:morning|afternoon|evening))\b[^,!.\n]{0,30}[,!.]?\s*", re.I
)


def _skip_greeting(body: str) -> str:
    return GREETING_RE.sub("", body, count=1).strip()


def classify(message: Message) -> TriageResult:
    text = f"{message.subject}\n{message.body}".lower()
    scores = _score(text)
    best, best_score = max(scores.items(), key=lambda kv: kv[1])

    if best_score == 0:
        category, confidence = Category.OTHER, 0.3
    else:
        total = sum(scores.values())
        category = best
        confidence = round(0.4 + 0.5 * best_score / total, 2)

    contact = extract_contact(message.body, message.sender)
    summary = _first_sentence(message.subject or _skip_greeting(message.body))
    need = _first_sentence(_skip_greeting(message.body))

    result = TriageResult(
        message_id=message.id,
        category=category,
        priority=_priority(text, category),
        summary=summary,
        need=need,
        contact=contact,
        confidence=confidence,
        engine="rules",
    )
    result.draft_reply = draft_reply(result)
    return result
