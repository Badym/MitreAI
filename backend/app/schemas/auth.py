from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr

from app.schemas.user import DisplayName, Password


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: Password
    display_name: DisplayName


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class AuthOptionsResponse(BaseModel):
    registration_enabled: bool
