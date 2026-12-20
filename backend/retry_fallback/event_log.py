import json
import os
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def default_log_path() -> Path:
    log_dir = os.getenv("LOG_DIR")
    base = Path(log_dir) if log_dir else Path(__file__).resolve().parents[2] / "logs"
    return base / "retry_fallback.jsonl"


class IEventLogger(ABC):
    @abstractmethod
    def log(self, record: dict) -> None:
        ...


class JsonFileLogger(IEventLogger):
    """Satu baris JSON per kejadian (JSON Lines)."""

    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def log(self, record: dict) -> None:
        line = json.dumps(record, ensure_ascii=False)
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")


class InMemoryEventLogger(IEventLogger):
    def __init__(self):
        self.records: list[dict] = []

    def log(self, record: dict) -> None:
        self.records.append(dict(record))