from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_session
from app.models import User
from app.schemas import Login, Profile, Register, Token

router = APIRouter(prefix="/auth", tags=["authentication"])
password_hasher = PasswordHash.recommended()
dummy_hash = password_hasher.hash("unused-password")
bearer = HTTPBearer(auto_error=False)
DatabaseSession = Annotated[Session, Depends(get_session)]


def signing_key() -> str:
    secret = get_settings().jwt_secret.get_secret_value()
    if len(secret.encode()) < 32:
        raise HTTPException(503, "Authentication is not configured")
    return secret


def unauthorized() -> HTTPException:
    return HTTPException(401, "Invalid credentials", headers={"WWW-Authenticate": "Bearer"})


def token_user_id(token: str) -> UUID:
    try:
        claims = jwt.decode(token, signing_key(), algorithms=["HS256"], options={"require": ["sub", "exp"]})
        return UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise unauthorized() from None


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    session: DatabaseSession,
) -> User:
    if credentials is None:
        raise unauthorized()
    user_id = token_user_id(credentials.credentials)
    user = session.get(User, user_id)
    if user is None:
        raise unauthorized()
    return user


@router.post("/register", response_model=Profile, status_code=201)
def register(payload: Register, session: DatabaseSession) -> User:
    user = User(
        full_name=payload.full_name,
        email=payload.email.lower(),
        password_hash=password_hasher.hash(payload.password),
        role="citizen",
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(409, "Email is already registered") from None
        raise
    session.refresh(user)
    return user


@router.post("/login", response_model=Token)
def login(payload: Login, session: DatabaseSession) -> Token:
    user = session.scalar(select(User).where(User.email == payload.email.lower()))
    stored_hash = user.password_hash if user else dummy_hash
    if not password_hasher.verify(payload.password, stored_hash) or user is None:
        raise unauthorized()
    expires = datetime.now(timezone.utc) + timedelta(minutes=30)
    return Token(
        access_token=jwt.encode({"sub": str(user.id), "exp": expires}, signing_key(), algorithm="HS256")
    )


@router.get("/me", response_model=Profile)
def me(user: Annotated[User, Depends(current_user)]) -> User:
    return user
