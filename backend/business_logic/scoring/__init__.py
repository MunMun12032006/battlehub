from business_logic.exceptions import InvalidInputError
from business_logic.scoring.base import IScoringStrategy, ScoreEntry  # noqa: F401
from business_logic.scoring.strategies import (
    PlacementPointsScoring,
    RoundScoring,
    WinLossScoring,
)

SCORING_BUILDERS = {
    "win_loss": lambda game: WinLossScoring(),
    "round_score": lambda game: RoundScoring(game.default_best_of),
    "battle_royale_points": lambda game: PlacementPointsScoring(game.points_config),
}


def get_scoring(scoring_type: str, game) -> IScoringStrategy:
    builder = SCORING_BUILDERS.get(scoring_type)
    if builder is None:
        raise InvalidInputError(f"Tipe scoring '{scoring_type}' tidak dikenal")
    return builder(game)