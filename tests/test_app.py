from datetime import datetime
from unittest.mock import Mock

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from redis import RedisError

from app.main import CACHE_KEY, app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/test.db")
    monkeypatch.setenv("REDIS_URL", "redis://localhost")
    monkeypatch.setattr("app.main.Publisher", Mock())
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
    app.state.cache.setex.assert_called_once_with(CACHE_KEY, 30, b"[]")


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
        app.state.publisher.created.assert_called_with(index)
        app.state.cache.delete.assert_called_with(CACHE_KEY)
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
    app.state.publisher.created.assert_not_called()
    assert client.get("/items").json() == []
