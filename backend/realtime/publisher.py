import logging
from abc import ABC, abstractmethod

import httpx

from business_logic.notifier import INotifier
from retry_fallback.caller import ResilientCaller
from retry_fallback.errors import PermanentServiceError, TransientServiceError
from retry_fallback.event_log import utc_now_iso

logger = logging.getLogger("battlehub")


class IEventPublisher(ABC):
    @abstractmethod
    def publish(self, event: str, payload: dict, rooms: list[str] | None = None) -> None:
        ...


class NullPublisher(IEventPublisher):
    """Dipakai bila server real-time belum dikonfigurasi."""

    def publish(self, event, payload, rooms=None) -> None:
        return None


class InMemoryPublisher(IEventPublisher):
    """Dipakai di tes: menyimpan event yang dikirim."""

    def __init__(self):
        self.events: list[dict] = []

    def publish(self, event, payload, rooms=None) -> None:
        self.events.append({"event": event, "payload": payload, "rooms": list(rooms or [])})


class HttpEventPublisher(IEventPublisher):
    def __init__(self, base_url: str, api_key: str, timeout: float = 1.0, client: httpx.Client | None = None):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.client = client or httpx.Client(timeout=timeout)

    def publish(self, event, payload, rooms=None) -> None:
        try:
            response = self.client.post(
                f"{self.base_url}/internal/events",
                json={"event": event, "payload": payload, "rooms": rooms or []},
                headers={"X-Internal-Key": self.api_key},
            )
        except httpx.HTTPError as exc:
            raise TransientServiceError(
                f"Server real-time tidak dapat dihubungi ({type(exc).__name__})") from exc
        if response.status_code >= 500:
            raise TransientServiceError(f"Server real-time error {response.status_code}")
        if response.status_code >= 400:
            raise PermanentServiceError(f"Server real-time menolak event ({response.status_code})")


class ResilientPublisher(IEventPublisher):
    """Retry + fallback (event dilewati). Data tetap aman di database, klien bisa refetch."""

    def __init__(self, inner, caller: ResilientCaller):
        self.inner = inner
        self.caller = caller

    def publish(self, event, payload, rooms=None) -> None:
        try:
            self.caller.call(lambda: self.inner.publish(event, payload, rooms), fallback=lambda: None)
        except Exception:
            logger.exception("Gagal mengirim event real-time")   # tidak boleh merusak request API


class RealtimeNotifier(INotifier):
    """INotifier pengganti ConsoleNotifier: notifikasi dikirim real-time ke user (DIP)."""

    def __init__(self, publisher: IEventPublisher):
        self.publisher = publisher

    def notify(self, user_id: int, message: str) -> None:
        self.publisher.publish("notification", {"message": message, "timestamp": utc_now_iso()},
                               rooms=[f"user:{user_id}"])