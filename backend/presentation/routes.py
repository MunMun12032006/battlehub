from fastapi import APIRouter, Depends, Query, Request, Response

from business_logic.audit_service import AuditService
from business_logic.auth_service import AuthService
from business_logic.dashboard_service import DashboardService
from business_logic.game_service import GameService
from business_logic.reports import IReportGenerator
from business_logic.tournament_service import TournamentService
from models import User
from presentation.dependencies import (
    get_audit_service, get_auth_service, get_current_user, get_dashboard_service,
    get_game_service, get_report_generator, get_tournament_service, require_roles, get_evaluation_service, get_chat_service, get_publisher
)
from schemas.api_schemas import (
    AuditLogOut, AuditSummaryOut, BattleRoyaleRoundOut, BattleRoyaleRoundRequest, DashboardOut,
    GameCreate, GameOut, LeaderboardRow, LoginRequest, MatchOut, RegisterRequest,
    RegistrationOut, ReportOut, ResultCreate, ResultOut, StatusChange, TokenResponse,
    TournamentCreate, TournamentDetailOut, TournamentOut, TournamentUpdate, UserOut, RegistrationCreate, ChatCreate, ChatMessageOut
)
from ai_evaluator.schemas import EvaluationResult
from ai_evaluator.service import EvaluationService

from business_logic.chat_service import ChatService
from realtime.publisher import IEventPublisher

router = APIRouter(prefix="/api")


def _label(request: Request, action: str) -> None:
    """Beri nama pada aktivitas penting agar tercatat jelas di audit log."""
    request.state.action = action
    
def _emit(publisher: IEventPublisher, tournament_id: int, reason: str, match_id: int | None = None) -> None:
    """Kabari klien yang memantau turnamen ini agar memuat ulang datanya."""
    publisher.publish("tournament_update",
                      {"tournament_id": tournament_id, "reason": reason, "match_id": match_id},
                      rooms=[f"tournament:{tournament_id}"])


# ================= AUTH =================
@router.post("/auth/register", response_model=UserOut, status_code=201, tags=["Auth"])
def register_user(body: RegisterRequest, request: Request,
                  auth: AuthService = Depends(get_auth_service)):
    user = auth.register(body.username, body.email, body.password, body.role)
    _label(request, f"REGISTER_USER user={user.id}")
    return user


@router.post("/auth/login", response_model=TokenResponse, tags=["Auth"])
def login(body: LoginRequest, auth: AuthService = Depends(get_auth_service)):
    return TokenResponse(access_token=auth.login(body.email, body.password))


@router.get("/auth/me", response_model=UserOut, tags=["Auth"])
def me(user: User = Depends(get_current_user)):
    return user


# ================= GAMES =================
@router.get("/games", response_model=list[GameOut], tags=["Games"])
def list_games(svc: GameService = Depends(get_game_service)):
    return svc.list_games()


@router.get("/games/{game_id}", response_model=GameOut, tags=["Games"])
def get_game(game_id: int, svc: GameService = Depends(get_game_service)):
    return svc.get_game(game_id)


@router.post("/games", response_model=GameOut, status_code=201, tags=["Games"])
def create_game(body: GameCreate, request: Request,
                user: User = Depends(require_roles("organizer", "admin")),
                svc: GameService = Depends(get_game_service)):
    game = svc.create_game(**body.model_dump())
    _label(request, f"CREATE_GAME game={game.id}")
    return game


# ================= TOURNAMENTS =================
@router.get("/tournaments", response_model=list[TournamentOut], tags=["Tournaments"])
def list_tournaments(svc: TournamentService = Depends(get_tournament_service)):
    return svc.list_tournaments()


@router.post("/tournaments", response_model=TournamentOut, status_code=201, tags=["Tournaments"])
def create_tournament(body: TournamentCreate, request: Request,
                      user: User = Depends(require_roles("organizer", "admin")),
                      svc: TournamentService = Depends(get_tournament_service)):
    t = svc.create_tournament(user.id, body.game_id, body.name, body.format,
                              body.max_participants, body.description, body.rules)
    _label(request, f"CREATE_TOURNAMENT tournament={t.id}")
    return t


@router.get("/tournaments/{tournament_id}", response_model=TournamentDetailOut, tags=["Tournaments"])
def get_tournament(tournament_id: int, svc: TournamentService = Depends(get_tournament_service)):
    t = svc.get_tournament(tournament_id)
    return TournamentDetailOut(
        **TournamentOut.model_validate(t).model_dump(),
        game=GameOut.model_validate(t.game),
        participants=svc.count_participants(t.id),
    )


@router.patch("/tournaments/{tournament_id}", response_model=TournamentOut, tags=["Tournaments"])
def update_tournament(tournament_id: int, body: TournamentUpdate, request: Request,
                      user: User = Depends(get_current_user),
                      svc: TournamentService = Depends(get_tournament_service)):
    t = svc.update_tournament(tournament_id, user.id, body.model_dump(exclude_unset=True))
    _label(request, f"UPDATE_TOURNAMENT tournament={t.id}")
    return t


@router.delete("/tournaments/{tournament_id}", status_code=204, tags=["Tournaments"])
def delete_tournament(tournament_id: int, request: Request,
                      user: User = Depends(get_current_user),
                      svc: TournamentService = Depends(get_tournament_service)):
    svc.delete_tournament(tournament_id, user.id)
    _label(request, f"DELETE_TOURNAMENT tournament={tournament_id}")
    return Response(status_code=204)


@router.post("/tournaments/{tournament_id}/status", response_model=TournamentOut, tags=["Tournaments"])
def change_status(tournament_id: int, body: StatusChange, request: Request,
                  user: User = Depends(get_current_user),
                  svc: TournamentService = Depends(get_tournament_service),
                  publisher: IEventPublisher = Depends(get_publisher)):
    t = svc.change_status(tournament_id, user.id, body.status)
    _label(request, f"CHANGE_STATUS tournament={t.id} status={t.status}")
    _emit(publisher, t.id, "status_changed")
    return t


@router.post("/tournaments/{tournament_id}/register", response_model=RegistrationOut,
             status_code=201, tags=["Tournaments"])
def register_to_tournament(tournament_id: int, request: Request,
                           body: RegistrationCreate | None = None,
                           user: User = Depends(get_current_user),
                           svc: TournamentService = Depends(get_tournament_service)):
    reg = svc.register(tournament_id, user.id, body.in_game_id if body else None)
    _label(request, f"REGISTER_TOURNAMENT tournament={tournament_id}")
    return reg


@router.get("/tournaments/{tournament_id}/registrations", response_model=list[RegistrationOut],
            tags=["Tournaments"])
def list_registrations(tournament_id: int, svc: TournamentService = Depends(get_tournament_service)):
    return svc.list_registrations(tournament_id)


@router.post("/tournaments/{tournament_id}/start", response_model=TournamentOut, tags=["Tournaments"])
def start_tournament(tournament_id: int, request: Request,
                     user: User = Depends(get_current_user),
                     svc: TournamentService = Depends(get_tournament_service),
                     publisher: IEventPublisher = Depends(get_publisher)):
    t = svc.start_tournament(tournament_id, user.id)
    _label(request, f"START_TOURNAMENT tournament={t.id}")
    _emit(publisher, t.id, "started")
    return t

@router.get("/tournaments/{tournament_id}/matches", response_model=list[MatchOut], tags=["Tournaments"])
def list_matches(tournament_id: int, svc: TournamentService = Depends(get_tournament_service)):
    return svc.list_matches(tournament_id)


@router.get("/tournaments/{tournament_id}/leaderboard", response_model=list[LeaderboardRow],
            tags=["Tournaments"])
def leaderboard(tournament_id: int, svc: TournamentService = Depends(get_tournament_service)):
    return svc.leaderboard(tournament_id)


@router.get("/tournaments/{tournament_id}/report", response_model=ReportOut, tags=["Reports"])
def tournament_report(tournament_id: int,
                      svc: TournamentService = Depends(get_tournament_service),
                      generator: IReportGenerator = Depends(get_report_generator)):
    return ReportOut(report=generator.generate(svc.report_data(tournament_id)))


# ================= MATCHES =================
@router.post("/matches/{match_id}/result", response_model=ResultOut, status_code=201, tags=["Matches"])
def report_result(match_id: int, body: ResultCreate, request: Request,
                  user: User = Depends(get_current_user),
                  svc: TournamentService = Depends(get_tournament_service),
                  publisher: IEventPublisher = Depends(get_publisher)):
    result = svc.report_result(match_id, user.id, body.score_p1, body.score_p2, body.evidence_url)
    _label(request, f"REPORT_RESULT match={match_id}")
    _emit(publisher, result.match.tournament_id, "result_reported", match_id)
    return result


@router.post("/matches/{match_id}/verify", response_model=MatchOut, tags=["Matches"])
def verify_result(match_id: int, request: Request,
                  user: User = Depends(get_current_user),
                  svc: TournamentService = Depends(get_tournament_service),
                  publisher: IEventPublisher = Depends(get_publisher)):
    match = svc.verify_result(match_id, user.id)
    _label(request, f"VERIFY_RESULT match={match_id}")
    _emit(publisher, match.tournament_id, "result_verified", match_id)
    return match


@router.post("/matches/{match_id}/placements", response_model=BattleRoyaleRoundOut, tags=["Matches"])
def record_battle_royale_round(match_id: int, body: BattleRoyaleRoundRequest, request: Request,
                               user: User = Depends(get_current_user),
                               svc: TournamentService = Depends(get_tournament_service),
                               publisher: IEventPublisher = Depends(get_publisher)):
    standings = svc.record_battle_royale_round(
        match_id, user.id, [e.model_dump() for e in body.entries])
    _label(request, f"RECORD_BR_ROUND match={match_id}")
    _emit(publisher, svc.get_match(match_id).tournament_id, "round_recorded", match_id)
    return BattleRoyaleRoundOut(match_id=match_id, standings=standings)

# ================= DASHBOARD & AUDIT =================
@router.get("/dashboard", response_model=DashboardOut, tags=["Dashboard"])
def dashboard(user: User = Depends(get_current_user),
              svc: DashboardService = Depends(get_dashboard_service)):
    return svc.summary()


@router.get("/audit/summary", response_model=AuditSummaryOut, tags=["Audit"])
def audit_summary(user: User = Depends(require_roles("organizer", "admin")),
                  audit: AuditService = Depends(get_audit_service)):
    return audit.summary()


@router.get("/audit/history", response_model=list[AuditLogOut], tags=["Audit"])
def audit_history(limit: int = Query(50, ge=1, le=200),
                  user: User = Depends(require_roles("organizer", "admin")),
                  audit: AuditService = Depends(get_audit_service)):
    return audit.history(limit)


# ================= AI EVALUATOR =================
@router.post("/registrations/{registration_id}/evaluate", response_model=EvaluationResult,
             tags=["AI Evaluator"])
def evaluate_registration(registration_id: int, request: Request,
                          user: User = Depends(get_current_user),
                          svc: EvaluationService = Depends(get_evaluation_service)):
    result = svc.evaluate_registration(registration_id, user.id)
    _label(request, f"AI_EVALUATE_REGISTRATION registration={registration_id}")
    return result


@router.post("/matches/{match_id}/evaluate", response_model=EvaluationResult,
             tags=["AI Evaluator"])
def evaluate_match_report(match_id: int, request: Request,
                          user: User = Depends(get_current_user),
                          svc: EvaluationService = Depends(get_evaluation_service)):
    result = svc.evaluate_match_report(match_id, user.id)
    _label(request, f"AI_EVALUATE_MATCH match={match_id}")
    return result


# ================= CHAT =================
@router.get("/matches/{match_id}/chat", response_model=list[ChatMessageOut], tags=["Chat"])
def get_chat(match_id: int, limit: int = Query(50, ge=1, le=200),
             user: User = Depends(get_current_user),
             svc: ChatService = Depends(get_chat_service)):
    return svc.list_messages(match_id, user.id, limit)


@router.post("/matches/{match_id}/chat", response_model=ChatMessageOut, status_code=201, tags=["Chat"])
def send_chat(match_id: int, body: ChatCreate, request: Request,
              user: User = Depends(get_current_user),
              svc: ChatService = Depends(get_chat_service)):
    message = svc.send_message(match_id, user.id, body.content)
    _label(request, f"SEND_CHAT match={match_id}")
    return message