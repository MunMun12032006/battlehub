import pytest
from pydantic import ValidationError

from ai_evaluator.interfaces import EvaluationRequest, IAIEvaluator
from ai_evaluator.mock_evaluator import MockAIEvaluator
from ai_evaluator.schemas import GradingSummary
from ai_evaluator.service import EvaluationService
from business_logic.exceptions import EvaluationOutputError, InvalidInputError


class FixedEvaluator(IAIEvaluator):
    """Implementasi pengganti: membuktikan evaluator bisa ditukar."""

    def evaluate(self, request):
        return {"grade": "A", "similarity_score": 0.95, "notes": "Evaluator pengganti"}


class BadEvaluator(IAIEvaluator):
    def __init__(self, output):
        self.output = output

    def evaluate(self, request):
        return self.output


REGISTRATION_OK = {"username": "budi", "email": "budi@mail.com", "in_game_id": "Budi#1234"}
REPORT_OK = {"score_p1": 3, "score_p2": 1, "evidence_url": "https://img.example.com/proof.png"}


# ---------- skema ----------
def test_grading_summary_valid():
    g = GradingSummary(grade="A", similarity_score=0.9, notes="bagus")
    assert g.grade == "A"


@pytest.mark.parametrize("payload", [
    {"grade": "E", "similarity_score": 0.5, "notes": "x"},       # grade di luar A-D
    {"grade": "A", "similarity_score": 1.5, "notes": "x"},       # skor > 1
    {"grade": "A", "similarity_score": -0.1, "notes": "x"},      # skor < 0
    {"grade": "A", "similarity_score": 0.5},                     # notes hilang
    {"grade": "A", "similarity_score": "tinggi", "notes": "x"},  # tipe salah
])
def test_grading_summary_invalid(payload):
    with pytest.raises(ValidationError):
        GradingSummary(**payload)


# ---------- MockAIEvaluator ----------
def test_registration_complete_gets_grade_a():
    out = MockAIEvaluator().evaluate(EvaluationRequest("registration", REGISTRATION_OK))
    assert out["grade"] == "A" and out["similarity_score"] == 1.0


def test_registration_missing_in_game_id_gets_grade_c():
    data = {**REGISTRATION_OK, "in_game_id": None}
    out = MockAIEvaluator().evaluate(EvaluationRequest("registration", data))
    assert out["grade"] == "C" and "in-game ID" in out["notes"]


def test_registration_short_in_game_id_gets_grade_b():
    data = {**REGISTRATION_OK, "in_game_id": "ab"}
    assert MockAIEvaluator().evaluate(EvaluationRequest("registration", data))["grade"] == "B"


def test_match_report_complete_gets_grade_a():
    assert MockAIEvaluator().evaluate(EvaluationRequest("match_report", REPORT_OK))["grade"] == "A"


def test_match_report_tie_without_evidence_gets_grade_d():
    data = {"score_p1": 2, "score_p2": 2, "evidence_url": None}
    out = MockAIEvaluator().evaluate(EvaluationRequest("match_report", data))
    assert out["grade"] == "D" and "bukti" in out["notes"]


def test_match_report_non_url_evidence_gets_grade_b():
    data = {**REPORT_OK, "evidence_url": "bukti.png"}
    assert MockAIEvaluator().evaluate(EvaluationRequest("match_report", data))["grade"] == "B"


def test_output_matches_schema():
    out = MockAIEvaluator().evaluate(EvaluationRequest("registration", REGISTRATION_OK))
    assert GradingSummary.model_validate(out).grade in ("A", "B", "C", "D")


def test_unknown_kind_rejected():
    with pytest.raises(InvalidInputError):
        MockAIEvaluator().evaluate(EvaluationRequest("lainnya", {}))


# ---------- service ----------
@pytest.mark.parametrize("evaluator", [MockAIEvaluator(), FixedEvaluator()])
def test_service_works_with_any_evaluator(evaluator):
    """DIP + LSP: service yang sama, evaluator berbeda."""
    summary = EvaluationService(evaluator, repo=None).evaluate(
        EvaluationRequest("registration", REGISTRATION_OK))
    assert isinstance(summary, GradingSummary)


def test_swapping_evaluator_changes_result_without_changing_service():
    req = EvaluationRequest("registration", {**REGISTRATION_OK, "in_game_id": None})
    assert EvaluationService(MockAIEvaluator(), None).evaluate(req).grade == "C"
    assert EvaluationService(FixedEvaluator(), None).evaluate(req).grade == "A"


@pytest.mark.parametrize("bad_output", [
    {"grade": "Z", "similarity_score": 0.5, "notes": "x"},
    {"grade": "A", "similarity_score": 1.5, "notes": "x"},
    {"grade": "A", "similarity_score": 0.5},
    {"grade": "A", "similarity_score": "tinggi", "notes": "x"},
    None,
])
def test_invalid_output_is_rejected_by_service(bad_output):
    service = EvaluationService(BadEvaluator(bad_output), repo=None)
    with pytest.raises(EvaluationOutputError):
        service.evaluate(EvaluationRequest("registration", REGISTRATION_OK))