"""Atomic shared fixed-window limits, persisted independently of request transactions."""
import hashlib
import random
import time
from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..models.session import RateBucket

def enforce_limit(db, key: str, limit: int, seconds: int = 60):
    now = int(time.time())
    window = now // seconds * seconds
    digest = hashlib.sha256(f"{seconds}:{key}".encode()).hexdigest()
    # Use a separate session on the same bind so rate-limit commits never flush
    # or commit pending work on the caller's request transaction.
    with Session(bind=db.get_bind()) as limit_db:
        try:
            with limit_db.begin_nested():
                limit_db.add(RateBucket(key=digest, window=window, count=0))
                limit_db.flush()
        except IntegrityError:
            pass
        changed = limit_db.execute(update(RateBucket).where(RateBucket.key == digest,
            RateBucket.window == window, RateBucket.count < limit).values(count=RateBucket.count + 1)).rowcount
        if random.random() < 0.02:
            limit_db.query(RateBucket).filter(RateBucket.window < now - 86400).delete()
        limit_db.commit()
    if not changed:
        raise HTTPException(429, "Too many requests. Please try again shortly.", headers={"Retry-After": str(seconds - now % seconds)})
