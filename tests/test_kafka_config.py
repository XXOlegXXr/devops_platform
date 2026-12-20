import pytest

from app.kafka_config import kafka_security


def test_kafka_requires_complete_credentials(monkeypatch):
    monkeypatch.delenv("KAFKA_USERNAME", raising=False)
    monkeypatch.delenv("KAFKA_PASSWORD", raising=False)
    assert kafka_security() == {}
    monkeypatch.setenv("KAFKA_USERNAME", "shop-dev")
    with pytest.raises(KeyError):
        kafka_security()
    monkeypatch.setenv("KAFKA_PASSWORD", "test-only")
    assert kafka_security()["security_protocol"] == "SASL_SSL"
