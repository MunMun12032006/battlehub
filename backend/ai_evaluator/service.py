from dataclasses import dataclass

from pydantic import ValidationError

from ai_evaluator.interfaces import EvaluationRequest, IAIEvaluator
from ai_evaluator.schemas import EvaluationResult, GradingSummary
from business_logic.exceptions import (
    BusinessRuleError, EvaluationOutputError, NotFoundError, PermissionDeniedError,
)
from retry_fallback.caller import ResilientCaller
from retry_fallback.errors import TransientServiceError


@dataclass(frozen=True)
class EvaluationOutcome:
    summary: GradingSummary
    source: str          # "ai" atau "fallback"
    attempts: int


class EvaluationService:
    """Hanya bergantung pada IAIEvaluator (abstraksi), tidak pada vendor tertentu (DIP)."""

    def __init__(self, evaluator: IAIEvaluator, repo,
                 fallback: IAIEvaluator | None = None, caller: ResilientCaller | None = None):
        self.evaluator = evaluator
        self.repo = repo
        self.fallback = fallback
        self.caller = caller

    # ---------- validasi output ----------
    @staticmethod
    def _validate(raw) -> GradingSummary:
        try:
            return GradingSummary.model_validate(raw)       # output tidak dipercaya sebelum divalidasi
        except ValidationError:
            raise EvaluationOutputError("Output AI Evaluator tidak sesuai skema dan ditolak")

    def evaluate(self, request: EvaluationRequest) -> GradingSummary:
        return self._validate(self.evaluator.evaluate(request))

    # ---------- evaluasi dengan retry + fallback ----------
    def evaluate_resilient(self, request: EvaluationRequest) -> EvaluationOutcome:
        if self.caller is None:
            return EvaluationOutcome(self.evaluate(request), "ai", 1)

        def primary() -> GradingSummary:
            try:
                return self.evaluate(request)
            except EvaluationOutputError as exc:            # output rusak = kegagalan sementara
                raise TransientServiceError(str(exc)) from exc

        fallback_call = None
        if self.fallback is not None:
            def fallback_call() -> GradingSummary:
                return self._validate(self.fallback.evaluate(request))

        outcome = self.caller.call(primary, fallback_call)
        source = "fallback" if outcome.used_fallback else "ai"
        return EvaluationOutcome(outcome.value, source, outcome.attempts)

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

        outcome = self.evaluate_resilient(EvaluationRequest("registration", {
            "username": user.username, "email": user.email, "in_game_id": reg.in_game_id}))
        return EvaluationResult(**outcome.summary.model_dump(), kind="registration",
                                subject_id=reg.id, source=outcome.source, attempts=outcome.attempts)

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

        outcome = self.evaluate_resilient(EvaluationRequest("match_report", {
            "score_p1": result.score_p1, "score_p2": result.score_p2,
            "evidence_url": result.evidence_url}))
        return EvaluationResult(**outcome.summary.model_dump(), kind="match_report",
                                subject_id=match.id, source=outcome.source, attempts=outcome.attempts)