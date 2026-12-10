"""Errores de dominio: la capa de servicios los lanza y un único manejador los convierte en respuestas HTTP."""


class DomainError(Exception):
    status_code = 400

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class NotFoundError(DomainError):
    status_code = 404


class ConflictError(DomainError):
    status_code = 409


class UnprocessableError(DomainError):
    status_code = 422


class TooManyRequestsError(DomainError):
    status_code = 429
