import json

import pytest

from business_logic.exceptions import ServiceUnavailableError
from retry_fallback.caller import ResilientCaller
from retry_fallback.errors import PermanentServiceError, TransientServiceError
from retry_fallback.event_log import IEventLogger, InMemoryEventLogger, JsonFileLogger
from retry_fallback.policy import RetryPolicy


class Flaky:
    """Gagal sebanyak `failures` kali, lalu berhasil."""

    def __init__(self, failures, error=TransientServiceError):
        self.failures = failures
        self.error = error
        self.calls = 0

    def __call__(self):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error(f"gagal ke-{self.calls}")
        return "OK"


def make_caller(policy=None):
    log = InMemoryEventLogger()
    sleeps = []
    caller = ResilientCaller("test_service", log, policy or RetryPolicy(), sleep=sleeps.append)
    return caller, log, sleeps


def statuses(log):
    return [r["status"] for r in log.records]


# ================= 4 SKENARIO WAJIB =================
def test_scenario_1_success_on_first_attempt():
    caller, log, sleeps = make_caller()
    outcome = caller.call(Flaky(0))
    assert (outcome.value, outcome.attempts, outcome.used_fallback) == ("OK", 1, False)
    assert sleeps == []
    assert statuses(log) == ["success"]


def test_scenario_2_temporary_failure_then_success():
    caller, log, sleeps = make_caller()
    outcome = caller.call(Flaky(2))
    assert outcome.value == "OK" and outcome.attempts == 3 and not outcome.used_fallback
    assert sleeps == [0.5, 1.0]                              # jeda bertambah bertahap
    assert statuses(log) == ["failed", "failed", "success"]


def test_scenario_3_all_retries_exhausted():
    caller, log, sleeps = make_caller()
    service = Flaky(99)
    with pytest.raises(ServiceUnavailableError):
        caller.call(service)
    assert service.calls == 4                                # 1 percobaan awal + 3 retry
    assert sleeps == [0.5, 1.0, 2.0]                         # tidak ada jeda setelah percobaan terakhir
    assert [r["attempt"] for r in log.records] == [1, 2, 3, 4]
    assert all(r["fallback_activated"] is False for r in log.records)


def test_scenario_4_fallback_provides_result():
    caller, log, sleeps = make_caller()
    service = Flaky(99)
    outcome = caller.call(service, fallback=lambda: "CADANGAN")
    assert outcome.value == "CADANGAN" and outcome.used_fallback and outcome.attempts == 4
    assert service.calls == 4
    last = log.records[-1]
    assert last["status"] == "fallback_success" and last["fallback_activated"] is True


# ================= KASUS PENDUKUNG =================
def test_permanent_error_is_not_retried_but_uses_fallback():
    caller, log, sleeps = make_caller()
    service = Flaky(99, PermanentServiceError)
    outcome = caller.call(service, fallback=lambda: "CADANGAN")
    assert service.calls == 1 and sleeps == []
    assert outcome.used_fallback
    assert statuses(log) == ["failed_permanent", "fallback_success"]


def test_unexpected_error_is_not_retried():
    caller, _, sleeps = make_caller()
    service = Flaky(99, RuntimeError)
    with pytest.raises(RuntimeError):
        caller.call(service)
    assert service.calls == 1 and sleeps == []


def test_fallback_failure_raises_service_unavailable():
    caller, log, _ = make_caller()

    def broken_fallback():
        raise RuntimeError("cadangan rusak")

    with pytest.raises(ServiceUnavailableError):
        caller.call(Flaky(99), fallback=broken_fallback)
    assert log.records[-1]["status"] == "fallback_failed"


def test_log_record_has_required_fields():
    caller, log, _ = make_caller()
    caller.call(Flaky(1))
    required = {"timestamp", "service", "attempt", "status", "error", "fallback_activated"}
    assert all(required <= set(r) for r in log.records)
    assert log.records[0]["service"] == "test_service"
    assert log.records[0]["error"] == "gagal ke-1"
    assert log.records[0]["next_retry_in_seconds"] == 0.5


def test_json_file_logger_writes_valid_json_lines(tmp_path):
    path = tmp_path / "logs" / "retry.jsonl"
    caller = ResilientCaller("svc", JsonFileLogger(path), RetryPolicy(), sleep=lambda s: None)
    caller.call(Flaky(1))
    lines = path.read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines]
    assert [r["status"] for r in records] == ["failed", "success"]
    assert records[0]["timestamp"].endswith("+00:00")


def test_logging_failure_does_not_break_the_call():
    class BrokenLogger(IEventLogger):
        def log(self, record):
            raise OSError("disk penuh")

    caller = ResilientCaller("svc", BrokenLogger(), RetryPolicy(), sleep=lambda s: None)
    assert caller.call(Flaky(0)).value == "OK"


# ================= POLICY =================
def test_exponential_backoff_delays():
    policy = RetryPolicy()
    assert [policy.delay_for(n) for n in (1, 2, 3)] == [0.5, 1.0, 2.0]


def test_delay_is_capped_by_max_delay():
    policy = RetryPolicy(base_delay=5, max_delay=8)
    assert [policy.delay_for(n) for n in (1, 2, 3)] == [5, 8, 8]


def test_max_retries_cannot_exceed_three():
    with pytest.raises(ValueError):
        RetryPolicy(max_retries=4)


def test_zero_retries_means_single_attempt():
    caller, _, sleeps = make_caller(RetryPolicy(max_retries=0))
    service = Flaky(99)
    with pytest.raises(ServiceUnavailableError):
        caller.call(service)
    assert service.calls == 1 and sleeps == []