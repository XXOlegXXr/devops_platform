import logging
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from kafka import KafkaConsumer
from opentelemetry import propagate, trace
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.database import database_engine
from app.events import Created
from app.kafka_config import kafka_security
from app.models import ProcessedEvent
from app.telemetry import configure

processed = Counter("shop_events_processed", "Processed item events")
rejected = Counter("shop_events_rejected", "Malformed events discarded")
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


def process(record, engine):
    try:
        event = Created.model_validate_json(record.value)
        headers = {k: v.decode() for k, v in record.headers if k in ("traceparent", "tracestate") and v}
        context = propagate.extract(headers)
    except (ValueError, TypeError):
        # Permanent rejection: count and log coordinates, never log the payload.
        rejected.inc()
        logging.warning("Rejected invalid event %s/%s/%s", record.topic, record.partition, record.offset)
        return

    with trace.get_tracer(__name__).start_as_current_span(
        event.type, context=context, kind=trace.SpanKind.CONSUMER
    ):
        statement = insert(ProcessedEvent).values(event_id=str(event.event_id), item_id=event.id)
        with engine.begin() as connection:
            inserted = connection.scalar(
                statement.on_conflict_do_nothing(index_elements=["event_id"])
                .returning(ProcessedEvent.event_id)
            )
        if inserted is not None:
            logging.info("Processed item.created id=%s event_id=%s", event.id, event.event_id)
            processed.inc()


def main():
    global last_poll
    configure()
    engine = database_engine()
    consumer = KafkaConsumer(
        os.environ["KAFKA_TOPIC"],
        bootstrap_servers=os.environ["KAFKA_BOOTSTRAP_SERVERS"],
        **kafka_security(),
        group_id=os.environ["KAFKA_GROUP"],
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    server = ThreadingHTTPServer(("0.0.0.0", 8000), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        while True:
            batches = consumer.poll(timeout_ms=1000, max_records=1)
            last_poll = time.monotonic()
            # Poll one record so commit never advances past an unhandled record.
            for partition, records in batches.items():
                record = records[0]
                try:
                    process(record, engine)
                except SQLAlchemyError:
                    logging.exception("Database unavailable, retrying event")
                    consumer.seek(partition, record.offset)
                    time.sleep(2)
                else:
                    consumer.commit()
    finally:
        consumer.close()
        server.shutdown()
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logging.exception("Worker stopped")
        raise SystemExit(1)
