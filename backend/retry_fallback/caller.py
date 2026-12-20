import logging
import time
from dataclasses import dataclass
from typing import Callable, Generic, TypeVar

from business_logic.exceptions import ServiceUnavailableError
from retry_fallback.errors import PermanentServiceError, TransientServiceError
from retry_fallback.event_log import IEventLogger, utc_now_iso
from retry_fallback.policy import RetryPolicy

T = TypeVar("T")
logger = logging.getLogger("battlehub")


@dataclass(frozen=True)
class CallOutcome(Generic[T]):
    value: T
    used_fallback: bool
    attempts: int


class ResilientCaller:
    """Jalankan layanan dengan retry (exponential backoff), lalu fallback bila tetap gagal."""

    def __init__(self, service_name: str, event_logger: IEventLogger,
                 policy: RetryPolicy | None = None, sleep: Callable[[float], None] = time.sleep):
        self.service_name = service_name
        self.event_logger = event_logger
        self.policy = policy or RetryPolicy()
        self.sleep = sleep

    def _log(self, attempt: int, status: str, error: str | None = None,
             fallback_activated: bool = False, delay: float | None = None) -> None:
        record = {
            "timestamp": utc_now_iso(),
            "service": self.service_name,
            "attempt": attempt,
            "status": status,
            "error": error,
            "fallback_activated": fallback_activated,
        }
        if delay is not None:
            record["next_retry_in_seconds"] = delay
        try:
            self.event_logger.log(record)
        except Exception:
            logger.exception("Gagal menulis structured log")   # gagal log tidak boleh merusak proses

    def call(self, primary: Callable[[], T], fallback: Callable[[], T] | None = None) -> CallOutcome[T]:
        max_attempts = 1 + self.policy.max_retries
        last_error = "unknown"
        attempts = 0

        for attempt in range(1, max_attempts + 1):
            attempts = attempt
            try:
                value = primary()
            except TransientServiceError as exc:             # hanya kegagalan sementara yang di-retry
                last_error = str(exc)
                if attempt < max_attempts:
                    delay = self.policy.delay_for(attempt)
                    self._log(attempt, "failed", last_error, delay=delay)
                    self.sleep(delay)
                else:
                    self._log(attempt, "failed", last_error)
                continue
            except PermanentServiceError as exc:             # permanen: langsung berhenti
                last_error = str(exc)
                self._log(attempt, "failed_permanent", last_error)
                break
            else:
                self._log(attempt, "success")
                return CallOutcome(value, False, attempt)

        return self._use_fallback(fallback, attempts, last_error)

    def _use_fallback(self, fallback, attempts: int, last_error: str) -> CallOutcome:
        if fallback is None:
            raise ServiceUnavailableError(f"Layanan '{self.service_name}' sedang tidak tersedia")
        try:
            value = fallback()
        except Exception as exc:
            self._log(attempts, "fallback_failed", str(exc), fallback_activated=True)
            raise ServiceUnavailableError(
                f"Layanan '{self.service_name}' dan layanan cadangannya tidak tersedia") from exc
        self._log(attempts, "fallback_success", last_error, fallback_activated=True)
        return CallOutcome(value, True, attempts)