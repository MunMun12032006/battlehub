import pytest

from audit_log.log_entry import LogEntry
from audit_log.memory_tracker import MemoryLogTracker


@pytest.fixture
def tracker():
    t = MemoryLogTracker()
    t.record_log(LogEntry("10.0.0.1", "/api/tournaments", 200))
    t.record_log(LogEntry("10.0.0.2", "/api/tournaments/99", 404))
    t.record_log(LogEntry("10.0.0.1", "/api/matches", 500))
    t.record_log(LogEntry("10.0.0.3", "/api/matches", 200))
    return t


def test_logentry_is_immutable():
    entry = LogEntry("10.0.0.1", "/x", 200)
    with pytest.raises(AttributeError):
        entry.status_code = 500


def test_total_requests(tracker):
    assert tracker.get_total_requests() == 4


def test_frequency_by_status(tracker):
    freq = tracker.get_frequency_by_status()
    assert freq[200] == 2
    assert freq[404] == 1
    assert freq[500] == 1


def test_endpoints_by_status(tracker):
    eps = tracker.get_endpoints_by_status()
    assert eps[200] == ["/api/tournaments", "/api/matches"]
    assert eps[404] == ["/api/tournaments/99"]


def test_unique_ip_count(tracker):
    assert tracker.get_unique_ip_count() == 3


def test_history_order(tracker):
    history = tracker.get_history()
    assert history[0].endpoint == "/api/tournaments"
    assert history[-1].ip_address == "10.0.0.3"


def test_invalid_status_code_rejected():
    t = MemoryLogTracker()
    with pytest.raises(ValueError):
        t.record_log(LogEntry("10.0.0.1", "/x", "200"))