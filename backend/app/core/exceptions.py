class AppError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class AuthenticationError(AppError):
    pass


class PermissionDeniedError(AppError):
    pass


class NotFoundError(AppError):
    pass


class ConflictError(AppError):
    pass


class EmailTakenError(ConflictError):
    def __init__(self) -> None:
        super().__init__("Użytkownik o tym adresie e-mail już istnieje")


class InvalidRequestError(AppError):
    pass


class ModelUnavailableError(AppError):
    pass
