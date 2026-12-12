from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum


class Category(str, Enum):
    SALES = "sales"
    SUPPORT = "support"
    COMPLAINT = "complaint"
    PARTNERSHIP = "partnership"
    OTHER = "other"


class Priority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


@dataclass
class Message:
    id: str
    body: str
    subject: str = ""
    sender: str = ""
    channel: str = "email"
    received_at: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> "Message":
        if not data.get("body"):
            raise ValueError(f"message {data.get('id', '?')} has no body")
        return cls(
            id=str(data.get("id", "")),
            body=data["body"],
            subject=data.get("subject", ""),
            sender=data.get("sender", ""),
            channel=data.get("channel", "email"),
            received_at=data.get("received_at", ""),
        )


@dataclass
class Contact:
    name: str | None = None
    email: str | None = None
    company: str | None = None
    phone: str | None = None


@dataclass
class TriageResult:
    message_id: str
    category: Category
    priority: Priority
    summary: str
    need: str
    contact: Contact = field(default_factory=Contact)
    draft_reply: str = ""
    confidence: float = 0.0
    engine: str = "rules"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["category"] = self.category.value
        data["priority"] = self.priority.value
        return data

    @classmethod
    def from_dict(cls, data: dict, message_id: str, engine: str) -> "TriageResult":
        """Build a result from untrusted (LLM) output. Raises ValueError on bad shape."""
        try:
            category = Category(str(data["category"]).lower())
            priority = Priority(str(data["priority"]).lower())
        except (KeyError, ValueError) as exc:
            raise ValueError(f"invalid category/priority: {exc}") from exc

        contact_raw = data.get("contact") or {}
        if not isinstance(contact_raw, dict):
            raise ValueError("contact must be an object")
        contact = Contact(**{k: (contact_raw.get(k) or None) for k in ("name", "email", "company", "phone")})

        summary = str(data.get("summary", "")).strip()
        if not summary:
            raise ValueError("summary is empty")

        try:
            confidence = float(data.get("confidence", 0.0))
        except (TypeError, ValueError):
            confidence = 0.0

        return cls(
            message_id=message_id,
            category=category,
            priority=priority,
            summary=summary,
            need=str(data.get("need", "")).strip(),
            contact=contact,
            draft_reply=str(data.get("draft_reply", "")).strip(),
            confidence=max(0.0, min(confidence, 1.0)),
            engine=engine,
        )
