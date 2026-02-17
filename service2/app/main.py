import logging
import os
from contextlib import asynccontextmanager
import asyncio
import json
from typing import Any

import asyncpg
import redis.asyncio as redis
from fastapi import FastAPI, Query

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("service2-consumer")

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
REDIS_CHANNEL = os.getenv("REDIS_CHANNEL", "demo.events")
POSTGRES_DSN = os.getenv("POSTGRES_DSN", "postgresql://app_user:app_pass@postgres:5432/app_db")


async def _wait_for_postgres(retries: int = 20, delay_seconds: int = 2) -> asyncpg.Pool:
    last_error: Exception | None = None
    for _ in range(retries):
        try:
            return await asyncpg.create_pool(dsn=POSTGRES_DSN, min_size=1, max_size=5)
        except Exception as exc:
            last_error = exc
            await asyncio.sleep(delay_seconds)
    raise RuntimeError(f"PostgreSQL connection failed after retries: {last_error}")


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


async def _ensure_table(pool: asyncpg.Pool) -> None:
    query = """
    CREATE TABLE IF NOT EXISTS consumed_messages (
      id BIGSERIAL PRIMARY KEY,
      message_id TEXT UNIQUE NOT NULL,
      source TEXT NOT NULL,
      message TEXT NOT NULL,
      published_at TIMESTAMPTZ NOT NULL,
      received_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    """
    async with pool.acquire() as conn:
        await conn.execute(query)


async def _consume_loop(app: FastAPI) -> None:
    redis_client: redis.Redis = app.state.redis
    pool: asyncpg.Pool = app.state.pg_pool
    pubsub = redis_client.pubsub()
    await pubsub.subscribe(REDIS_CHANNEL)
    logger.info("[service2] subscribed channel=%s", REDIS_CHANNEL)

    try:
        while True:
            msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if not msg:
                await asyncio.sleep(0.1)
                continue

            payload = json.loads(msg["data"])
            logger.info(
                "[service2] received message_id=%s source=%s message=%s",
                payload.get("message_id"),
                payload.get("source"),
                payload.get("message"),
            )

            async with pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO consumed_messages (message_id, source, message, published_at)
                    VALUES ($1, $2, $3, $4::timestamptz)
                    ON CONFLICT (message_id) DO NOTHING
                    """,
                    payload.get("message_id", ""),
                    payload.get("source", "unknown"),
                    payload.get("message", ""),
                    payload.get("published_at"),
                )
    except asyncio.CancelledError:
        logger.info("[service2] consume loop stopped")
    finally:
        await pubsub.unsubscribe(REDIS_CHANNEL)
        await pubsub.aclose()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.pg_pool = await _wait_for_postgres()
    await _ensure_table(app.state.pg_pool)
    app.state.redis = await _wait_for_redis()
    app.state.consumer_task = asyncio.create_task(_consume_loop(app))
    try:
        yield
    finally:
        app.state.consumer_task.cancel()
        await app.state.consumer_task
        await app.state.redis.aclose()
        await app.state.pg_pool.close()


app = FastAPI(title="service2-consumer", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/messages")
async def list_messages(limit: int = Query(default=20, ge=1, le=100)) -> dict[str, list[dict[str, Any]]]:
    query = """
    SELECT message_id, source, message, published_at, received_at
    FROM consumed_messages
    ORDER BY id DESC
    LIMIT $1
    """
    async with app.state.pg_pool.acquire() as conn:
        rows = await conn.fetch(query, limit)
    return {"items": [dict(row) for row in rows]}
