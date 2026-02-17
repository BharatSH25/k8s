import logging
import os
from contextlib import asynccontextmanager
import asyncio
import json

from fastapi import FastAPI
import redis.asyncio as redis

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("service3-consumer")

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
REDIS_CHANNEL = os.getenv("REDIS_CHANNEL", "demo.events")


async def _wait_for_redis(retries: int = 20, delay_seconds: int = 2) -> redis.Redis:
    last_error: Exception | None = None
    for _ in range(retries):
        try:
            client = redis.from_url(REDIS_URL, decode_responses=True)
            await client.ping()
            return client
        except Exception as exc:
            last_error = exc
            await asyncio.sleep(delay_seconds)
    raise RuntimeError(f"Redis connection failed after retries: {last_error}")


async def _consume_loop(app: FastAPI) -> None:
    redis_client: redis.Redis = app.state.redis
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(REDIS_CHANNEL)
    logger.info("[service3] subscribed channel=%s", REDIS_CHANNEL)

    try:
        while True:
            msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if not msg:
                await asyncio.sleep(0.1)
                continue
            payload = json.loads(msg["data"])
            logger.info(
                "[service3] received message_id=%s source=%s message=%s",
                payload.get("message_id"),
                payload.get("source"),
                payload.get("message"),
            )
    except asyncio.CancelledError:
        logger.info("[service3] consume loop stopped")
    finally:
        await pubsub.unsubscribe(REDIS_CHANNEL)
        await pubsub.aclose()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = await _wait_for_redis()
    app.state.consumer_task = asyncio.create_task(_consume_loop(app))
    try:
        yield
    finally:
        app.state.consumer_task.cancel()
        await app.state.consumer_task
        await app.state.redis.aclose()


app = FastAPI(title="service3-consumer", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
