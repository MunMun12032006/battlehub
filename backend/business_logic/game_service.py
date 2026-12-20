from business_logic.exceptions import BusinessRuleError, InvalidInputError, NotFoundError
from models import Game


class GameService:
    def __init__(self, repo):
        self.repo = repo

    def list_games(self):
        return self.repo.list_games()

    def get_game(self, game_id: int) -> Game:
        game = self.repo.get_game(game_id)
        if game is None:
            raise NotFoundError(f"Game {game_id} tidak ditemukan")
        return game

    def create_game(self, name: str, participant_type: str, team_size: int, scoring_type: str,
                    default_best_of: int, points_config: dict | None) -> Game:
        name = name.strip()
        if len(name) < 2:
            raise InvalidInputError("Nama game minimal 2 karakter")
        if self.repo.find_game_by_name(name):
            raise BusinessRuleError(f"Game '{name}' sudah terdaftar")
        game = Game(name=name, participant_type=participant_type, team_size=team_size,
                    scoring_type=scoring_type, default_best_of=default_best_of,
                    points_config=points_config)
        self.repo.add(game)
        self.repo.commit()
        return game