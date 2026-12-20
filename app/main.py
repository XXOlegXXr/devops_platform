import logging
import os
from contextlib import asynccontextmanager
from threading import Event, Thread

import anyio
import uvicorn
from fastapi import FastAPI, Response, Query
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from pydantic import TypeAdapter
from redis import Redis, RedisError
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import database_engine
from app.events import enqueue, relay
from app.models import Catalog, Item, ItemCreate, ItemRead
from app.telemetry import configure

logger = logging.getLogger("shop")
requests = Counter("shop_requests", "Completed requests", ["method", "route", "status"])
CACHE_KEY = "shop:items"
ItemList = TypeAdapter(list[ItemRead])


@asynccontextmanager
async def lifespan(api):
    engine = database_engine()
    api.state.engine = engine
    try:
        with Redis.from_url(os.environ["REDIS_URL"], socket_timeout=1, socket_connect_timeout=1) as cache:
            api.state.cache = cache
            stop = Event()
            thread = Thread(target=relay, args=(engine, stop), daemon=True)
            thread.start()
            try:
                yield
            finally:
                stop.set()
                thread.join(timeout=5)
    finally:
        engine.dispose()


app = FastAPI(lifespan=lifespan)
FastAPIInstrumentor.instrument_app(app)


@app.middleware("http")
async def observe(request, call_next):
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        path = getattr(request.scope.get("route"), "path", "unknown")
        method = request.method if request.method in {"GET", "POST", "HEAD", "OPTIONS"} else "OTHER"
        requests.labels(method, path, status).inc()


@app.get("/health")
def health():
    return {"status": "ok"}


def check_database():
    with app.state.engine.connect() as connection:
        return connection.scalar(select(Catalog.revision).where(Catalog.id == 1))


@app.get("/ready")
async def ready():
    try:
        with anyio.fail_after(2):
            revision = await anyio.to_thread.run_sync(check_database, abandon_on_cancel=True)
        if revision is not None:
            return {"status": "ready"}
    except (SQLAlchemyError, TimeoutError):
        pass
    return Response(status_code=503)


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@app.get("/items", response_model=list[ItemRead])
def items(limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    # A late cache fill can only write to the old revision.
    key = f"{CACHE_KEY}:{check_database()}:{offset}:{limit}"
    cache = app.state.cache
    try:
        cached = cache.get(key)
        if cached is not None:
            return Response(cached, media_type="application/json")
    except RedisError:
        logger.warning("Cache read failed")
    with Session(app.state.engine) as session:
        page = select(Item).order_by(Item.id).offset(offset).limit(limit)
        result = [ItemRead.model_validate(row) for row in session.scalars(page)]
    try:
        cache.setex(key, 30, ItemList.dump_json(result))
    except RedisError:
        logger.warning("Cache write failed")
    return result


@app.post("/items", response_model=ItemRead, status_code=201)
def create_item(payload: ItemCreate):
    with Session(app.state.engine) as session, session.begin():
        item = Item(**payload.model_dump())
        session.add(item)
        session.flush()
        enqueue(session, item.id)
        session.execute(update(Catalog).where(Catalog.id == 1).values(revision=Catalog.revision + 1))
        result = ItemRead.model_validate(item)
    logger.info("Created item id=%s", result.id)
    return result


if __name__ == "__main__":
    configure()
    uvicorn.run(app, host="0.0.0.0", port=8000, log_config=None)
