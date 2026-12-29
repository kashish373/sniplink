"""Password hashing, JWT tokens and the "who is logged in?" dependency."""

from datetime import timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User, utc_now

ALGORITHM = "HS256"

password_hasher = PasswordHash.recommended()  # Argon2 with a random salt
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

# Checked when a username does not exist, so that a wrong username takes about
# as long as a wrong password and response time does not reveal who has an account.
DUMMY_HASH = password_hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, user: User | None) -> bool:
    if user is None:
        password_hasher.verify(password, DUMMY_HASH)
        return False
    return password_hasher.verify(password, user.password_hash)


def create_access_token(user_id: int) -> str:
    expires = utc_now() + timedelta(minutes=settings.access_token_minutes)
    payload = {"sub": str(user_id), "exp": expires}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "exp"]},
        )
        user = db.get(User, int(payload["sub"]))
    except (jwt.InvalidTokenError, ValueError):
        user = None

    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Please log in again",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
DbSession = Annotated[Session, Depends(get_db)]
