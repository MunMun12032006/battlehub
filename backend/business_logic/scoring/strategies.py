from business_logic.exceptions import InvalidInputError
from business_logic.scoring.base import IScoringStrategy, ScoreEntry

DEFAULT_POINTS_CONFIG = {"placement": [12, 9, 8, 7, 6, 5, 4, 3, 2, 1], "per_kill": 1}


class WinLossScoring(IScoringStrategy):
    def compute_points(self, entries: list[ScoreEntry]) -> dict[int, int]:
        if len(entries) != 2:
            raise InvalidInputError("Win/loss membutuhkan tepat 2 peserta")
        a, b = entries
        if a.score < 0 or b.score < 0:
            raise InvalidInputError("Skor tidak boleh negatif")
        if a.score == b.score:
            raise InvalidInputError("Hasil seri tidak diperbolehkan")
        return {a.participant_id: a.score, b.participant_id: b.score}


class RoundScoring(IScoringStrategy):
    def __init__(self, best_of: int = 3):
        if best_of < 1 or best_of % 2 == 0:
            raise InvalidInputError("Best-of harus bilangan ganjil")
        self.best_of = best_of
        self.wins_needed = best_of // 2 + 1

    def compute_points(self, entries: list[ScoreEntry]) -> dict[int, int]:
        if len(entries) != 2:
            raise InvalidInputError("Round score membutuhkan tepat 2 peserta")
        a, b = entries
        high, low = max(a.score, b.score), min(a.score, b.score)
        if low < 0 or high != self.wins_needed or low >= self.wins_needed:
            raise InvalidInputError(
                f"Untuk Bo{self.best_of}, pemenang harus mencapai {self.wins_needed} ronde"
            )
        return {a.participant_id: a.score, b.participant_id: b.score}


class PlacementPointsScoring(IScoringStrategy):
    def __init__(self, config: dict | None = None):
        config = config or DEFAULT_POINTS_CONFIG
        self.placement_points = config["placement"]
        self.per_kill = config.get("per_kill", 0)

    def compute_points(self, entries: list[ScoreEntry]) -> dict[int, int]:
        points = {}
        for e in entries:
            if e.placement is None or e.placement < 1 or e.kills < 0:
                raise InvalidInputError("Placement (>=1) dan kills (>=0) harus valid")
            idx = e.placement - 1
            base = self.placement_points[idx] if idx < len(self.placement_points) else 0
            points[e.participant_id] = base + e.kills * self.per_kill
        return points