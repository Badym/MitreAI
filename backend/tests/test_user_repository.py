import pytest
from fastapi import FastAPI
from pymongo.errors import DuplicateKeyError

from app.core.exceptions import EmailTakenError
from app.models.user import User
from app.repositories.user_repository import UserRepository


def new_user(email: str) -> User:
    return User(email=email, password_hash="hash", display_name="Test")


async def test_duplicate_email_raises_email_taken(app: FastAPI) -> None:
    repository = UserRepository()
    await repository.create(new_user("jan@example.com"))

    with pytest.raises(EmailTakenError):
        await repository.create(new_user("jan@example.com"))


async def test_duplicate_on_other_index_is_not_reported_as_taken_email(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def insert_with_other_duplicate(self: User) -> User:
        raise DuplicateKeyError("duplikat", details={"keyPattern": {"display_name": 1}})

    monkeypatch.setattr(User, "insert", insert_with_other_duplicate)

    with pytest.raises(DuplicateKeyError):
        await UserRepository().create(new_user("ola@example.com"))
