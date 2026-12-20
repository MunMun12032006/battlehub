from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from business_logic.audit_service import AuditService
from business_logic.auth_service import AuthService
from business_logic.dashboard_service import DashboardService
from business_logic.exceptions import AuthenticationError, PermissionDeniedError
from business_logic.game_service import GameService
from business_logic.notifier import ConsoleNotifier, INotifier
from business_logic.reports import IReportGenerator, TournamentSummaryReport
from business_logic.tournament_service import TournamentService
from data_access.audit_repository import AuditLogRepository
from data_access.repository import TournamentRepository
from data_access.stats_repository import StatsRepository
from data_access.user_repository import UserRepository
from models import User
from security import decode_access_token

from ai_evaluator.interfaces import IAIEvaluator
from ai_evaluator.mock_evaluator import MockAIEvaluator
from ai_evaluator.service import EvaluationService

bearer_scheme = HTTPBearer(auto_error=False)


def get_db(request: Request):
    db: Session = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


def get_notifier() -> INotifier:
    return ConsoleNotifier()


def get_report_generator() -> IReportGenerator:
    return TournamentSummaryReport()


def get_tournament_service(db: Session = Depends(get_db),
                           notifier: INotifier = Depends(get_notifier)) -> TournamentService:
    return TournamentService(TournamentRepository(db), notifier)


def get_game_service(db: Session = Depends(get_db)) -> GameService:
    return GameService(TournamentRepository(db))


def get_auth_service(db: Session = Depends(get_db)) -> AuthService:
    return AuthService(UserRepository(db))


def get_dashboard_service(db: Session = Depends(get_db)) -> DashboardService:
    return DashboardService(StatsRepository(db))


def get_audit_service(request: Request, db: Session = Depends(get_db)) -> AuditService:
    return AuditService(request.app.state.tracker, AuditLogRepository(db))


def get_current_user(request: Request,
                     credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
                     db: Session = Depends(get_db)) -> User:
    if credentials is None:
        raise AuthenticationError("Token tidak ditemukan. Silakan login")
    user_id = decode_access_token(credentials.credentials)
    user = UserRepository(db).get_by_id(user_id)
    if user is None:
        raise AuthenticationError("Pengguna tidak valid")
    request.state.user_id = user.id            # dipakai audit log
    return user


def require_roles(*roles: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise PermissionDeniedError("Peran kamu tidak memiliki akses ke fitur ini")
        return user
    return checker

def get_ai_evaluator() -> IAIEvaluator:
    return MockAIEvaluator()        # ganti implementasi cukup di sini


def get_evaluation_service(db: Session = Depends(get_db),
                           evaluator: IAIEvaluator = Depends(get_ai_evaluator)) -> EvaluationService:
    return EvaluationService(evaluator, TournamentRepository(db))