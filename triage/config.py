from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: str | Path = ".env") -> None:
    """Tiny .env reader so we don't need python-dotenv. Existing env vars win."""
    path = Path(path)
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    api_base: str
    api_key: str
    model: str
    db_path: str
    timeout: float = 30.0

    @property
    def llm_enabled(self) -> bool:
        return bool(self.api_base and self.model)

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            api_base=os.getenv("TRIAGE_API_BASE", ""),
            api_key=os.getenv("TRIAGE_API_KEY", ""),
            model=os.getenv("TRIAGE_MODEL", ""),
            db_path=os.getenv("TRIAGE_DB", "triage.db"),
            timeout=float(os.getenv("TRIAGE_TIMEOUT", "30")),
        )
