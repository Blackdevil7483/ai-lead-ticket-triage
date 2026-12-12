"""The LLM path is tested against a fake endpoint, so CI never needs an API key."""
import json

import pytest

from triage import llm as llm_module
from triage.config import Settings
from triage.llm import LLMClient, LLMError
from triage.models import Category, Message, Priority, TriageResult
from triage.pipeline import Triager

SETTINGS = Settings(api_base="http://fake", api_key="x", model="fake-model", db_path=":memory:")
MESSAGE = Message(id="m1", subject="Pricing", body="Hi, I'd like a quote. Thanks,\nAna Silva", sender="ana@acme.io")

GOOD = {
    "category": "sales",
    "priority": "medium",
    "summary": "Asks for a quote.",
    "need": "Send pricing.",
    "contact": {"name": "Ana Silva", "email": None, "company": None, "phone": None},
    "draft_reply": "Hi Ana, ...",
    "confidence": 0.92,
}


def fake_chat(*replies):
    queue = list(replies)

    def _chat(self, messages):
        return queue.pop(0)

    return _chat


def test_valid_json(monkeypatch):
    monkeypatch.setattr(LLMClient, "_chat", fake_chat(json.dumps(GOOD)))
    result = LLMClient(SETTINGS).triage(MESSAGE)
    assert result.category is Category.SALES
    assert result.priority is Priority.MEDIUM
    # email was null in the model output, regex fallback fills it in
    assert result.contact.email == "ana@acme.io"


def test_code_fenced_json_is_accepted(monkeypatch):
    monkeypatch.setattr(LLMClient, "_chat", fake_chat("```json\n" + json.dumps(GOOD) + "\n```"))
    assert LLMClient(SETTINGS).triage(MESSAGE).summary == "Asks for a quote."


def test_bad_output_gets_one_retry(monkeypatch):
    bad = dict(GOOD, category="billing")
    monkeypatch.setattr(LLMClient, "_chat", fake_chat(json.dumps(bad), json.dumps(GOOD)))
    assert LLMClient(SETTINGS).triage(MESSAGE).category is Category.SALES


def test_gives_up_after_two_bad_answers(monkeypatch):
    monkeypatch.setattr(LLMClient, "_chat", fake_chat("not json", "still not json"))
    with pytest.raises(LLMError):
        LLMClient(SETTINGS).triage(MESSAGE)


def test_pipeline_falls_back_to_rules(monkeypatch):
    def boom(self, message):
        raise LLMError("down")

    monkeypatch.setattr(LLMClient, "triage", boom)
    result = Triager(SETTINGS).run(MESSAGE)
    assert result.engine == "rules"


def test_confidence_is_clamped():
    result = TriageResult.from_dict(dict(GOOD, confidence=7), "m1", engine="x")
    assert result.confidence == 1.0


def test_missing_summary_is_rejected():
    with pytest.raises(ValueError):
        TriageResult.from_dict(dict(GOOD, summary=""), "m1", engine="x")
