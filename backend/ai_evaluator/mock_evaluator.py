from ai_evaluator.checks import run_checks, summarize
from ai_evaluator.interfaces import EvaluationRequest, IAIEvaluator
from ai_evaluator.schemas import GradingSummary


class MockAIEvaluator(IAIEvaluator):
    """Simulasi AI. Deterministik supaya hasilnya stabil dan mudah diuji."""

    def evaluate(self, request: EvaluationRequest) -> dict:
        score, grade, problems = summarize(run_checks(request.kind, request.data))
        notes = ("Semua pemeriksaan lolos." if not problems
                 else "Perlu perbaikan: " + "; ".join(problems) + ".")
        raw = {"grade": grade, "similarity_score": score, "notes": f"[Mock AI] {notes}"}
        # divalidasi Pydantic sebelum dikembalikan
        return GradingSummary.model_validate(raw).model_dump()