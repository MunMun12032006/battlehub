import pytest

from ai_evaluator.factory import build_primary_evaluator
from ai_evaluator.fallback_evaluator import LocalRuleFallbackEvaluator
from ai_evaluator.interfaces import EvaluationRequest, IAIEvaluator
from ai_evaluator.mock_evaluator import MockAIEvaluator
from ai_evaluator.service import EvaluationService
from ai_evaluator.simulated import SimulatedFailureEvaluator
from business_logic.exceptions import ServiceUnavailableError
from retry_fallback.caller import ResilientCaller
from retry_fallback.errors import TransientServiceError
from retry_fallback.event_log import InMemoryEventLogger
from retry_fallback.policy import RetryPolicy

COMPLETE = EvaluationRequest("registration", {
    "username": "budi", "email": "budi@mail.com", "in_game_id": "Budi#1234"})
INCOMPLETE = EvaluationRequest("registration", {
    "username": "budi", "email": "budi@mail.com", "in_game_id": None})


class BadOutputEvaluator(IAIEvaluator):
    def evaluate(self, request):
        return {"grade": "Z", "similarity_score": 9.9}      # tidak sesuai skema


def build(evaluator, fallback=None):
    log = InMemoryEventLogger()
    caller = ResilientCaller("ai_evaluator", log, RetryPolicy(base_delay=0))
    return EvaluationService(evaluator, repo=None, fallback=fallback, caller=caller), log


def test_primary_success_is_marked_ai():
    service, _ = build(MockAIEvaluator(), LocalRuleFallbackEvaluator())
    outcome = service.evaluate_resilient(COMPLETE)
    assert outcome.source == "ai" and outcome.attempts == 1 and outcome.summary.grade == "A"


def test_flaky_evaluator_recovers_via_retry():
    flaky = SimulatedFailureEvaluator(MockAIEvaluator(), fail_times=2)
    service, log = build(flaky, LocalRuleFallbackEvaluator())
    outcome = service.evaluate_resilient(COMPLETE)
    assert outcome.source == "ai" and outcome.attempts == 3
    assert [r["status"] for r in log.records] == ["failed", "failed", "success"]


def test_down_evaluator_uses_local_fallback():
    down = SimulatedFailureEvaluator(MockAIEvaluator(), always_fail=True)
    service, log = build(down, LocalRuleFallbackEvaluator())
    outcome = service.evaluate_resilient(COMPLETE)
    assert outcome.source == "fallback" and outcome.attempts == 4
    assert outcome.summary.grade == "B" and "Fallback lokal" in outcome.summary.notes
    assert log.records[-1]["fallback_activated"] is True


def test_fallback_is_conservative_on_incomplete_data():
    down = SimulatedFailureEvaluator(MockAIEvaluator(), always_fail=True)
    service, _ = build(down, LocalRuleFallbackEvaluator())
    assert service.evaluate_resilient(INCOMPLETE).summary.grade == "D"


def test_invalid_ai_output_triggers_retry_then_fallback():
    service, log = build(BadOutputEvaluator(), LocalRuleFallbackEvaluator())
    outcome = service.evaluate_resilient(COMPLETE)
    assert outcome.source == "fallback" and outcome.attempts == 4
    assert sum(1 for r in log.records if r["status"] == "failed") == 4


def test_without_fallback_raises_service_unavailable():
    down = SimulatedFailureEvaluator(MockAIEvaluator(), always_fail=True)
    service, _ = build(down, fallback=None)
    with pytest.raises(ServiceUnavailableError):
        service.evaluate_resilient(COMPLETE)


def test_simulated_evaluator_failure_cycle():
    flaky = SimulatedFailureEvaluator(MockAIEvaluator(), fail_times=2)
    results = []
    for _ in range(6):
        try:
            flaky.evaluate(COMPLETE)
            results.append("ok")
        except TransientServiceError:
            results.append("fail")
    assert results == ["fail", "fail", "ok", "fail", "fail", "ok"]


def test_factory_modes(monkeypatch):
    monkeypatch.setenv("AI_EVALUATOR_MODE", "normal")
    assert isinstance(build_primary_evaluator(), MockAIEvaluator)

    monkeypatch.setenv("AI_EVALUATOR_MODE", "flaky")
    monkeypatch.setenv("AI_SIMULATED_FAILURES", "3")
    flaky = build_primary_evaluator()
    assert isinstance(flaky, SimulatedFailureEvaluator) and flaky.fail_times == 3

    monkeypatch.setenv("AI_EVALUATOR_MODE", "down")
    assert build_primary_evaluator().always_fail is True