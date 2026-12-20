from abc import ABC, abstractmethod
from collections import Counter

from audit_log.log_entry import LogEntry


class ILogTracker(ABC):
    @abstractmethod
    def record_log(self, entry: LogEntry) -> None:
        ...

    @abstractmethod
    def get_frequency_by_status(self) -> Counter:
        ...

    @abstractmethod
    def get_total_requests(self) -> int:
        ...

    @abstractmethod
    def get_endpoints_by_status(self) -> dict:
        ...

    @abstractmethod
    def get_unique_ip_count(self) -> int:
        ...

    @abstractmethod
    def get_history(self) -> list:
        ...