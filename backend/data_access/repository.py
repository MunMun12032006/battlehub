from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Game, Match, MatchResult, Registration, Tournament, User


class TournamentRepository:
    """Satu-satunya tempat yang bicara langsung ke database (via ORM)."""

    def __init__(self, db: Session):
        self.db = db

    # generic
    def add(self, obj):
        self.db.add(obj)
        self.db.flush()
        return obj

    def commit(self) -> None:
        self.db.commit()

    # lookup
    def get_user(self, user_id: int):
        return self.db.get(User, user_id)

    def get_game(self, game_id: int):
        return self.db.get(Game, game_id)

    def get_tournament(self, tournament_id: int):
        return self.db.get(Tournament, tournament_id)

    def list_tournaments(self) -> list[Tournament]:
        return list(self.db.scalars(select(Tournament).order_by(Tournament.id.desc())).all())

    # registrations
    def count_registrations(self, tournament_id: int) -> int:
        stmt = select(func.count()).select_from(Registration).where(
            Registration.tournament_id == tournament_id)
        return self.db.scalar(stmt) or 0

    def find_registration(self, tournament_id: int, user_id: int):
        stmt = select(Registration).where(
            Registration.tournament_id == tournament_id, Registration.user_id == user_id)
        return self.db.scalars(stmt).first()

    def list_registrations(self, tournament_id: int) -> list[Registration]:
        stmt = select(Registration).where(
            Registration.tournament_id == tournament_id).order_by(Registration.id)
        return list(self.db.scalars(stmt).all())

    # matches
    def get_match(self, match_id: int):
        return self.db.get(Match, match_id)

    def find_match(self, tournament_id: int, round_number: int, match_number: int):
        stmt = select(Match).where(
            Match.tournament_id == tournament_id,
            Match.round_number == round_number,
            Match.match_number == match_number)
        return self.db.scalars(stmt).first()

    def list_matches(self, tournament_id: int) -> list[Match]:
        stmt = select(Match).where(Match.tournament_id == tournament_id).order_by(
            Match.round_number, Match.match_number)
        return list(self.db.scalars(stmt).all())

    def latest_result(self, match_id: int):
        stmt = select(MatchResult).where(MatchResult.match_id == match_id).order_by(
            MatchResult.id.desc()).limit(1)
        return self.db.scalars(stmt).first()
    
    # generic delete
    def delete(self, obj) -> None:
        self.db.delete(obj)
        self.db.flush()

    # games
    def list_games(self) -> list[Game]:
        return list(self.db.scalars(select(Game).order_by(Game.name)).all())

    def find_game_by_name(self, name: str):
        stmt = select(Game).where(func.lower(Game.name) == name.lower())
        return self.db.scalars(stmt).first()
    
    def get_registration(self, registration_id: int):
        return self.db.get(Registration, registration_id)