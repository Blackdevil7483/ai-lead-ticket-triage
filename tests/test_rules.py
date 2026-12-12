import json
from pathlib import Path

import pytest

from triage.extract import extract_contact
from triage.models import Category, Message, Priority
from triage.rules import classify

EXAMPLES = Path(__file__).parent.parent / "examples" / "input.json"


def msg(body, subject="", sender=""):
    return Message(id="t", body=body, subject=subject, sender=sender)


@pytest.mark.parametrize(
    "body, expected",
    [
        ("Could you send a quote for 20 seats and book a demo?", Category.SALES),
        ("I get an error every time I try to login.", Category.SUPPORT),
        ("I was charged twice and I want a refund. Really disappointed.", Category.COMPLAINT),
        ("We'd like to explore an integration partnership.", Category.PARTNERSHIP),
        ("Where is your company based?", Category.OTHER),
    ],
)
def test_category(body, expected):
    assert classify(msg(body)).category is expected


def test_outage_is_urgent():
    result = classify(msg("Production is down for all users, error 500 everywhere"))
    assert result.priority is Priority.URGENT


def test_complaint_is_at_least_high():
    result = classify(msg("This is unacceptable, I want a refund."))
    assert result.priority in (Priority.HIGH, Priority.URGENT)


def test_contact_from_sender_header():
    c = extract_contact("Hi, quick question", "Laura Becker <laura@nordwind-logistics.de>")
    assert c.name == "Laura Becker"
    assert c.email == "laura@nordwind-logistics.de"
    assert c.company == "Nordwind Logistics"


def test_free_mail_domain_is_not_a_company():
    c = extract_contact("hello", "someone@gmail.com")
    assert c.company is None


def test_name_from_signature_and_phone():
    body = "Our app keeps crashing.\n\nThanks,\nJoon Kim\n+49 40 1234 5678"
    c = extract_contact(body)
    assert c.name == "Joon Kim"
    assert c.phone == "+49 40 1234 5678"


def test_draft_reply_uses_first_name():
    result = classify(msg("Need pricing please", sender="Priya Nair <priya@stackmint.com>"))
    assert result.draft_reply.startswith("Hi Priya,")


def test_example_file_runs_end_to_end():
    messages = [Message.from_dict(m) for m in json.loads(EXAMPLES.read_text())]
    results = [classify(m) for m in messages]
    assert len(results) == len(messages)
    assert all(r.summary for r in results)


def test_large_deal_is_high_priority():
    assert classify(msg("We need a quote for 120 seats")).priority is Priority.HIGH
    assert classify(msg("We need a quote for 5 seats")).priority is Priority.MEDIUM
