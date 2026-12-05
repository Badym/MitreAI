class AppError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    pass


class DataError(AppError):
    """Brak pliku z danymi ATT&CK, zła suma kontrolna albo nieobsługiwana wersja."""
