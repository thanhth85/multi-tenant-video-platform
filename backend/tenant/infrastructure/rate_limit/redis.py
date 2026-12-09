"""Ephemeral rate limit only; PostgreSQL remains the source of truth."""
from fastapi import HTTPException
from backend.shared.config import settings

_redis=None

def rate_limit(tenant_id,subject,action,limit=60):
    global _redis
    if not settings.REDIS_URL:return
    from redis import Redis, RedisError
    try:
        if _redis is None:_redis=Redis.from_url(settings.REDIS_URL,socket_timeout=1)
        from time import time
        key=f'rl:{tenant_id}:{subject}:{action}:{int(time()//60)}'
        with _redis.pipeline() as pipe:
            pipe.incr(key);pipe.expire(key,120);count,_=pipe.execute()
        if count>limit:raise HTTPException(429,'Rate limit exceeded')
    except RedisError as exc:raise HTTPException(503,'Rate limiter unavailable') from exc
