from business_logic.exceptions import InvalidInputError
from business_logic.formats.base import ITournamentFormat, MatchPlan


class SingleEliminationFormat(ITournamentFormat):
    name = "single_elimination"

    def generate_matches(self, participant_ids: list[int]) -> list[MatchPlan]:
        n = len(participant_ids)
        if n < 2:
            raise InvalidInputError("Minimal 2 peserta untuk membuat bracket")

        size = 1 << (n - 1).bit_length()          # pangkat 2 terdekat
        total_rounds = size.bit_length() - 1
        byes = size - n

        # peserta teratas dapat bye, sisanya dipasangkan berurutan
        pairs = [(p, None) for p in participant_ids[:byes]]
        rest = participant_ids[byes:]
        pairs += [(rest[i], rest[i + 1]) for i in range(0, len(rest), 2)]

        plans = []
        for r in range(1, total_rounds + 1):
            for m in range(1, size // (2 ** r) + 1):
                p1, p2 = pairs[m - 1] if r == 1 else (None, None)
                nxt = (m + 1) // 2 if r < total_rounds else None
                plans.append(MatchPlan(r, m, p1, p2, nxt))
        return plans


class RoundRobinFormat(ITournamentFormat):
    name = "round_robin"

    def generate_matches(self, participant_ids: list[int]) -> list[MatchPlan]:
        if len(participant_ids) < 2:
            raise InvalidInputError("Minimal 2 peserta untuk round robin")

        players = list(participant_ids)
        if len(players) % 2:
            players.append(None)                   # None = libur
        n = len(players)

        plans = []
        for r in range(1, n):                      # circle method
            match_no = 1
            for i in range(n // 2):
                a, b = players[i], players[n - 1 - i]
                if a is None or b is None:
                    continue
                plans.append(MatchPlan(r, match_no, a, b))
                match_no += 1
            players = [players[0]] + [players[-1]] + players[1:-1]
        return plans


class BattleRoyalePointsFormat(ITournamentFormat):
    name = "battle_royale_points"

    def __init__(self, total_rounds: int = 3):
        self.total_rounds = total_rounds

    def generate_matches(self, participant_ids: list[int]) -> list[MatchPlan]:
        if len(participant_ids) < 2:
            raise InvalidInputError("Minimal 2 peserta untuk battle royale")
        # satu "lobby" per ronde, semua peserta ikut
        return [MatchPlan(r, 1) for r in range(1, self.total_rounds + 1)]