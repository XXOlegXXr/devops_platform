from datetime import datetime
from unittest.mock import Mock

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from redis import RedisError

from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.events import deliver_one
from app.main import app
from app.models import Outbox


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/test.db")
    monkeypatch.setenv("REDIS_URL", "redis://localhost")
    monkeypatch.setattr("app.main.relay", Mock())
    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(app) as client:
        app.state.cache = Mock()
        app.state.cache.get.return_value = None
        yield client


def test_health_and_metrics(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert 'shop_requests_total{method="GET",route="/health",status="200"}' in client.get("/metrics").text


def test_cache_ttl(client):
    assert client.get("/items").json() == []
    app.state.cache.setex.assert_called_once_with("shop:items:0:0:100", 30, b"[]")


def test_cache_hit(client):
    app.state.cache.get.return_value = b"[]"
    assert client.get("/items").json() == []
    app.state.cache.setex.assert_not_called()


def test_cache_failure(client):
    app.state.cache.get.side_effect = RedisError
    app.state.cache.setex.side_effect = RedisError
    assert client.get("/items").json() == []


def test_create_and_list(client):
    expected = []
    for index, price in enumerate(["0.00", "99999999.99"], start=1):
        payload = {"name": "a" * 100, "price": price}
        response = client.post("/items", json=payload)
        assert response.status_code == 201
        data = response.json()
        assert datetime.fromisoformat(data["created_at"])
        assert data == dict(payload, id=index, created_at=data["created_at"])
        with Session(app.state.engine) as session:
            assert session.scalar(select(Outbox).where(Outbox.item_id == index))
        expected.append(data)
    assert client.get("/items").json() == expected
    app.state.cache.get.return_value = app.state.cache.setex.call_args.args[2]
    assert client.get("/items").json() == expected


@pytest.mark.parametrize("payload", [
    {"price": 1},
    {"name": "tea"},
    {"name": "  ", "price": 1},
    {"name": "a" * 101, "price": 1},
    {"name": "tea", "price": -1},
    {"name": "tea", "price": "0.001"},
    {"name": "tea", "price": "100000000"},
    {"name": "tea", "price": 1, "id": 10},
])
def test_invalid_item(client, payload):
    assert client.post("/items", json=payload).status_code == 422
    with Session(app.state.engine) as session:
        assert session.scalar(select(Outbox)) is None
    assert client.get("/items").json() == []


def test_retry_keeps_same_event(client, monkeypatch):
    monkeypatch.setenv("KAFKA_TOPIC", "items")
    producer = Mock()
    producer.send.return_value.get.side_effect = [TimeoutError(), None]
    assert client.post("/items", json={"name": "tea", "price": 1}).status_code == 201
    with pytest.raises(TimeoutError):
        deliver_one(app.state.engine, producer)
    assert deliver_one(app.state.engine, producer)
    assert producer.send.call_args_list[0].args == producer.send.call_args_list[1].args
    assert not deliver_one(app.state.engine, producer)
    assert len(client.get("/items").json()) == 1


def test_outbox_failure_rolls_back_item(client, monkeypatch):
    monkeypatch.setattr("app.main.enqueue", Mock(side_effect=RuntimeError))
    with pytest.raises(RuntimeError):
        client.post("/items", json={"name": "tea", "price": 1})
    assert client.get("/items").json() == []


def test_readiness(client, monkeypatch):
    assert client.get("/ready").status_code == 200
    monkeypatch.setattr("app.main.check_database", Mock(side_effect=OperationalError("", {}, None)))
    assert client.get("/ready").status_code == 503
    assert client.get("/health").status_code == 200


def test_old_cache_fill_after_post(client):
    storage = {}
    cache = app.state.cache
    cache.get.side_effect = storage.get
    client.get("/items")
    old_key, _, old_value = cache.setex.call_args.args
    client.post("/items", json={"name": "tea", "price": 1})
    storage[old_key] = old_value
    assert len(client.get("/items").json()) == 1
    assert cache.setex.call_args.args[0] != old_key
    assert client.get("/items?offset=1&limit=1").json() == []


def test_producer_and_consumer_trace(client, monkeypatch):
    from types import SimpleNamespace

    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider

    from app.events import enqueue
    from app.worker import process

    provider = TracerProvider()
    monkeypatch.setattr(trace, "get_tracer", provider.get_tracer)
    monkeypatch.setenv("KAFKA_TOPIC", "items")
    producer = Mock()
    tracer = provider.get_tracer("test")
    with tracer.start_as_current_span("request") as request:
        trace_id = request.get_span_context().trace_id
        with Session(app.state.engine) as session, session.begin():
            enqueue(session, 1)
    assert deliver_one(app.state.engine, producer)
    send = producer.send.call_args
    assert format(trace_id, "032x").encode() in dict(send.kwargs["headers"])["traceparent"]
    record = SimpleNamespace(value=send.args[1], headers=send.kwargs["headers"])
    observed = []

    def observe(*args):
        observed.append(trace.get_current_span().get_span_context().trace_id)

    monkeypatch.setattr("app.worker.logging.info", observe)
    process(record, app.state.engine)
    assert observed == [trace_id]
