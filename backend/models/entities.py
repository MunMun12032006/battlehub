import uuid

from sqlalchemy import (
    JSON, Boolean, DateTime, ForeignKey, Integer, String, Text,
    UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    email: Mapped[str] = mapped_column(String(120), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="player")  # player/organizer/admin
    created_at = mapped_column(DateTime(timezone=True), server_default=func.now())


class Game(Base):
    __tablename__ = "games"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    participant_type: Mapped[str] = mapped_column(String(20))   # individual/team
    team_size: Mapped[int] = mapped_column(Integer, default=1)
    scoring_type: Mapped[str] = mapped_column(String(30))       # win_loss/round_score/battle_royale_points
    default_best_of: Mapped[int] = mapped_column(Integer, default=1)
    points_config = mapped_column(JSON, nullable=True)

    tournaments = relationship("Tournament", back_populates="game")


class Tournament(Base):
    __tablename__ = "tournaments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    rules: Mapped[str | None] = mapped_column(Text, nullable=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id"))
    organizer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    format: Mapped[str] = mapped_column(String(40))             # single_elimination/battle_royale_points
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft/open/check_in/ongoing/finished
    max_participants: Mapped[int] = mapped_column(Integer, default=8)
    start_at = mapped_column(DateTime(timezone=True), nullable=True)
    created_at = mapped_column(DateTime(timezone=True), server_default=func.now())

    game = relationship("Game", back_populates="tournaments")
    organizer = relationship("User")
    registrations = relationship("Registration", back_populates="tournament", cascade="all, delete-orphan")
    matches = relationship("Match", back_populates="tournament", cascade="all, delete-orphan")


class Registration(Base):
    __tablename__ = "registrations"
    __table_args__ = (UniqueConstraint("tournament_id", "user_id", name="uq_registration"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    token: Mapped[str] = mapped_column(String(36), unique=True, default=lambda: str(uuid.uuid4()))
    checked_in: Mapped[bool] = mapped_column(Boolean, default=False)
    in_game_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at = mapped_column(DateTime(timezone=True), server_default=func.now())

    tournament = relationship("Tournament", back_populates="registrations")
    user = relationship("User")


class Match(Base):
    __tablename__ = "matches"

    id: Mapped[int] = mapped_column(primary_key=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournaments.id"))
    round_number: Mapped[int] = mapped_column(Integer)
    match_number: Mapped[int] = mapped_column(Integer)
    player1_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    player2_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    winner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    next_match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending/reported/verified

    tournament = relationship("Tournament", back_populates="matches")
    results = relationship("MatchResult", back_populates="match", cascade="all, delete-orphan")
    messages = relationship("ChatMessage", back_populates="match", cascade="all, delete-orphan")


class MatchResult(Base):
    __tablename__ = "match_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"))
    reported_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    score_p1: Mapped[int] = mapped_column(Integer, default=0)
    score_p2: Mapped[int] = mapped_column(Integer, default=0)
    details = mapped_column(JSON, nullable=True)               # placement/kill untuk battle royale
    evidence_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at = mapped_column(DateTime(timezone=True), server_default=func.now())

    match = relationship("Match", back_populates="results")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"))
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    content: Mapped[str] = mapped_column(String(500))
    created_at = mapped_column(DateTime(timezone=True), server_default=func.now())

    match = relationship("Match", back_populates="messages")
    sender = relationship("User")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    ip_address: Mapped[str] = mapped_column(String(45))
    endpoint: Mapped[str] = mapped_column(String(255))
    status_code: Mapped[int] = mapped_column(Integer)
    action: Mapped[str | None] = mapped_column(String(100), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at = mapped_column(DateTime(timezone=True), server_default=func.now())