from collections import namedtuple

# Immutable: field tidak bisa diubah setelah dibuat
LogEntry = namedtuple("LogEntry", ["ip_address", "endpoint", "status_code"])