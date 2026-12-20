import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth ----------
class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9_]+$")
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    role: Literal["player", "organizer"] = "player"

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("Password harus mengandung huruf dan angka")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(ORMModel):
    id: int
    username: str
    email: str
    role: str


# ---------- games ----------
class GameCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    participant_type: Literal["individual", "team"]
    team_size: int = Field(default=1, ge=1, le=10)
    scoring_type: Literal["win_loss", "round_score", "battle_royale_points"]
    default_best_of: int = Field(default=1, ge=1, le=7)
    points_config: dict | None = None

    @field_validator("default_best_of")
    @classmethod
    def best_of_must_be_odd(cls, v: int) -> int:
        if v % 2 == 0:
            raise ValueError("default_best_of harus ganjil")
        return v

    @field_validator("points_config")
    @classmethod
    def check_points_config(cls, v):
        if not v:                      # None atau {} dianggap tidak ada konfigurasi
            return None
        placement = v.get("placement")
        if (not isinstance(placement, list) or not placement
                or not all(isinstance(x, int) and x >= 0 for x in placement)):
            raise ValueError("points_config.placement harus list angka >= 0")
        per_kill = v.get("per_kill", 0)
        if not isinstance(per_kill, int) or per_kill < 0:
            raise ValueError("points_config.per_kill harus angka >= 0")
        return v

    @model_validator(mode="after")
    def check_team_size(self):
        if self.participant_type == "individual" and self.team_size != 1:
            raise ValueError("Game individual harus memiliki team_size 1")
        if self.participant_type == "team" and self.team_size < 2:
            raise ValueError("Game tim harus memiliki team_size minimal 2")
        return self


class GameOut(ORMModel):
    id: int
    name: str
    participant_type: str
    team_size: int
    scoring_type: str
    default_best_of: int
    points_config: dict | None = None


# ---------- tournaments ----------
class TournamentCreate(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    game_id: int = Field(gt=0)
    # sengaja str, bukan Literal: format baru cukup didaftarkan di FORMAT_REGISTRY (OCP)
    format: str = Field(min_length=1, max_length=40)
    max_participants: int = Field(ge=2, le=128)
    description: str | None = Field(default=None, max_length=2000)
    rules: str | None = Field(default=None, max_length=5000)


class TournamentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=120)
    max_participants: int | None = Field(default=None, ge=2, le=128)
    description: str | None = Field(default=None, max_length=2000)
    rules: str | None = Field(default=None, max_length=5000)


class StatusChange(BaseModel):
    status: Literal["draft", "open", "check_in", "ongoing", "finished"]


class TournamentOut(ORMModel):
    id: int
    name: str
    description: str | None = None
    rules: str | None = None
    game_id: int
    organizer_id: int
    format: str
    status: str
    max_participants: int
    created_at: datetime | None = None


class TournamentDetailOut(TournamentOut):
    game: GameOut
    participants: int

class RegistrationCreate(BaseModel):
    in_game_id: str | None = Field(default=None, max_length=50)


class RegistrationOut(ORMModel):
    id: int
    tournament_id: int
    user_id: int
    token: str
    checked_in: bool
    in_game_id: str | None = None


# ---------- matches ----------
class MatchOut(ORMModel):
    id: int
    tournament_id: int
    round_number: int
    match_number: int
    player1_id: int | None = None
    player2_id: int | None = None
    winner_id: int | None = None
    next_match_id: int | None = None
    status: str


class ResultCreate(BaseModel):
    score_p1: int = Field(ge=0, le=999)
    score_p2: int = Field(ge=0, le=999)
    evidence_url: str | None = Field(default=None, max_length=255)


class ResultOut(ORMModel):
    id: int
    match_id: int
    reported_by: int
    score_p1: int
    score_p2: int
    evidence_url: str | None = None
    verified: bool


class BattleRoyaleEntry(BaseModel):
    participant_id: int = Field(gt=0)
    placement: int = Field(ge=1, le=100)
    kills: int = Field(default=0, ge=0, le=100)


class BattleRoyaleRoundRequest(BaseModel):
    entries: list[BattleRoyaleEntry] = Field(min_length=2)


class BattleRoyaleStanding(BaseModel):
    participant_id: int
    placement: int
    kills: int
    points: int


class BattleRoyaleRoundOut(BaseModel):
    match_id: int
    standings: list[BattleRoyaleStanding]


# ---------- leaderboard, report, dashboard, audit ----------
class LeaderboardRow(BaseModel):
    rank: int
    user_id: int
    username: str
    played: int
    wins: int
    points: int


class ReportOut(BaseModel):
    report: str


class DashboardOut(BaseModel):
    users: int
    tournaments: int
    tournaments_by_status: dict[str, int]
    registrations: int
    matches_by_status: dict[str, int]


class AuditLogOut(ORMModel):
    id: int
    ip_address: str
    endpoint: str
    status_code: int
    action: str | None = None
    user_id: int | None = None
    created_at: datetime | None = None


class AuditSummaryOut(BaseModel):
    total_requests: int
    by_status: dict[int, int]
    endpoints_by_status: dict[int, list[str]]
    unique_ips: int
    

# ---------- chat ----------
class ChatCreate(BaseModel):
    content: str = Field(min_length=1, max_length=500)


class ChatMessageOut(BaseModel):
    id: int
    match_id: int
    sender_id: int
    sender_username: str
    content: str
    created_at: datetime | None = None