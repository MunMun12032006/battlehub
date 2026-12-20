from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from business_logic.exceptions import (
    DuplicateRegistrationError, InvalidInputError, InvalidStatusTransitionError,
    NotFoundError, PermissionDeniedError, RegistrationClosedError,
    ResultAlreadyVerifiedError, TournamentFullError, BusinessRuleError,
)
from business_logic.notifier import ConsoleNotifier, InMemoryNotifier
from business_logic.tournament_service import TournamentService
from data_access.repository import TournamentRepository
from database import Base
from models import Game, User


@pytest.fixture
def env():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_fk(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()

    organizer = User(username="org", email="org@mail.com", password_hash="x", role="organizer")
    players = [User(username=f"p{i}", email=f"p{i}@mail.com", password_hash="x") for i in range(1, 5)]
    game = Game(name="Street Fighter", participant_type="individual", team_size=1,
                scoring_type="win_loss")
    db.add_all([organizer, game, *players])
    db.commit()

    notifier = InMemoryNotifier()
    repo = TournamentRepository(db)
    yield SimpleNamespace(svc=TournamentService(repo, notifier), repo=repo, notifier=notifier,
                          organizer=organizer, players=players, game=game)
    db.close()


def create(env, max_participants=8):
    return env.svc.create_tournament(env.organizer.id, env.game.id, "Cup Test",
                                     "single_elimination", max_participants)


def open_tournament(env, n_players, max_participants=8):
    t = create(env, max_participants)
    env.svc.change_status(t.id, env.organizer.id, "open")
    for p in env.players[:n_players]:
        env.svc.register(t.id, p.id)
    return t


# ---------- create / status ----------
def test_create_rejects_short_name(env):
    with pytest.raises(InvalidInputError):
        env.svc.create_tournament(env.organizer.id, env.game.id, "ab", "single_elimination", 8)


def test_player_cannot_create_tournament(env):
    with pytest.raises(PermissionDeniedError):
        env.svc.create_tournament(env.players[0].id, env.game.id, "Cup Test", "single_elimination", 8)


def test_invalid_status_transition(env):
    t = create(env)
    with pytest.raises(InvalidStatusTransitionError):
        env.svc.change_status(t.id, env.organizer.id, "finished")


# ---------- register ----------
def test_register_requires_open_status(env):
    t = create(env)
    with pytest.raises(RegistrationClosedError):
        env.svc.register(t.id, env.players[0].id)


def test_register_unknown_tournament(env):
    with pytest.raises(NotFoundError):
        env.svc.register(999, env.players[0].id)


def test_duplicate_registration_rejected(env):
    t = open_tournament(env, 1)
    with pytest.raises(DuplicateRegistrationError):
        env.svc.register(t.id, env.players[0].id)


def test_tournament_full_rejected(env):
    with pytest.raises(TournamentFullError):
        open_tournament(env, 3, max_participants=2)


# ---------- start / bracket ----------
def test_start_needs_two_players(env):
    t = open_tournament(env, 1)
    with pytest.raises(BusinessRuleError):
        env.svc.start_tournament(t.id, env.organizer.id)


def test_start_creates_bracket(env):
    t = open_tournament(env, 4)
    env.svc.start_tournament(t.id, env.organizer.id)
    assert t.status == "ongoing"
    assert len(env.repo.list_matches(t.id)) == 3


def test_bye_advances_automatically(env):
    t = open_tournament(env, 3)
    env.svc.start_tournament(t.id, env.organizer.id)
    m1 = env.repo.find_match(t.id, 1, 1)
    final = env.repo.find_match(t.id, 2, 1)
    assert m1.status == "verified" and m1.winner_id == env.players[0].id
    assert final.player1_id == env.players[0].id


# ---------- report / verify ----------
def started(env):
    t = open_tournament(env, 4)
    env.svc.start_tournament(t.id, env.organizer.id)
    return t, env.repo.find_match(t.id, 1, 1)


def test_winner_advances_to_next_round(env):
    t, m1 = started(env)
    env.svc.report_result(m1.id, m1.player1_id, 3, 1)
    env.svc.verify_result(m1.id, env.organizer.id)
    final = env.repo.find_match(t.id, 2, 1)
    assert m1.status == "verified"
    assert m1.winner_id == m1.player1_id
    assert final.player1_id == m1.player1_id


def test_cannot_report_after_verified(env):
    _, m1 = started(env)
    env.svc.report_result(m1.id, m1.player1_id, 3, 1)
    env.svc.verify_result(m1.id, env.organizer.id)
    with pytest.raises(ResultAlreadyVerifiedError):
        env.svc.report_result(m1.id, m1.player1_id, 0, 5)


def test_non_participant_cannot_report(env):
    _, m1 = started(env)
    with pytest.raises(PermissionDeniedError):
        env.svc.report_result(m1.id, env.players[3].id, 3, 1)


def test_tie_rejected_on_report(env):
    _, m1 = started(env)
    with pytest.raises(InvalidInputError):
        env.svc.report_result(m1.id, m1.player1_id, 2, 2)


def test_only_organizer_can_verify(env):
    _, m1 = started(env)
    env.svc.report_result(m1.id, m1.player1_id, 3, 1)
    with pytest.raises(PermissionDeniedError):
        env.svc.verify_result(m1.id, env.players[0].id)


def test_verify_without_report_rejected(env):
    _, m1 = started(env)
    with pytest.raises(BusinessRuleError):
        env.svc.verify_result(m1.id, env.organizer.id)


# ---------- DIP: notifier bisa diganti ----------
def test_in_memory_notifier_receives_messages(env):
    open_tournament(env, 2)
    assert len(env.notifier.sent) == 2


def test_notifier_can_be_swapped_without_changing_service(env, capsys):
    svc = TournamentService(env.repo, ConsoleNotifier())
    t = svc.create_tournament(env.organizer.id, env.game.id, "Cup Dua", "round_robin", 4)
    svc.change_status(t.id, env.organizer.id, "open")
    svc.register(t.id, env.players[0].id)
    assert "Pendaftaran" in capsys.readouterr().out