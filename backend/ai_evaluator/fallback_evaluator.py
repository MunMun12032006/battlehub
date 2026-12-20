from ai_evaluator.checks import run_checks
from ai_evaluator.interfaces import EvaluationRequest, IAIEvaluator
from ai_evaluator.schemas import GradingSummary


class LocalRuleFallbackEvaluator(IAIEvaluator):
    """Cadangan konservatif tanpa AI: hanya lulus atau tidak. Hasilnya perlu ditinjau manual."""

    def evaluate(self, request: EvaluationRequest) -> dict:
        problems = [problem for ok, problem in run_checks(request.kind, request.data) if not ok]
        if problems:
            raw = {"grade": "D", "similarity_score": 0.3,
                   "notes": "[Fallback lokal] Ditemukan masalah: " + "; ".join(problems)
                            + ". Evaluasi AI tidak tersedia, mohon tinjau manual."}
        else:
            raw = {"grade": "B", "similarity_score": 0.7,
                   "notes": "[Fallback lokal] Pemeriksaan dasar lolos. "
                            "Evaluasi AI tidak tersedia, mohon tinjau manual."}
        return GradingSummary.model_validate(raw).model_dump()