import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from ai_evaluator.factory import build_primary_evaluator
from ai_evaluator.fallback_evaluator import LocalRuleFallbackEvaluator
from audit_log.memory_tracker import MemoryLogTracker
from business_logic.audit_service import AuditService
from data_access.audit_repository import AuditLogRepository
from database import SessionLocal
from presentation.handlers import register_exception_handlers
from presentation.routes import router
from retry_fallback.event_log import JsonFileLogger, default_log_path
from retry_fallback.policy import RetryPolicy
from realtime.factory import build_publisher

logger = logging.getLogger("battlehub")


def _record_audit(app: FastAPI, ip: str, path: str, status_code: int,
                  action: str, user_id: int | None) -> None:
    db = app.state.session_factory()
    try:
        AuditService(app.state.tracker, AuditLogRepository(db)).record(
            ip, path, status_code, action=action, user_id=user_id)
    except Exception:
        logger.exception("Gagal mencatat audit log")   # audit gagal tidak boleh merusak request
    finally:
        db.close()


def create_app(session_factory=SessionLocal, evaluator=None, fallback_evaluator=None,
               retry_policy=None, event_logger=None, publisher=None) -> FastAPI:
    app = FastAPI(title="BattleHub API", version="1.0.0")
    app.state.session_factory = session_factory
    app.state.tracker = MemoryLogTracker()              # struktur data di memori (Materi 1)

    # dependensi Materi 7 dan 8, bisa diganti dari luar (dipakai tes)
    app.state.evaluator = evaluator or build_primary_evaluator()
    app.state.fallback_evaluator = fallback_evaluator or LocalRuleFallbackEvaluator()
    app.state.retry_policy = retry_policy or RetryPolicy()
    app.state.event_logger = event_logger or JsonFileLogger(default_log_path())
    app.state.publisher = publisher or build_publisher(app.state.event_logger)

    origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])

    @app.middleware("http")
    async def audit_middleware(request: Request, call_next):
        path = request.url.path
        if request.method == "OPTIONS" or not path.startswith("/api"):
            return await call_next(request)

        ip = request.client.host if request.client else "unknown"

        def action() -> str:
            return getattr(request.state, "action", f"{request.method} {path}")

        try:
            response = await call_next(request)
        except Exception:
            await run_in_threadpool(_record_audit, app, ip, path, 500, action(),
                                    getattr(request.state, "user_id", None))
            raise
        await run_in_threadpool(_record_audit, app, ip, path, response.status_code, action(),
                                getattr(request.state, "user_id", None))
        return response

    register_exception_handlers(app)
    app.include_router(router)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


app = create_app()