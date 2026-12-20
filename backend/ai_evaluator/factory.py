import os

from ai_evaluator.interfaces import IAIEvaluator
from ai_evaluator.mock_evaluator import MockAIEvaluator
from ai_evaluator.simulated import SimulatedFailureEvaluator


def build_primary_evaluator() -> IAIEvaluator:
    """AI_EVALUATOR_MODE: normal (default), flaky (gagal N kali lalu berhasil), down (selalu gagal)."""
    mode = os.getenv("AI_EVALUATOR_MODE", "normal").lower()
    inner = MockAIEvaluator()
    if mode == "flaky":
        return SimulatedFailureEvaluator(inner, fail_times=int(os.getenv("AI_SIMULATED_FAILURES", "2")))
    if mode == "down":
        return SimulatedFailureEvaluator(inner, always_fail=True)
    return inner