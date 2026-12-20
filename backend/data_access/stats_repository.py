from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Match, Registration, Tournament, User


class StatsRepository:
    """Query agregat untuk dashboard."""

    def __init__(self, db: Session):
        self.db = db

    def _count(self, model) -> int:
        return self.db.scalar(select(func.count()).select_from(model)) or 0

    def count_users(self) -> int:
        return self._count(User)

    def count_tournaments(self) -> int:
        return self._count(Tournament)

    def count_registrations(self) -> int:
        return self._count(Registration)

    def tournaments_by_status(self) -> dict[str, int]:
        rows = self.db.execute(
            select(Tournament.status, func.count()).group_by(Tournament.status)).all()
        return {status: total for status, total in rows}

    def matches_by_status(self) -> dict[str, int]:
        rows = self.db.execute(select(Match.status, func.count()).group_by(Match.status)).all()
        return {status: total for status, total in rows}