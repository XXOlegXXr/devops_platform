from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select

from app.models import Base, ProcessedEvent
from app.worker import process, rejected

VALID = b'{"type":"item.created","id":1,"event_id":"c646cc29-4cea-4dd9-bb24-92e28bc58fd0"}'


def record(value, headers=()):
    return SimpleNamespace(value=value, headers=headers, topic="items", partition=0, offset=42)


@pytest.mark.parametrize("value, headers", [
    (b"broken", []), (None, []), (b"{}", []),
    (VALID.replace(b"created", b"other"), []),
    (VALID.replace(b'"id":1,', b""), []),
    (VALID, [("traceparent", b"\xff")]),
])
def test_reject_invalid_record(value, headers, caplog):
    before = rejected._value.get()
    process(record(value, headers), None)
    assert rejected._value.get() == before + 1
    assert "items/0/42" in caplog.text


def test_durable_deduplication(caplog):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with caplog.at_level("INFO"):
        process(record(VALID), engine)
        process(record(VALID), engine)
    with engine.connect() as connection:
        assert connection.scalars(select(ProcessedEvent.item_id)).all() == [1]
    assert caplog.text.count("Processed item.created") == 1
