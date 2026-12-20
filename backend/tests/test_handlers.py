from fastapi import FastAPI
from fastapi.testclient import TestClient

from business_logic.exceptions import (
    BusinessRuleError, InvalidInputError, NotFoundError, PermissionDeniedError,
)
from presentation.handlers import register_exception_handlers


def make_client():
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/notfound")
    def notfound():
        raise NotFoundError("Turnamen 9 tidak ditemukan")

    @app.get("/invalid")
    def invalid():
        raise InvalidInputError("Nama terlalu pendek")

    @app.get("/rule")
    def rule():
        raise BusinessRuleError("Slot penuh")

    @app.get("/forbidden")
    def forbidden():
        raise PermissionDeniedError("Bukan organizer")

    @app.get("/boom")
    def boom():
        raise RuntimeError("password=rahasia")

    return TestClient(app, raise_server_exceptions=False)


def test_domain_errors_mapped_to_http_status():
    c = make_client()
    assert c.get("/notfound").status_code == 404
    assert c.get("/invalid").status_code == 422
    assert c.get("/rule").status_code == 409
    assert c.get("/forbidden").status_code == 403


def test_error_body_is_informative():
    body = make_client().get("/notfound").json()
    assert body["error"]["type"] == "not_found"
    assert "9" in body["error"]["message"]


def test_system_error_does_not_leak_details():
    r = make_client().get("/boom")
    assert r.status_code == 500
    assert "rahasia" not in r.text