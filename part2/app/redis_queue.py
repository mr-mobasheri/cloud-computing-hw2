from __future__ import annotations

import os

import redis

from app.queue import _validated


class RedisQueue:
    def __init__(
        self,
        host: str | None = None,
        port: int | None = None,
        db: int | None = None,
        password: str | None = None,
        key: str = "lab:queue",
    ) -> None:
        self.key = key
        self.client = redis.Redis(
            host=host or os.environ.get("REDIS_HOST", "db"),
            port=port if port is not None else int(os.environ.get("REDIS_PORT", "6379")),
            db=db if db is not None else int(os.environ.get("REDIS_DB", "0")),
            password=password if password is not None else os.environ.get("REDIS_PASSWORD"),
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )

    def join(self, name: str) -> int:
        cleaned = _validated(name)
        return int(self.client.rpush(self.key, cleaned))

    def take(self) -> str:
        item = self.client.lpop(self.key)
        if item is None:
            raise LookupError("queue is empty")
        return str(item)

    def length(self) -> int:
        return int(self.client.llen(self.key))
