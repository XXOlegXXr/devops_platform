import json
import os

from kafka import KafkaProducer
from opentelemetry import propagate, trace


class Publisher:
    def __init__(self):
        self.topic = os.environ["KAFKA_TOPIC"]
        self.client = KafkaProducer(
            bootstrap_servers=os.environ["KAFKA_BOOTSTRAP_SERVERS"],
            acks="all", retries=3, max_block_ms=5000,
        )

    def created(self, item_id):
        tracer = trace.get_tracer(__name__)
        with tracer.start_as_current_span("item.created", kind=trace.SpanKind.PRODUCER):
            headers = {}
            propagate.inject(headers)
            self.client.send(
                self.topic,
                json.dumps({"type": "item.created", "id": item_id}).encode(),
                headers=[(k, v.encode()) for k, v in headers.items()],
            ).get(timeout=10)

    def close(self):
        self.client.close(timeout=5)
