from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import redis.asyncio as aioredis
import json
import logging
import asyncio
from datetime import datetime, timezone

from app.core.config import settings
from app.core.security import verify_token
from app.core.database import AsyncSessionLocal
from app.models.user import User

logger = logging.getLogger(__name__)
router = APIRouter()


async def get_user_from_token(token: str) -> dict | None:
    try:
        payload = verify_token(token)
        return payload
    except Exception:
        return None


@router.websocket("/ws/dashboard/{branch_id}")
async def websocket_dashboard(
    websocket: WebSocket,
    branch_id: str,
    token: str = Query(...),
):
    payload = await get_user_from_token(token)
    if not payload:
        await websocket.close(code=4001, reason="Unauthorized")
        return

    user_id = payload.get("sub")
    user_role = payload.get("role")

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if not user or not user.is_active:
            await websocket.close(code=4003, reason="Forbidden")
            return

    await websocket.accept()
    logger.info(f"WebSocket connected: user={user_id}, branch={branch_id}")

    redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    pubsub = redis_client.pubsub()
    channel = f"branch:{branch_id}:updates"
    alert_channel = f"branch:{branch_id}:alerts"

    try:
        await pubsub.subscribe(channel, alert_channel)

        await websocket.send_json({
            "type": "connected",
            "branch_id": branch_id,
            "message": "WebSocket connected to live data feed",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

        ping_task = asyncio.create_task(_send_pings(websocket))

        async for message in pubsub.listen():
            if message["type"] == "message":
                try:
                    data = json.loads(message["data"])
                    await websocket.send_json(data)
                except json.JSONDecodeError:
                    pass
                except WebSocketDisconnect:
                    break

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: user={user_id}, branch={branch_id}")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        ping_task.cancel()
        await pubsub.unsubscribe(channel, alert_channel)
        await pubsub.close()
        await redis_client.close()
        logger.info(f"WebSocket cleanup complete for user={user_id}")


async def _send_pings(websocket: WebSocket):
    while True:
        try:
            await asyncio.sleep(30)
            await websocket.send_json({
                "type": "ping",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
        except Exception:
            break
