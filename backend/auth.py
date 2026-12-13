"""Auth utilities: password hashing, JWT creation, and the current-user dependency."""

from datetime import datetime, timedelta, timezone

import jwt
from jwt.exceptions import InvalidTokenError
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models import User
from schemas import TokenData

ALGORITHM = "HS256"

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict, issued_at: datetime | None = None) -> str:
    """A login token. `issued_at` (UTC) defaults to now; a reset passes its `password_changed_at`."""
    issued_at = issued_at or datetime.now(timezone.utc)
    payload = data.copy()
    payload["exp"] = issued_at + timedelta(minutes=settings.access_token_expire_minutes)
    # Kept to the microsecond (not whole seconds, which PyJWT makes of a datetime), so a token
    # from earlier in the same second as a password reset is still refused.
    payload["iat"] = issued_at.timestamp()
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def _issued_before_password_change(payload: dict, user: User) -> bool:
    if user.password_changed_at is None:
        return False
    changed_at = user.password_changed_at.replace(tzinfo=timezone.utc).timestamp()
    return payload.get("iat", 0) < changed_at


def get_logged_in_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """The User the login token belongs to, Verified email or not.

    Only for what an unverified User may still do: `GET /auth/me`, resending the verify link
    and changing their email.
    Everything else uses `get_current_user`.
    """
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
        username: str | None = payload.get("sub")
        if username is None:
            raise credentials_exc
        token_data = TokenData(username=username)
    except InvalidTokenError:
        raise credentials_exc

    user = db.query(User).filter(User.username == token_data.username).first()
    if user is None or not user.is_active:
        raise credentials_exc
    # A password reset signs out every token issued before it
    if _issued_before_password_change(payload, user):
        raise credentials_exc
    return user


def get_current_user(user: User = Depends(get_logged_in_user)) -> User:
    """The default for protected endpoints: a logged-in User with a Verified email (else 403)."""
    if not user.email_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Email not verified")
    return user
