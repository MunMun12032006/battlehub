class DomainError(Exception):
    """Basis semua error domain (bukan error sistem)."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class InvalidInputError(DomainError):
    """Kesalahan validasi."""


class NotFoundError(DomainError):
    """Data tidak ditemukan."""


class PermissionDeniedError(DomainError):
    """Tidak punya hak akses."""


class BusinessRuleError(DomainError):
    """Pelanggaran aturan bisnis."""


class TournamentFullError(BusinessRuleError):
    pass


class RegistrationClosedError(BusinessRuleError):
    pass


class DuplicateRegistrationError(BusinessRuleError):
    pass


class InvalidStatusTransitionError(BusinessRuleError):
    pass


class ResultAlreadyVerifiedError(BusinessRuleError):
    pass

class AuthenticationError(DomainError):
    """Token atau kredensial tidak valid."""


class DuplicateUserError(BusinessRuleError):
    pass


class EvaluationOutputError(DomainError):
    """Output AI Evaluator tidak sesuai skema dan ditolak."""

class ServiceUnavailableError(DomainError):
    """Layanan dan cadangannya tidak tersedia."""
    
class RateLimitError(DomainError):
    """Terlalu banyak permintaan dalam waktu singkat."""