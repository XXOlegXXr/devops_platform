"""Run explicitly with pytest integration/ on a Docker host."""
import json
import os
import secrets
import subprocess
import time

import httpx
import pytest


def wait_for(check, timeout=75):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(1)
    pytest.fail("Timed out waiting for " + str(check))


@pytest.fixture(scope="module")
def compose():
    project = "shoptest" + secrets.token_hex(5)
    env = dict(os.environ, POSTGRES_PASSWORD=secrets.token_hex(16) + "@/:%#",
               SHOP_IMAGE=f"shop-app:{project}", APP_PORT="0", WORKER_PORT="0",
               OTEL_EXPORTER_OTLP_ENDPOINT="")
    command = ["docker", "compose", "-p", project, "-f", "docker-compose.yml"]
    if os.getenv("WSL_BUILD"):
        command.extend(["-f", "compose.wsl.yaml"])

    def run(*args):
        return subprocess.check_output([*command, *args], env=env, text=True, timeout=300).strip()

    try:
        run("up", "--build", "--wait", "--wait-timeout", "120")
        yield run
    except Exception:
        print(run("logs", "--tail=10", "worker"))
        raise
    finally:
        # Only this randomly named test project owns these volumes.
        run("down", "--volumes", "--remove-orphans")


def test_failure_recovery(compose):
    def sql(query):
        return compose("exec", "-T", "postgres", "psql", "-U", "shop", "-Atc", query)

    def publish(value):
        compose("exec", "-T", "app", "python", "-c",
                "from kafka import KafkaProducer; import sys; "
                "p=KafkaProducer(bootstrap_servers='kafka:9092'); "
                "p.send('item.created',sys.argv[1].encode()).get(15)", value)

    for service in ("app", "worker"):
        assert compose("exec", "-T", service, "id", "-u") == "10001"
    assert sql("select version_num from alembic_version") == "0002"
    api = "http://" + compose("port", "app", "8000")
    worker = "http://" + compose("port", "worker", "8000")
    with httpx.Client(base_url=api, timeout=10, trust_env=False) as client:
        assert client.get("/ready").status_code == 200
        assert client.get("/items").json() == []
        assert int(compose("exec", "-T", "redis", "redis-cli", "TTL", "shop:items:0:0:100")) > 0
        compose("stop", "kafka", "redis")
        incoming = secrets.token_hex(16)
        response = client.post(
            "/items", json={"name": "Keyboard", "price": "49.99"},
            headers={"traceparent": f"00-{incoming}-1234567812345678-01"},
        )
        assert response.status_code == 201
        assert client.get("/items").json() == [response.json()]
        assert client.get("/ready").status_code == 200
        event_id = sql("select event_id from outbox")
        assert event_id
        trace_id = sql("select trace_headers->>'traceparent' from outbox").split("-")[1]
        assert trace_id == incoming
        compose("start", "redis", "kafka")
        assert client.get("/items").json() == [response.json()]
        wait_for(lambda: sql("select event_id from processed_events") == event_id)
        assert sql("select count(*) from outbox") == "0"
        assert trace_id in compose("logs", "worker")
        publish("bad json")
        publish(json.dumps({"type": "item.created", "event_id": event_id, "id": 1}))
        assert client.post("/items", json={"name": "Mouse", "price": 0}).status_code == 201
        wait_for(lambda: sql("select count(*) from processed_events") == "2")
        wait_for(lambda: "shop_events_processed_total 2.0" in client.get(worker + "/metrics").text, 10)
        metrics = client.get(worker + "/metrics").text
        assert "shop_events_rejected_total 1.0" in metrics
        assert "shop_events_processed_total 2.0" in metrics
        compose("stop", "postgres")
        assert client.get("/ready").status_code == 503
        assert client.get("/health").status_code == 200
        compose("start", "postgres")
        wait_for(lambda: client.get("/ready").status_code == 200)
