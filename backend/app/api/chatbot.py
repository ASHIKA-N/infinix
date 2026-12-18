from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.dependencies import get_db, student
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.services.chatbot_service import answer

router = APIRouter(prefix="/api/chatbot", tags=["Trayline Assistant"])
buckets = defaultdict(deque)
guard = Lock()


class Message(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    message: str = Field(min_length=1, max_length=500)


@router.post("/message")
def message(data: Message, user=Depends(student), db=Depends(get_db)):
    cfg = get_settings()
    if not cfg.chatbot_enabled:
        raise AppError("Assistant is disabled", 503)
    t = monotonic()
    with guard:
        if len(buckets) > 1000:
            for uid in list(buckets):
                if buckets[uid][-1] <= t - 60:
                    del buckets[uid]
        bucket = buckets[user.id]
        while bucket and bucket[0] <= t - 60:
            bucket.popleft()
        if len(bucket) >= cfg.chatbot_per_minute:
            raise AppError("Too many messages. Try again in a minute.", 429)
        bucket.append(t)
    return answer(db, user.id, data.message, cfg)
