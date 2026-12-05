import logging
from typing import Any

from app.core.exceptions import ConflictError, EmailTakenError, NotFoundError
from app.core.security import hash_password
from app.models.user import User, UserRole, normalize_email
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserUpdateRequest

logger = logging.getLogger(__name__)


class UserService:
    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def create_user(
        self,
        email: str,
        password: str,
        display_name: str,
        role: UserRole = UserRole.USER,
    ) -> User:
        email = normalize_email(email)
        if await self._users.get_by_email(email) is not None:
            raise EmailTakenError()

        user = User(
            email=email,
            password_hash=await hash_password(password),
            display_name=display_name,
            role=role,
        )
        return await self._users.create(user)

    async def list_users(self) -> list[User]:
        return await self._users.list_all()

    async def get_user(self, user_id: str) -> User:
        user = await self._users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("Nie znaleziono użytkownika")
        return user

    async def update_user(
        self, user_id: str, changes: UserUpdateRequest, acting_admin: User
    ) -> User:
        user = await self.get_user(user_id)
        if user.id == acting_admin.id:
            self._protect_own_admin_access(changes)

        fields: dict[str, Any] = changes.model_dump(exclude_none=True, exclude={"password"})
        if changes.password is not None:
            fields["password_hash"] = await hash_password(changes.password)

        # Nowe hasło zwiększa token_version, więc wcześniej wydane tokeny przestają działać.
        updated = await self._users.update_fields(
            user.id, fields, new_token_version=changes.password is not None
        )
        if updated is None:
            raise NotFoundError("Nie znaleziono użytkownika")
        return updated

    async def ensure_admin_exists(self, email: str | None, password: str | None) -> None:
        if await self._users.exists_active_admin():
            return
        if not email or not password:
            logger.warning(
                "Brak aktywnego administratora. Ustaw ADMIN_EMAIL i ADMIN_PASSWORD w .env"
            )
            return

        try:
            await self.create_user(
                email, password, display_name="Administrator", role=UserRole.ADMIN
            )
        except EmailTakenError:
            logger.warning(
                "Brak aktywnego administratora, a adres %s z ADMIN_EMAIL ma już konto. "
                "Nadaj temu kontu rolę admin w bazie albo ustaw inny ADMIN_EMAIL.",
                normalize_email(email),
            )
            return
        logger.info("Utworzono konto administratora %s", normalize_email(email))

    @staticmethod
    def _protect_own_admin_access(changes: UserUpdateRequest) -> None:
        loses_admin_role = changes.role is not None and changes.role != UserRole.ADMIN
        if changes.is_active is False or loses_admin_role:
            raise ConflictError(
                "Nie możesz zablokować własnego konta ani odebrać sobie roli administratora"
            )
