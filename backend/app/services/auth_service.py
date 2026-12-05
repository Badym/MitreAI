from datetime import timedelta

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    MAX_PASSWORD_LENGTH,
    TokenClaims,
    create_access_token,
    read_token,
    verify_password,
)
from app.models.common import utc_now
from app.models.user import User, UserRole, normalize_email
from app.repositories.user_repository import UserRepository
from app.services.user_service import UserService

INVALID_CREDENTIALS = "Nieprawidłowy e-mail lub hasło"
INVALID_SESSION = "Sesja wygasła lub jest nieprawidłowa"


class AuthService:
    def __init__(
        self, users: UserRepository, user_service: UserService, settings: Settings
    ) -> None:
        self._users = users
        self._user_service = user_service
        self._secret = settings.jwt_secret.get_secret_value()
        self._token_lifetime = timedelta(minutes=settings.jwt_expire_minutes)
        self._registration_enabled = settings.registration_enabled

    @property
    def registration_enabled(self) -> bool:
        return self._registration_enabled

    async def login(self, email: str, password: str) -> str:
        if len(password) > MAX_PASSWORD_LENGTH:
            raise AuthenticationError(INVALID_CREDENTIALS)

        user = await self._users.get_by_email(normalize_email(email))
        password_hash = user.password_hash if user else DUMMY_PASSWORD_HASH
        password_matches = await verify_password(password, password_hash)

        if user is None or not password_matches:
            raise AuthenticationError(INVALID_CREDENTIALS)
        if not user.is_active:
            raise AuthenticationError("Konto jest nieaktywne")

        return await self._issue_token(user)

    async def register(self, email: str, password: str, display_name: str) -> str:
        if not self._registration_enabled:
            raise PermissionDeniedError(
                "Rejestracja jest wyłączona. Konto może założyć administrator."
            )

        user = await self._user_service.create_user(
            email, password, display_name, role=UserRole.USER
        )
        return await self._issue_token(user)

    async def get_user_by_token(self, token: str) -> User:
        claims = read_token(token, self._secret)
        user = await self._users.get_by_id(claims.subject) if claims else None

        if claims is None or user is None:
            raise AuthenticationError(INVALID_SESSION)
        if not user.is_active or user.token_version != claims.version:
            raise AuthenticationError(INVALID_SESSION)
        return user

    async def _issue_token(self, user: User) -> str:
        # Wersja z chwili sprawdzenia hasła: po zmianie hasła w międzyczasie token jest nieważny.
        claims = TokenClaims(subject=str(user.id), version=user.token_version)
        await self._users.record_login(user.id, utc_now())
        return create_access_token(claims, self._secret, self._token_lifetime)
