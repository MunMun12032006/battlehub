from dataclasses import dataclass


@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int = 3          # retry SETELAH percobaan awal, maksimal 3
    base_delay: float = 0.5
    factor: float = 2.0
    max_delay: float = 8.0

    def __post_init__(self):
        if not 0 <= self.max_retries <= 3:
            raise ValueError("max_retries harus antara 0 dan 3")
        if self.base_delay < 0 or self.factor < 1 or self.max_delay < 0:
            raise ValueError("Parameter backoff tidak valid")

    def delay_for(self, retry_number: int) -> float:
        """Jeda sebelum retry ke-N (N mulai dari 1): base * factor^(N-1), dibatasi max_delay."""
        return min(self.base_delay * (self.factor ** (retry_number - 1)), self.max_delay)