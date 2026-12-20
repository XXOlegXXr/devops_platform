import logging
import os
from typing import Literal
from uuid import UUID, uuid4

from kafka import KafkaProducer
from opentelemetry import propagate, trace
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.kafka_config import kafka_security
from app.models import Outbox


class Created(BaseModel):
    type: Literal["item.created"]
    event_id: UUID
    id: int = Field(strict=True, gt=0, le=2147483647)


def enqueue(session, item_id):
    headers = {}
    propagate.inject(headers)
    session.add(Outbox(event_id=str(uuid4()), item_id=item_id, trace_headers=headers))


def deliver_one(engine, producer):
    with Session(engine) as session, session.begin():
        # Parallel app replicas must not publish the same pending row concurrently.
        row = session.scalar(
            select(Outbox).order_by(Outbox.item_id).limit(1).with_for_update(skip_locked=True)
        )
        if row is None:
            return False
        event = Created(type="item.created", id=row.item_id, event_id=row.event_id)
        context = propagate.extract(row.trace_headers)
        with trace.get_tracer(__name__).start_as_current_span(
            event.type, context=context, kind=trace.SpanKind.PRODUCER
        ):
            headers = {}
            propagate.inject(headers)
            producer.send(
                os.environ["KAFKA_TOPIC"], event.model_dump_json().encode(),
                key=row.event_id.encode(), headers=[(k, v.encode()) for k, v in headers.items()],
            ).get(timeout=10)
            session.delete(row)
    return True


def relay(engine, stop):
    producer = None
    try:
        while not stop.is_set():
            try:
                if producer is None:
                    producer = KafkaProducer(
                        bootstrap_servers=os.environ["KAFKA_BOOTSTRAP_SERVERS"],
                        **kafka_security(),
                        acks="all", retries=3, max_block_ms=5000,
                    )
                if not deliver_one(engine, producer):
                    stop.wait(0.5)
            except Exception:
                logging.exception("Outbox delivery failed, retrying")
                stop.wait(3)
    finally:
        if producer is not None:
            producer.close(timeout=5)
