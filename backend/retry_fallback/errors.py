class ServiceError(Exception):
    """Basis kegagalan layanan pendukung."""


class TransientServiceError(ServiceError):
    """Kegagalan sementara (timeout, layanan sibuk, output rusak): layak dicoba ulang."""


class PermanentServiceError(ServiceError):
    """Kegagalan permanen (kredensial salah, request ditolak): percuma dicoba ulang."""