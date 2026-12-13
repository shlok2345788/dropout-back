"""MongoDB connection management."""
from __future__ import annotations

import logging

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.core.config import get_settings

log = logging.getLogger(__name__)


class Mongo:
    client = None
    db: AsyncIOMotorDatabase | None = None


mongo = Mongo()


async def connect() -> AsyncIOMotorDatabase:
    s = get_settings()
    if s.mongodb_url.startswith("memory://"):
        from mongomock_motor import AsyncMongoMockClient

        mongo.client = AsyncMongoMockClient()
        log.warning("Using IN-MEMORY MongoDB (development only, data is not persisted)")
    else:
        mongo.client = AsyncIOMotorClient(s.mongodb_url, serverSelectionTimeoutMS=5000, tz_aware=True)
        await mongo.client.admin.command("ping")
        log.info("Connected to MongoDB database '%s'", s.mongodb_database)  # never log the URL
    mongo.db = mongo.client[s.mongodb_database]
    return mongo.db


async def disconnect() -> None:
    if mongo.client is not None:
        mongo.client.close()
    mongo.client = None
    mongo.db = None


def get_db() -> AsyncIOMotorDatabase:
    if mongo.db is None:
        raise RuntimeError("Database not connected")
    return mongo.db
