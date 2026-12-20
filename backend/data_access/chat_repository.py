from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import ChatMessage


class ChatRepository:
    def __init__(self, db: Session):
        self.db = db

    def add(self, message: ChatMessage) -> ChatMessage:
        self.db.add(message)
        self.db.flush()
        return message

    def commit(self) -> None:
        self.db.commit()

    def list_for_match(self, match_id: int, limit: int) -> list[ChatMessage]:
        stmt = (select(ChatMessage).where(ChatMessage.match_id == match_id)
                .order_by(ChatMessage.id.desc()).limit(limit))
        rows = list(self.db.scalars(stmt).all())
        rows.reverse()                                   # urut lama ke baru
        return rows

    def count_recent_by_sender(self, sender_id: int, seconds: int) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=seconds)
        stmt = select(func.count()).select_from(ChatMessage).where(
            ChatMessage.sender_id == sender_id, ChatMessage.created_at >= cutoff)
        return self.db.scalar(stmt) or 0