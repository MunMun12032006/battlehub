from pydantic import ValidationError

from ai_evaluator.interfaces import EvaluationRequest, IAIEvaluator
from ai_evaluator.schemas import EvaluationResult, GradingSummary
from business_logic.exceptions import (
    BusinessRuleError, EvaluationOutputError, NotFoundError, PermissionDeniedError,
)


class EvaluationService:
    """Hanya bergantung pada IAIEvaluator (abstraksi), tidak pada vendor tertentu (DIP)."""

    def __init__(self, evaluator: IAIEvaluator, repo):
        self.evaluator = evaluator
        self.repo = repo

    # ---------- inti: panggil evaluator lalu validasi ----------
    def evaluate(self, request: EvaluationRequest) -> GradingSummary:
        raw = self.evaluator.evaluate(request)
        try:
            return GradingSummary.model_validate(raw)       # output tidak dipercaya sebelum divalidasi
        except ValidationError:
            raise EvaluationOutputError("Output AI Evaluator tidak sesuai skema dan ditolak")

    @staticmethod
    def _require_organizer(tournament, actor_id: int) -> None:
        if tournament.organizer_id != actor_id:
            raise PermissionDeniedError("Hanya organizer turnamen ini yang boleh meminta evaluasi")

    # ---------- use case ----------
    def evaluate_registration(self, registration_id: int, actor_id: int) -> EvaluationResult:
        reg = self.repo.get_registration(registration_id)
        if reg is None:
            raise NotFoundError(f"Pendaftaran {registration_id} tidak ditemukan")
        t = self.repo.get_tournament(reg.tournament_id)
        self._require_organizer(t, actor_id)
        user = self.repo.get_user(reg.user_id)

        summary = self.evaluate(EvaluationRequest("registration", {
            "username": user.username, "email": user.email, "in_game_id": reg.in_game_id}))
        return EvaluationResult(**summary.model_dump(), kind="registration", subject_id=reg.id)

    def evaluate_match_report(self, match_id: int, actor_id: int) -> EvaluationResult:
        match = self.repo.get_match(match_id)
        if match is None:
            raise NotFoundError(f"Match {match_id} tidak ditemukan")
        t = self.repo.get_tournament(match.tournament_id)
        self._require_organizer(t, actor_id)
        if t.format == "battle_royale_points":
            raise BusinessRuleError("Evaluasi laporan hanya untuk match 1 lawan 1")
        result = self.repo.latest_result(match.id)
        if result is None:
            raise BusinessRuleError("Belum ada laporan hasil untuk dievaluasi")

        summary = self.evaluate(EvaluationRequest("match_report", {
            "score_p1": result.score_p1, "score_p2": result.score_p2,
            "evidence_url": result.evidence_url}))
        return EvaluationResult(**summary.model_dump(), kind="match_report", subject_id=match.id)