import json
import os
from datetime import datetime, timezone
from uuid import uuid4

import redis.asyncio as redis
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="service1-producer")

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
REDIS_CHANNEL = os.getenv("REDIS_CHANNEL", "demo.events")


class PublishRequest(BaseModel):
    message: str
    source: str = "service1"


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/publish")
async def publish(payload: PublishRequest) -> dict[str, str | int]:
    event = {
        "message_id": str(uuid4()),
        "message": payload.message,
        "source": payload.source,
        "published_at": datetime.now(timezone.utc).isoformat(),
    }

    client = redis.from_url(REDIS_URL, decode_responses=True)
    try:
        subscribers = await client.publish(REDIS_CHANNEL, json.dumps(event))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to publish event: {exc}") from exc
    finally:
        await client.aclose()

    return {
        "status": "published",
        "message_id": event["message_id"],
        "subscriber_count": subscribers,
    }
