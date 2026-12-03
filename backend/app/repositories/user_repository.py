from beanie import PydanticObjectId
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

    async def save(self, user: User) -> User:
        return await user.save()
