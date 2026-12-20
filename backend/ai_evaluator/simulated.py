from ai_evaluator.interfaces import EvaluationRequest, IAIEvaluator
from retry_fallback.errors import TransientServiceError


class SimulatedFailureEvaluator(IAIEvaluator):
    """Pembungkus evaluator yang gagal dulu sebelum berhasil (atau selalu gagal)."""

    def __init__(self, inner: IAIEvaluator, fail_times: int = 0, always_fail: bool = False):
        self.inner = inner
        self.fail_times = fail_times
        self.always_fail = always_fail
        self.calls = 0
        self._failures_in_row = 0

    def evaluate(self, request: EvaluationRequest) -> dict:
        self.calls += 1
        if self.always_fail or self._failures_in_row < self.fail_times:
            self._failures_in_row += 1
            raise TransientServiceError("Simulasi: layanan AI tidak tersedia")
        self._failures_in_row = 0                       # berhasil, siklus berikutnya mulai dari awal
        return self.inner.evaluate(request)