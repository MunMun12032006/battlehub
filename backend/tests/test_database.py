import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from audit_log.log_entry import LogEntry
from audit_log.memory_tracker import MemoryLogTracker
from business_logic.audit_service import AuditService
from data_access.audit_repository import AuditLogRepository
from database import Base
from models import Game, Registration, Tournament, User


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_fk(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def seed(db):
    user = User(username="org1", email="org1@mail.com", password_hash="x", role="organizer")
    game = Game(name="Mobile Legends", participant_type="team", team_size=5, scoring_type="win_loss")
    db.add_all([user, game])
    db.commit()
    return user, game


def test_create_and_read(db):
    user, game = seed(db)
    t = Tournament(name="Cup 1", game_id=game.id, organizer_id=user.id, format="single_elimination")
    db.add(t)
    db.commit()
    found = db.get(Tournament, t.id)
    assert found.name == "Cup 1"
    assert found.game.name == "Mobile Legends"


def test_update_and_delete(db):
    user, game = seed(db)
    t = Tournament(name="Cup 1", game_id=game.id, organizer_id=user.id, format="single_elimination")
    db.add(t)
    db.commit()
    t.status = "open"
    db.commit()
    assert db.get(Tournament, t.id).status == "open"
    db.delete(t)
    db.commit()
    assert db.get(Tournament, t.id) is None


def test_not_found_returns_none(db):
    assert db.get(Tournament, 999) is None


def test_foreign_key_violation(db):
    user, _ = seed(db)
    db.add(Tournament(name="Bad", game_id=999, organizer_id=user.id, format="single_elimination"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_duplicate_registration_rejected(db):
    user, game = seed(db)
    t = Tournament(name="Cup 1", game_id=game.id, organizer_id=user.id, format="single_elimination")
    db.add(t)
    db.commit()
    db.add(Registration(tournament_id=t.id, user_id=user.id))
    db.commit()
    db.add(Registration(tournament_id=t.id, user_id=user.id))
    with pytest.raises(IntegrityError):
        db.commit()


def test_audit_saved_to_database(db):
    repo = AuditLogRepository(db)
    repo.save(LogEntry("10.0.0.1", "/api/tournaments", 200), action="LIST_TOURNAMENTS")
    rows = repo.list_recent()
    assert len(rows) == 1
    assert rows[0].status_code == 200


def test_audit_service_writes_memory_and_db(db):
    tracker = MemoryLogTracker()
    service = AuditService(tracker, AuditLogRepository(db))
    service.record("10.0.0.1", "/api/matches", 200)
    service.record("10.0.0.2", "/api/matches/9", 404)
    assert service.summary()["total_requests"] == 2
    assert service.summary()["unique_ips"] == 2
    assert len(service.history()) == 2