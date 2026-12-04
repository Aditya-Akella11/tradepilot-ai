import json
import logging
from redis import Redis
from redis.exceptions import RedisError

from app.config import get_settings

logger = logging.getLogger(__name__)


class QuoteCache:
    """Optional Redis cache for today's quote (1-5 minute TTL) with safe no-op fallback."""

    def __init__(self) -> None:
        settings = get_settings()
        self.ttl = max(60, min(300, settings.quote_cache_ttl_seconds))
        self._client: Redis | None = None
        if settings.redis_url:
            try:
                self._client = Redis.from_url(
                    settings.redis_url,
                    decode_responses=True,
                    socket_connect_timeout=0.5,
                    socket_timeout=0.5,
                )
            except RedisError:
                self._client = None

    def get_quote(self, ticker: str) -> dict | None:
        if self._client is None:
            return None
        try:
            raw = self._client.get(f"tradepilot:quote:{ticker.upper()}")
            return json.loads(raw) if raw else None
        except (RedisError, json.JSONDecodeError) as exc:
            logger.debug("Redis get skipped: %s", exc)
            return None

    def set_quote(self, ticker: str, payload: dict) -> None:
        if self._client is None:
            return
        try:
            self._client.setex(
                f"tradepilot:quote:{ticker.upper()}",
                self.ttl,
                json.dumps(payload),
            )
        except RedisError as exc:
            logger.debug("Redis set skipped: %s", exc)


quote_cache = QuoteCache()
