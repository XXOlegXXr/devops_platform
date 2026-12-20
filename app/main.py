import logging
import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from pydantic import TypeAdapter
from redis import Redis, RedisError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.events import Publisher
from app.models import Item, ItemCreate, ItemRead
from app.telemetry import configure

logger = logging.getLogger("shop")
requests = Counter("shop_requests", "Completed requests", ["method", "route", "status"])
CACHE_KEY = "shop:items"
ItemList = TypeAdapter(list[ItemRead])


@asynccontextmanager
async def lifespan(api):
    engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
    api.state.engine = engine
    try:
        with Redis.from_url(os.environ["REDIS_URL"], socket_timeout=2) as cache:
            api.state.cache = cache
            api.state.publisher = Publisher()
            try:
                yield
            finally:
                api.state.publisher.close()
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
        requests.labels(request.method, path, status).inc()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@app.get("/items", response_model=list[ItemRead])
def items():
    cache = app.state.cache
    try:
        cached = cache.get(CACHE_KEY)
        if cached is not None:
            return Response(cached, media_type="application/json")
    except RedisError:
        logger.warning("Cache read failed")
    with Session(app.state.engine) as session:
        result = [ItemRead.model_validate(row) for row in session.scalars(select(Item).order_by(Item.id))]
    try:
        cache.setex(CACHE_KEY, 30, ItemList.dump_json(result))
    except RedisError:
        logger.warning("Cache write failed")
    return result


@app.post("/items", response_model=ItemRead, status_code=201)
def create_item(payload: ItemCreate):
    with Session(app.state.engine, expire_on_commit=False) as session:
        item = Item(**payload.model_dump())
        session.add(item)
        session.commit()
        session.refresh(item)
        result = ItemRead.model_validate(item)
    try:
        app.state.cache.delete(CACHE_KEY)
    except RedisError:
        logger.warning("Cache invalidation failed")
    app.state.publisher.created(result.id)
    logger.info("Created item id=%s", result.id)
    return result


if __name__ == "__main__":
    configure()
    uvicorn.run(app, host="0.0.0.0", port=8000, log_config=None)
