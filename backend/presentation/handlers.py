import logging

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from business_logic.exceptions import (
    AuthenticationError, BusinessRuleError, DomainError, InvalidInputError,
    NotFoundError, PermissionDeniedError, EvaluationOutputError, ServiceUnavailableError, RateLimitError
)

logger = logging.getLogger("battlehub")

# Starlette memilih handler dari kelas paling spesifik (urutan MRO)
_MAPPING = [
    (NotFoundError, 404, "not_found"),
    (PermissionDeniedError, 403, "forbidden"),
    (AuthenticationError, 401, "unauthorized"),
    (InvalidInputError, 422, "validation_error"),
    (BusinessRuleError, 409, "business_rule_violation"),
    (EvaluationOutputError, 502, "evaluator_error"),
    (ServiceUnavailableError, 503, "service_unavailable"),
    (RateLimitError, 429, "rate_limited"),
    (DomainError, 400, "domain_error"),
]


def _make_handler(status: int, kind: str):
    async def handler(request, exc: DomainError):
        return JSONResponse(status_code=status,
                            content={"error": {"type": kind, "message": exc.message}})
    return handler


async def _validation_error(request, exc: RequestValidationError):
    fields = [
        {"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]}
        for e in exc.errors()                              # sengaja tanpa "input"
    ]
    return JSONResponse(status_code=422, content={"error": {
        "type": "validation_error", "message": "Data yang dikirim tidak valid", "fields": fields}})


async def _unhandled(request, exc: Exception):
    logger.exception("Unhandled error")                    # detail hanya di log server
    return JSONResponse(status_code=500, content={
        "error": {"type": "server_error", "message": "Terjadi kesalahan pada server"}})


def register_exception_handlers(app: FastAPI) -> None:
    for exc_cls, status, kind in _MAPPING:
        app.add_exception_handler(exc_cls, _make_handler(status, kind))
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(Exception, _unhandled)