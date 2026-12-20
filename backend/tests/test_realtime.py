import json

import httpx
import pytest

from business_logic.exceptions import DomainError  # noqa: F401
from realtime.factory import build_publisher
from realtime.publisher import (
    HttpEventPublisher, InMemoryPublisher, NullPublisher, RealtimeNotifier, ResilientPublisher,
)
from retry_fallback.caller import ResilientCaller
from retry_fallback.errors import PermanentServiceError, TransientServiceError
from retry_fallback.event_log import InMemoryEventLogger
from retry_fallback.policy import RetryPolicy


def http_publisher(handler):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return HttpEventPublisher("http://ws.test", "kunci-rahasia", client=client)


class AlwaysFailing:
    def __init__(self, error=TransientServiceError):
        self.calls = 0
        self.error = error

    def publish(self, event, payload, rooms=None):
        self.calls += 1
        raise self.error("down")


def make_resilient(inner):
    log = InMemoryEventLogger()
    caller = ResilientCaller("realtime_publisher", log, RetryPolicy(max_retries=2, base_delay=0),
                             sleep=lambda s: None)
    return ResilientPublisher(inner, caller), log


def test_http_publisher_sends_event_with_internal_key():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["key"] = request.headers["X-Internal-Key"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"ok": True})

    http_publisher(handler).publish("notification", {"message": "hai"}, rooms=["user:7"])
    assert seen["url"] == "http://ws.test/internal/events"
    assert seen["key"] == "kunci-rahasia"
    assert seen["body"] == {"event": "notification", "payload": {"message": "hai"}, "rooms": ["user:7"]}


@pytest.mark.parametrize("status,error", [
    (500, TransientServiceError), (503, TransientServiceError),
    (401, PermanentServiceError), (400, PermanentServiceError),
])
def test_http_status_is_mapped_to_error_type(status, error):
    publisher = http_publisher(lambda request: httpx.Response(status))
    with pytest.raises(error):
        publisher.publish("notification", {})


def test_connection_failure_is_transient():
    def handler(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(TransientServiceError):
        http_publisher(handler).publish("notification", {})


def test_resilient_publisher_retries_then_falls_back_without_raising():
    inner = AlwaysFailing()
    publisher, log = make_resilient(inner)
    publisher.publish("notification", {"message": "x"})          # tidak boleh melempar error
    assert inner.calls == 3                                       # 1 awal + 2 retry
    assert [r["status"] for r in log.records] == ["failed", "failed", "failed", "fallback_success"]


def test_resilient_publisher_swallows_unexpected_errors():
    publisher, _ = make_resilient(AlwaysFailing(RuntimeError))
    publisher.publish("notification", {})


def test_realtime_notifier_targets_user_room():
    inner = InMemoryPublisher()
    RealtimeNotifier(inner).notify(7, "Pendaftaran berhasil")
    event = inner.events[0]
    assert event["event"] == "notification" and event["rooms"] == ["user:7"]
    assert event["payload"]["message"] == "Pendaftaran berhasil"


def test_factory_without_config_returns_null_publisher(monkeypatch):
    monkeypatch.delenv("WS_SERVER_URL", raising=False)
    monkeypatch.delenv("INTERNAL_API_KEY", raising=False)
    assert isinstance(build_publisher(InMemoryEventLogger()), NullPublisher)


def test_factory_with_config_returns_resilient_publisher(monkeypatch):
    monkeypatch.setenv("WS_SERVER_URL", "http://localhost:4000")
    monkeypatch.setenv("INTERNAL_API_KEY", "kunci")
    assert isinstance(build_publisher(InMemoryEventLogger()), ResilientPublisher)