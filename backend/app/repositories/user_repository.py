from datetime import datetime
from typing import Any

from beanie import PydanticObjectId, UpdateResponse
from beanie.operators import Set
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.core.exceptions import EmailTakenError
from app.models.user import User, UserRole


class UserRepository:
    async def get_by_id(self, user_id: str) -> User | None:
        if not ObjectId.is_valid(user_id):
            return None
        return await User.get(PydanticObjectId(user_id))

    async def get_by_email(self, email: str) -> User | None:
        return await User.find_one(User.email == email)

    async def list_all(self) -> list[User]:
        return await User.find_all().sort("+created_at").to_list()

    async def exists_active_admin(self) -> bool:
        query = {"role": UserRole.ADMIN.value, "is_active": True}
        return await User.find_one(query) is not None

    async def create(self, user: User) -> User:
        try:
            return await user.insert()
        except DuplicateKeyError as error:
            if "email" in (error.details or {}).get("keyPattern", {}):
                raise EmailTakenError() from error
            raise

    async def update_fields(
        self, user_id: PydanticObjectId, fields: dict[str, Any], new_token_version: bool = False
    ) -> User | None:
        # Tylko przesłane pola: zapis całego dokumentu cofnąłby równoczesne zmiany innych pól
        # (np. dezaktywację w czasie liczenia hasha). None, gdy konta już nie ma.
        update: dict[str, Any] = {}
        if fields:
            update["$set"] = fields
        if new_token_version:
            update["$inc"] = {"token_version": 1}
        query = User.find_one(User.id == user_id)
        if not update:
            return await query
        return await query.update(update, response_type=UpdateResponse.NEW_DOCUMENT)

    async def record_login(self, user_id: PydanticObjectId, logged_in_at: datetime) -> None:
        # Tylko to jedno pole: zapis całego dokumentu cofnąłby zmianę hasła zrobioną w tym czasie.
        await User.find_one(User.id == user_id).update(Set({User.last_login_at: logged_in_at}))
