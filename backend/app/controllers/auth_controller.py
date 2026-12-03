from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from app.dependencies import AuthServiceDep, CurrentUserDep
from app.schemas.auth import AuthOptionsResponse, RegisterRequest, TokenResponse
from app.schemas.user import UserResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/login",
    summary="Logowanie e-mailem i hasłem",
    description="Pole `username` to adres e-mail. Zwraca token JWT do nagłówka Authorization.",
)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    auth_service: AuthServiceDep,
) -> TokenResponse:
    token = await auth_service.login(form.username, form.password)
    return TokenResponse(access_token=token)


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    summary="Rejestracja nowego konta",
    description=(
        "Zakłada zwykłe konto (rola `user`) i od razu zwraca token, tak jak logowanie. "
        "Gdy `REGISTRATION_ENABLED=false`, zwraca 403."
    ),
)
async def register(request: RegisterRequest, auth_service: AuthServiceDep) -> TokenResponse:
    token = await auth_service.register(request.email, request.password, request.display_name)
    return TokenResponse(access_token=token)


@router.get("/options", summary="Ustawienia logowania dla frontendu, np. czy działa rejestracja")
async def get_auth_options(auth_service: AuthServiceDep) -> AuthOptionsResponse:
    return AuthOptionsResponse(registration_enabled=auth_service.registration_enabled)


@router.get("/me", summary="Dane zalogowanego użytkownika")
async def get_me(user: CurrentUserDep) -> UserResponse:
    return UserResponse.model_validate(user)
