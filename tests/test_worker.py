from types import SimpleNamespace
from unittest.mock import Mock

from app.events import Publisher
from app.worker import process


def test_publish_and_process(monkeypatch, caplog):
    producer = Mock()
    monkeypatch.setattr("app.events.KafkaProducer", producer)
    monkeypatch.setenv("KAFKA_TOPIC", "items")
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", "broker:9092")
    Publisher().created(42)
    send = producer.return_value.send
    send.return_value.get.assert_called_once()
    topic, value = send.call_args.args
    assert topic == "items"
    with caplog.at_level("INFO"):
        process(SimpleNamespace(value=value, **send.call_args.kwargs))
    assert "Processed item.created id=42" in caplog.text
