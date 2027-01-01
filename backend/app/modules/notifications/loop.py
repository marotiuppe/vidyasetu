"""Hourly in-process job for overdue-fee alerts. Started from the app lifespan, like the backup
scheduler: it runs while the app is awake and each school's own switches decide what is sent."""

import asyncio
import logging

from app.modules.notifications import events

logger = logging.getLogger("app.notifications")

FIRST_CHECK_SECONDS = 120
CHECK_EVERY_SECONDS = 3600


async def scheduler() -> None:
    await asyncio.sleep(FIRST_CHECK_SECONDS)
    while True:
        try:
            await events.run_fee_due_everywhere()
        except Exception as exc:
            logger.error("fee alert check failed: %s", type(exc).__name__)
        await asyncio.sleep(CHECK_EVERY_SECONDS)
