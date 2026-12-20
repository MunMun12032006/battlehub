from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class ScoreEntry:
    participant_id: int
    score: int = 0
    placement: int | None = None
    kills: int = 0


class IScoringStrategy(ABC):
    @abstractmethod
    def compute_points(self, entries: list[ScoreEntry]) -> dict[int, int]:
        """Kontrak: kembalikan {participant_id: poin}. Poin lebih besar = lebih baik."""