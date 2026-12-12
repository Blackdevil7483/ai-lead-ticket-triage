from __future__ import annotations

import logging

from . import rules
from .config import Settings
from .llm import LLMClient, LLMError
from .models import Message, TriageResult

log = logging.getLogger(__name__)


class Triager:
    """Runs the LLM when configured, falls back to the keyword rules otherwise."""

    def __init__(self, settings: Settings, use_llm: bool | None = None):
        self.settings = settings
        want_llm = settings.llm_enabled if use_llm is None else use_llm
        self.llm = LLMClient(settings) if want_llm else None

    @property
    def mode(self) -> str:
        return f"llm ({self.settings.model})" if self.llm else "rules (offline)"

    def run(self, message: Message) -> TriageResult:
        if self.llm:
            try:
                return self.llm.triage(message)
            except LLMError as exc:
                log.warning("message %s: LLM failed (%s), using rules", message.id, exc)
        return rules.classify(message)
