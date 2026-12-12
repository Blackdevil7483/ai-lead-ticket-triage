from triage.models import Message
from triage.rules import classify
from triage.store import TicketStore


def test_queue_orders_by_priority(tmp_path):
    store = TicketStore(str(tmp_path / "t.db"))
    for i, body in enumerate([
        "Where are you based?",
        "Production is down for all users, error 500",
        "Can I get a quote for 10 seats?",
    ]):
        m = Message(id=str(i), body=body)
        store.save(m, classify(m))

    priorities = [row["priority"] for row in store.queue()]
    assert priorities == ["urgent", "medium", "low"]
    assert store.stats()["support"]["urgent"] == 1
    store.close()


def test_saving_twice_updates_instead_of_duplicating(tmp_path):
    store = TicketStore(str(tmp_path / "t.db"))
    m = Message(id="same", body="Need a demo")
    store.save(m, classify(m))
    store.save(m, classify(m))
    assert len(store.queue()) == 1
    store.close()
