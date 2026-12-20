import json
import logging
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from kafka import KafkaConsumer
from opentelemetry import propagate, trace
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

from app.telemetry import configure

processed = Counter("shop_events_processed", "Processed item events")
last_poll = 0


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/metrics":
            self.send_response(200)
            self.send_header("Content-Type", CONTENT_TYPE_LATEST)
            self.end_headers()
            self.wfile.write(generate_latest())
        elif self.path == "/health":
            self.send_response(200 if last_poll and time.monotonic() - last_poll < 60 else 503)
            self.end_headers()
        else:
            self.send_error(404)

    def log_message(self, *args):
        pass


def process(record):
    context = propagate.extract({k: v.decode() for k, v in record.headers if v})
    with trace.get_tracer(__name__).start_as_current_span(
        "item.created", context=context, kind=trace.SpanKind.CONSUMER
    ):
        event = json.loads(record.value)
        if event["type"] != "item.created":
            raise ValueError("Unexpected event")
        logging.info("Processed item.created id=%s", event["id"])
        processed.inc()


def main():
    global last_poll
    configure()
    consumer = KafkaConsumer(
        os.environ["KAFKA_TOPIC"],
        bootstrap_servers=os.environ["KAFKA_BOOTSTRAP_SERVERS"],
        group_id=os.environ["KAFKA_GROUP"],
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    server = ThreadingHTTPServer(("0.0.0.0", 8000), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        while True:
            batches = consumer.poll(timeout_ms=1000)
            last_poll = time.monotonic()
            for records in batches.values():
                for record in records:
                    process(record)
            if batches:
                consumer.commit()
    finally:
        consumer.close()
        server.shutdown()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logging.exception("Worker stopped")
        raise SystemExit(1)
