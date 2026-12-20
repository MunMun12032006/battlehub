from business_logic.exceptions import (
    BusinessRuleError, InvalidInputError, NotFoundError, PermissionDeniedError, RateLimitError,
)
from models import ChatMessage

MAX_LENGTH = 500
RATE_LIMIT = 5              # pesan
RATE_WINDOW_SECONDS = 10    # per jendela waktu


class ChatService:
    def __init__(self, repo, chat_repo):
        self.repo = repo              # TournamentRepository (lookup match/turnamen)
        self.chat_repo = chat_repo

    def _participants(self, tournament, match) -> set[int]:
        if tournament.format == "battle_royale_points":
            return {r.user_id for r in self.repo.list_registrations(tournament.id)}
        return {pid for pid in (match.player1_id, match.player2_id) if pid is not None}

    def _check_access(self, match_id: int, user_id: int):
        match = self.repo.get_match(match_id)
        if match is None:
            raise NotFoundError(f"Match {match_id} tidak ditemukan")
        tournament = self.repo.get_tournament(match.tournament_id)
        allowed = self._participants(tournament, match) | {tournament.organizer_id}
        if user_id not in allowed:
            raise PermissionDeniedError("Hanya peserta pertandingan dan organizer yang boleh mengakses chat ini")
        return match

    @staticmethod
    def _to_dict(message: ChatMessage) -> dict:
        return {"id": message.id, "match_id": message.match_id, "sender_id": message.sender_id,
                "sender_username": message.sender.username, "content": message.content,
                "created_at": message.created_at}

    def list_messages(self, match_id: int, user_id: int, limit: int = 50) -> list[dict]:
        self._check_access(match_id, user_id)
        return [self._to_dict(m) for m in self.chat_repo.list_for_match(match_id, limit)]

    def send_message(self, match_id: int, user_id: int, content: str) -> dict:
        match = self._check_access(match_id, user_id)
        if match.status == "verified":                                       # aturan bisnis 1
            raise BusinessRuleError("Chat ditutup karena hasil pertandingan sudah diverifikasi")
        content = (content or "").strip()
        if not content:                                                      # aturan bisnis 2
            raise InvalidInputError("Pesan tidak boleh kosong")
        if len(content) > MAX_LENGTH:
            raise InvalidInputError(f"Pesan maksimal {MAX_LENGTH} karakter")
        if self.chat_repo.count_recent_by_sender(user_id, RATE_WINDOW_SECONDS) >= RATE_LIMIT:   # aturan bisnis 3
            raise RateLimitError("Terlalu banyak pesan. Tunggu beberapa detik lalu coba lagi")

        message = self.chat_repo.add(ChatMessage(match_id=match_id, sender_id=user_id, content=content))
        self.chat_repo.commit()
        return self._to_dict(message)