import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from audit_log.memory_tracker import MemoryLogTracker
from business_logic.audit_service import AuditService
from data_access.audit_repository import AuditLogRepository
from database import SessionLocal
from presentation.handlers import register_exception_handlers
from presentation.routes import router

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


def create_app(session_factory=SessionLocal) -> FastAPI:
    app = FastAPI(title="BattleHub API", version="1.0.0")
    app.state.session_factory = session_factory
    app.state.tracker = MemoryLogTracker()              # struktur data di memori (Materi 1)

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