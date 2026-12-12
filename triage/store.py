from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from .models import Message, TriageResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    message_id   TEXT PRIMARY KEY,
    received_at  TEXT,
    channel      TEXT,
    category     TEXT NOT NULL,
    priority     TEXT NOT NULL,
    summary      TEXT,
    need         TEXT,
    contact_name TEXT,
    contact_email TEXT,
    company      TEXT,
    phone        TEXT,
    draft_reply  TEXT,
    confidence   REAL,
    engine       TEXT,
    raw_body     TEXT,
    triaged_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tickets_queue ON tickets (category, priority);
"""

PRIORITY_ORDER = "CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END"


class TicketStore:
    def __init__(self, path: str = "triage.db"):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def save(self, message: Message, result: TriageResult) -> None:
        c = result.contact
        with self.conn:
            self.conn.execute(
                """INSERT OR REPLACE INTO tickets VALUES
                   (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    message.id, message.received_at, message.channel,
                    result.category.value, result.priority.value, result.summary, result.need,
                    c.name, c.email, c.company, c.phone,
                    result.draft_reply, result.confidence, result.engine, message.body,
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                ),
            )

    def queue(self, category: str | None = None, limit: int = 50) -> list[dict]:
        sql = "SELECT * FROM tickets"
        params: list = []
        if category:
            sql += " WHERE category = ?"
            params.append(category)
        sql += f" ORDER BY {PRIORITY_ORDER}, received_at LIMIT ?"
        params.append(limit)
        with closing(self.conn.execute(sql, params)) as cur:
            return [dict(row) for row in cur.fetchall()]

    def stats(self) -> dict:
        with closing(self.conn.execute(
            "SELECT category, priority, COUNT(*) AS n FROM tickets GROUP BY category, priority"
        )) as cur:
            rows = cur.fetchall()
        out: dict[str, dict[str, int]] = {}
        for row in rows:
            out.setdefault(row["category"], {})[row["priority"]] = row["n"]
        return out

    def export_json(self) -> str:
        return json.dumps(self.queue(limit=10_000), indent=2, ensure_ascii=False)

    def close(self) -> None:
        self.conn.close()
