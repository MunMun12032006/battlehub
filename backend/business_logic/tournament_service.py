from business_logic.exceptions import (
    BusinessRuleError, DuplicateRegistrationError, InvalidInputError,
    InvalidStatusTransitionError, NotFoundError, PermissionDeniedError,
    RegistrationClosedError, ResultAlreadyVerifiedError, TournamentFullError,
)
from business_logic.formats import get_format
from business_logic.notifier import INotifier
from business_logic.scoring import get_scoring
from business_logic.scoring.base import ScoreEntry
from models import Match, MatchResult, Registration, Tournament

# start_tournament menangani open/check_in -> ongoing
ALLOWED_TRANSITIONS = {
    "draft": {"open"},
    "open": {"check_in"},
    "check_in": set(),
    "ongoing": {"finished"},
    "finished": set(),
}


class TournamentService:
    """Aturan bisnis turnamen. Bergantung pada abstraksi, bukan implementasi konkret (DIP)."""

    def __init__(self, repo, notifier: INotifier,
                 format_resolver=get_format, scoring_resolver=get_scoring):
        self.repo = repo
        self.notifier = notifier
        self.format_resolver = format_resolver
        self.scoring_resolver = scoring_resolver

    # ---------- helper ----------
    def _get_tournament(self, tournament_id: int) -> Tournament:
        t = self.repo.get_tournament(tournament_id)
        if t is None:
            raise NotFoundError(f"Turnamen {tournament_id} tidak ditemukan")
        return t

    def _get_match(self, match_id: int) -> Match:
        m = self.repo.get_match(match_id)
        if m is None:
            raise NotFoundError(f"Match {match_id} tidak ditemukan")
        return m

    @staticmethod
    def _require_organizer(tournament: Tournament, actor_id: int) -> None:
        if tournament.organizer_id != actor_id:
            raise PermissionDeniedError("Hanya organizer turnamen ini yang boleh melakukan aksi tersebut")

    def _points_for(self, tournament: Tournament, match: Match, s1: int, s2: int) -> dict:
        game = self.repo.get_game(tournament.game_id)
        strategy = self.scoring_resolver(game.scoring_type, game)
        return strategy.compute_points(
            [ScoreEntry(match.player1_id, s1), ScoreEntry(match.player2_id, s2)])

    def _advance_winner(self, match: Match, winner_id: int) -> None:
        if match.next_match_id is None:
            return
        nxt = self.repo.get_match(match.next_match_id)
        if match.match_number % 2 == 1:
            nxt.player1_id = winner_id
        else:
            nxt.player2_id = winner_id

    # ---------- use case ----------
    def create_tournament(self, organizer_id: int, game_id: int, name: str, format_name: str,
                          max_participants: int, description: str | None = None,
                          rules: str | None = None) -> Tournament:
        name = (name or "").strip()
        if len(name) < 3:                                   # aturan bisnis 1
            raise InvalidInputError("Nama turnamen minimal 3 karakter")
        if max_participants < 2:
            raise InvalidInputError("Slot peserta minimal 2")
        organizer = self.repo.get_user(organizer_id)
        if organizer is None:
            raise NotFoundError("Pengguna tidak ditemukan")
        if organizer.role not in ("organizer", "admin"):
            raise PermissionDeniedError("Hanya organizer yang boleh membuat turnamen")
        if self.repo.get_game(game_id) is None:
            raise NotFoundError(f"Game {game_id} tidak ditemukan")
        self.format_resolver(format_name)                   # validasi nama format

        t = Tournament(name=name, description=description, rules=rules, game_id=game_id,
                       organizer_id=organizer_id, format=format_name,
                       max_participants=max_participants)
        self.repo.add(t)
        self.repo.commit()
        return t

    def change_status(self, tournament_id: int, actor_id: int, new_status: str) -> Tournament:
        t = self._get_tournament(tournament_id)
        self._require_organizer(t, actor_id)
        if new_status not in ALLOWED_TRANSITIONS.get(t.status, set()):
            raise InvalidStatusTransitionError(
                f"Status tidak bisa berubah dari '{t.status}' ke '{new_status}'")
        t.status = new_status
        self.repo.commit()
        return t

    def register(self, tournament_id: int, user_id: int, in_game_id: str | None = None) -> Registration:
        t = self._get_tournament(tournament_id)
        if t.status != "open":                              # aturan bisnis 2
            raise RegistrationClosedError("Pendaftaran belum dibuka atau sudah ditutup")
        if self.repo.get_user(user_id) is None:
            raise NotFoundError("Pengguna tidak ditemukan")
        if self.repo.find_registration(t.id, user_id):
            raise DuplicateRegistrationError("Kamu sudah terdaftar di turnamen ini")
        if self.repo.count_registrations(t.id) >= t.max_participants:   # aturan bisnis 3
            raise TournamentFullError("Slot turnamen sudah penuh")

        in_game_id = (in_game_id or "").strip() or None
        reg = self.repo.add(Registration(tournament_id=t.id, user_id=user_id, in_game_id=in_game_id))
        self.repo.commit()
        self.notifier.notify(user_id, f"Pendaftaran ke turnamen '{t.name}' berhasil")
        return reg

    def start_tournament(self, tournament_id: int, actor_id: int) -> Tournament:
        t = self._get_tournament(tournament_id)
        self._require_organizer(t, actor_id)
        if t.status not in ("open", "check_in"):
            raise InvalidStatusTransitionError("Turnamen hanya bisa dimulai dari status open atau check_in")
        registrations = self.repo.list_registrations(t.id)
        if len(registrations) < 2:
            raise BusinessRuleError("Minimal 2 peserta untuk memulai turnamen")

        plans = self.format_resolver(t.format).generate_matches([r.user_id for r in registrations])

        created = {}
        for plan in plans:
            match = Match(tournament_id=t.id, round_number=plan.round_number,
                          match_number=plan.match_number,
                          player1_id=plan.player1_id, player2_id=plan.player2_id)
            self.repo.add(match)
            created[(plan.round_number, plan.match_number)] = match
        for plan in plans:                                   # sambungkan ke ronde berikutnya
            if plan.next_match_number is not None:
                created[(plan.round_number, plan.match_number)].next_match_id = \
                    created[(plan.round_number + 1, plan.next_match_number)].id

        for match in created.values():                       # bye: lolos otomatis
            if (match.player1_id is None) != (match.player2_id is None):
                winner = match.player1_id or match.player2_id
                match.winner_id = winner
                match.status = "verified"
                self._advance_winner(match, winner)

        t.status = "ongoing"
        self.repo.commit()
        for r in registrations:
            self.notifier.notify(r.user_id, f"Turnamen '{t.name}' dimulai")
        return t

    def report_result(self, match_id: int, reporter_id: int, score_p1: int, score_p2: int,
                      evidence_url: str | None = None) -> MatchResult:
        match = self._get_match(match_id)
        if match.status == "verified":                       # aturan bisnis 4
            raise ResultAlreadyVerifiedError("Hasil sudah diverifikasi dan tidak bisa diubah")
        t = self._get_tournament(match.tournament_id)
        if t.status != "ongoing":
            raise BusinessRuleError("Turnamen belum berjalan")
        if reporter_id not in (match.player1_id, match.player2_id):
            raise PermissionDeniedError("Hanya peserta pertandingan yang boleh melaporkan hasil")
        if match.player1_id is None or match.player2_id is None:
            raise BusinessRuleError("Lawan belum ditentukan")

        self._points_for(t, match, score_p1, score_p2)       # validasi skor lewat strategy

        result = self.repo.add(MatchResult(match_id=match.id, reported_by=reporter_id,
                                           score_p1=score_p1, score_p2=score_p2,
                                           evidence_url=evidence_url))
        match.status = "reported"
        self.repo.commit()
        self.notifier.notify(t.organizer_id, f"Hasil match #{match.id} menunggu verifikasi")
        return result

    def verify_result(self, match_id: int, actor_id: int) -> Match:
        match = self._get_match(match_id)
        t = self._get_tournament(match.tournament_id)
        self._require_organizer(t, actor_id)
        if match.status == "verified":
            raise ResultAlreadyVerifiedError("Hasil sudah diverifikasi")
        result = self.repo.latest_result(match.id)
        if result is None:
            raise BusinessRuleError("Belum ada laporan hasil untuk match ini")

        points = self._points_for(t, match, result.score_p1, result.score_p2)
        winner = max(points, key=points.get)

        match.winner_id = winner
        match.status = "verified"
        result.verified = True
        result.verified_by = actor_id
        self._advance_winner(match, winner)
        self.repo.commit()
        for pid in (match.player1_id, match.player2_id):
            self.notifier.notify(pid, f"Hasil match #{match.id} telah diverifikasi")
        return match
    
    # ---------- query ----------
    def get_tournament(self, tournament_id: int) -> Tournament:
        return self._get_tournament(tournament_id)

    def list_tournaments(self):
        return self.repo.list_tournaments()

    def count_participants(self, tournament_id: int) -> int:
        return self.repo.count_registrations(tournament_id)

    def list_registrations(self, tournament_id: int):
        self._get_tournament(tournament_id)
        return self.repo.list_registrations(tournament_id)

    def list_matches(self, tournament_id: int):
        self._get_tournament(tournament_id)
        return self.repo.list_matches(tournament_id)

    # ---------- update / delete ----------
    def update_tournament(self, tournament_id: int, actor_id: int, changes: dict) -> Tournament:
        t = self._get_tournament(tournament_id)
        self._require_organizer(t, actor_id)
        if t.status not in ("draft", "open"):
            raise BusinessRuleError("Turnamen yang sudah berjalan tidak bisa diubah")

        if "name" in changes:
            name = (changes["name"] or "").strip()
            if len(name) < 3:
                raise InvalidInputError("Nama turnamen minimal 3 karakter")
            t.name = name
        if "max_participants" in changes:
            new_max = changes["max_participants"]
            if new_max is None or new_max < max(2, self.repo.count_registrations(t.id)):
                raise InvalidInputError("Slot tidak boleh kurang dari jumlah peserta terdaftar")
            t.max_participants = new_max
        for field in ("description", "rules"):
            if field in changes:
                setattr(t, field, changes[field])
        self.repo.commit()
        return t

    def delete_tournament(self, tournament_id: int, actor_id: int) -> None:
        t = self._get_tournament(tournament_id)
        self._require_organizer(t, actor_id)
        if t.status != "draft":
            raise BusinessRuleError("Hanya turnamen berstatus draft yang bisa dihapus")
        self.repo.delete(t)
        self.repo.commit()

    # ---------- battle royale ----------
    def record_battle_royale_round(self, match_id: int, actor_id: int, entries: list[dict]) -> list[dict]:
        match = self._get_match(match_id)
        t = self._get_tournament(match.tournament_id)
        self._require_organizer(t, actor_id)
        if t.format != "battle_royale_points":
            raise BusinessRuleError("Endpoint ini hanya untuk format battle_royale_points")
        if t.status != "ongoing":
            raise BusinessRuleError("Turnamen belum berjalan")
        if match.status == "verified":
            raise ResultAlreadyVerifiedError("Hasil ronde ini sudah tercatat dan tidak bisa diubah")

        registered = {r.user_id for r in self.repo.list_registrations(t.id)}
        ids = [e["participant_id"] for e in entries]
        if len(ids) != len(set(ids)) or set(ids) != registered:
            raise InvalidInputError("Semua peserta terdaftar harus muncul tepat satu kali")
        placements = [e["placement"] for e in entries]
        if len(placements) != len(set(placements)):
            raise InvalidInputError("Placement tidak boleh ada yang sama")

        game = self.repo.get_game(t.game_id)
        strategy = self.scoring_resolver("battle_royale_points", game)
        points = strategy.compute_points([
            ScoreEntry(e["participant_id"], placement=e["placement"], kills=e["kills"])
            for e in entries])

        standings = sorted(
            ({"participant_id": e["participant_id"], "placement": e["placement"],
              "kills": e["kills"], "points": points[e["participant_id"]]} for e in entries),
            key=lambda row: -row["points"])

        self.repo.add(MatchResult(match_id=match.id, reported_by=actor_id,
                                  details={"entries": standings},
                                  verified=True, verified_by=actor_id))
        match.status = "verified"
        self.repo.commit()
        for pid in ids:
            self.notifier.notify(pid, f"Hasil ronde {match.round_number} turnamen '{t.name}' tersedia")
        return standings

    # ---------- leaderboard & laporan ----------
    def leaderboard(self, tournament_id: int) -> list[dict]:
        t = self._get_tournament(tournament_id)
        stats: dict[int, dict] = {}

        def row(pid: int) -> dict:
            return stats.setdefault(pid, {"user_id": pid, "played": 0, "wins": 0, "points": 0})

        for m in self.repo.list_matches(t.id):
            if m.status != "verified":
                continue
            if t.format == "battle_royale_points":
                result = self.repo.latest_result(m.id)
                entries = (result.details or {}).get("entries", []) if result else []
                for e in entries:
                    r = row(e["participant_id"])
                    r["played"] += 1
                    r["points"] += e["points"]
                    if e["placement"] == 1:
                        r["wins"] += 1
            elif m.player1_id and m.player2_id:          # bye tidak dihitung
                for pid in (m.player1_id, m.player2_id):
                    row(pid)["played"] += 1
                winner = row(m.winner_id)
                winner["wins"] += 1
                winner["points"] += 1

        rows = sorted(stats.values(), key=lambda r: (-r["points"], -r["wins"], r["played"]))
        for rank, r in enumerate(rows, start=1):
            r["rank"] = rank
            r["username"] = self.repo.get_user(r["user_id"]).username
        return rows

    def report_data(self, tournament_id: int) -> dict:
        t = self._get_tournament(tournament_id)
        matches = self.repo.list_matches(t.id)
        return {
            "name": t.name,
            "status": t.status,
            "participants": self.repo.count_registrations(t.id),
            "matches_verified": sum(1 for m in matches if m.status == "verified"),
            "matches_total": len(matches),
        }
        
    def get_match(self, match_id: int) -> Match:
        return self._get_match(match_id)