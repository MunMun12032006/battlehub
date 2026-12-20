from collections import Counter, defaultdict

from audit_log.interfaces import ILogTracker
from audit_log.log_entry import LogEntry


class MemoryLogTracker(ILogTracker):
    def __init__(self):
        self._status_counter = Counter()            # frekuensi per status code
        self._endpoints_by_status = defaultdict(list)  # status -> daftar endpoint
        self._unique_ips = set()                    # IP unik
        self._history = []                          # riwayat entry berurutan

    def record_log(self, entry: LogEntry) -> None:
        if not isinstance(entry.status_code, int):
            raise ValueError("status_code harus integer")
        self._status_counter[entry.status_code] += 1
        self._endpoints_by_status[entry.status_code].append(entry.endpoint)
        self._unique_ips.add(entry.ip_address)
        self._history.append(entry)

    def get_frequency_by_status(self) -> Counter:
        return Counter(self._status_counter)

    def get_total_requests(self) -> int:
        return len(self._history)

    def get_endpoints_by_status(self) -> dict:
        return {k: list(v) for k, v in self._endpoints_by_status.items()}

    def get_unique_ip_count(self) -> int:
        return len(self._unique_ips)

    def get_history(self) -> list:
        return list(self._history)