import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from business_logic.exceptions import (
    BusinessRuleError, DomainError, InvalidInputError, NotFoundError, PermissionDeniedError,
)

logger = logging.getLogger("battlehub")

# urutan: kelas paling spesifik dicocokkan lebih dulu oleh Starlette
_MAPPING = [
    (NotFoundError, 404, "not_found"),
    (PermissionDeniedError, 403, "forbidden"),
    (InvalidInputError, 422, "validation_error"),
    (BusinessRuleError, 409, "business_rule_violation"),
    (DomainError, 400, "domain_error"),
]


def _make_handler(status: int, kind: str):
    async def handler(request, exc: DomainError):
        return JSONResponse(status_code=status,
                            content={"error": {"type": kind, "message": exc.message}})
    return handler


async def _unhandled(request, exc: Exception):
    logger.exception("Unhandled error")                    # detail hanya di log server
    return JSONResponse(status_code=500, content={
        "error": {"type": "server_error", "message": "Terjadi kesalahan pada server"}})


def register_exception_handlers(app: FastAPI) -> None:
    for exc_cls, status, kind in _MAPPING:
        app.add_exception_handler(exc_cls, _make_handler(status, kind))
    app.add_exception_handler(Exception, _unhandled)