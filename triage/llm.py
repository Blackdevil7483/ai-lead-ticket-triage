"""Minimal client for any OpenAI-compatible chat endpoint (Groq, Gemini's
OpenAI endpoint, OpenRouter, a local Ollama, ...). Uses only the stdlib."""
from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from .config import Settings
from .extract import extract_contact
from .models import Message, TriageResult

log = logging.getLogger(__name__)

PROMPT_PATH = Path(__file__).parent / "prompts" / "system.txt"


class LLMError(RuntimeError):
    pass


def _strip_fences(text: str) -> str:
    # some models wrap JSON in ```json ... ``` even when asked not to
    match = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    return match.group(1) if match else text


class LLMClient:
    def __init__(self, settings: Settings):
        if not settings.api_base:
            raise LLMError("TRIAGE_API_BASE is not set")
        self.settings = settings
        self.system_prompt = PROMPT_PATH.read_text(encoding="utf-8")

    def _chat(self, messages: list[dict]) -> str:
        payload = {
            "model": self.settings.model,
            "messages": messages,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }
        req = urllib.request.Request(
            self.settings.api_base.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.settings.api_key}",
            },
        )
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=self.settings.timeout) as resp:
                    body = json.load(resp)
                return body["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as exc:
                # 429 / 5xx are worth a retry, anything else is our fault
                if exc.code != 429 and exc.code < 500:
                    raise LLMError(f"HTTP {exc.code}: {exc.read()[:200]!r}") from exc
                wait = 2 ** attempt
                log.warning("LLM returned %s, retrying in %ss", exc.code, wait)
                time.sleep(wait)
            except (urllib.error.URLError, TimeoutError) as exc:
                log.warning("LLM request failed (%s), retrying", exc)
                time.sleep(2 ** attempt)
        raise LLMError("LLM unavailable after 3 attempts")

    def triage(self, message: Message) -> TriageResult:
        user = json.dumps(
            {"subject": message.subject, "sender": message.sender, "body": message.body},
            ensure_ascii=False,
        )
        convo = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": user},
        ]

        last_error = ""
        for _ in range(2):
            raw = self._chat(convo)
            try:
                data = json.loads(_strip_fences(raw))
                result = TriageResult.from_dict(data, message.id, engine=f"llm:{self.settings.model}")
                break
            except (json.JSONDecodeError, ValueError) as exc:
                last_error = str(exc)
                log.info("invalid model output (%s), asking for a fix", exc)
                convo += [
                    {"role": "assistant", "content": raw},
                    {"role": "user", "content": f"That was not valid: {exc}. Reply with the corrected JSON only."},
                ]
        else:
            raise LLMError(f"model kept returning invalid JSON: {last_error}")

        # The model sometimes drops fields that are sitting right there in the text.
        fallback = extract_contact(message.body, message.sender)
        for field_name in ("name", "email", "company", "phone"):
            if not getattr(result.contact, field_name):
                setattr(result.contact, field_name, getattr(fallback, field_name))
        return result
