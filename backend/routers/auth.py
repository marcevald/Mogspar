"""Auth routes: register, login, current-user, and verifying an email."""

import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

import email_links
import mail
from auth import create_access_token, get_logged_in_user, hash_password, verify_password
from config import settings
from database import get_db
from limiter import limiter
from models import EmailLinkPurpose, Player, User
from schemas import AuthConfig, EmailVerified, LinkSent, Token, UserCreate, UserResponse, VerifyEmailRequest

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger("mogspar.auth")

# In the test environment we raise the cap so the test suite never hits the limit.
_TESTING = bool(os.environ.get("TESTING"))
_LOGIN_LIMIT = "1000/minute" if _TESTING else "10/minute"
_REGISTER_LIMIT = "1000/minute" if _TESTING else "5/minute"


@router.get("/config", response_model=AuthConfig)
def auth_config():
    """Public — tells the frontend whether an invite code is required to register."""
    return AuthConfig(invite_required=bool(settings.invite_code))


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
@limiter.limit(_REGISTER_LIMIT)
def register(request: Request, body: UserCreate, db: Session = Depends(get_db)):
    if settings.invite_code and body.invite_code != settings.invite_code:
        raise HTTPException(status_code=403, detail="Invalid invite code")
    # Checked here rather than in the schema so the frontend gets a 400 with a readable detail.
    # Login tells usernames from emails by the "@".
    if "@" in body.username:
        raise HTTPException(status_code=400, detail='Username cannot contain "@"')
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status_code=400, detail="Username already taken")
    if db.query(User).filter(User.email == body.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        username=body.username,
        email=body.email,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.flush()  # get user.id

    # Link to an existing unregistered Player with the same name, or create a fresh one
    existing_player = db.query(Player).filter(Player.username == body.username).first()
    if existing_player:
        existing_player.user_id = user.id
    else:
        db.add(Player(username=body.username, user_id=user.id))

    db.commit()

    # Registration stands even if the mail can't go out: the User can ask for a new link.
    try:
        email_links.send_verify_link(db, user)
    except mail.MailError:
        logger.exception("Could not send the verify link to new User %s", user.username)

    token = create_access_token({"sub": user.username})
    return Token(access_token=token)


@router.post("/login", response_model=Token)
@limiter.limit(_LOGIN_LIMIT)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # Usernames can't contain "@" and emails are stored in lowercase, so this is unambiguous.
    if "@" in form.username:
        user = db.query(User).filter(User.email == form.username.lower()).first()
    else:
        user = db.query(User).filter(User.username == form.username).first()
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username, email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Account is disabled")

    token = create_access_token({"sub": user.username})
    return Token(access_token=token)


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_logged_in_user)):
    return current_user


@router.post("/resend-verification", response_model=LinkSent)
def resend_verification(current_user: User = Depends(get_logged_in_user), db: Session = Depends(get_db)):
    """Mail the logged-in User a new verify link to their current address (1 a minute, 5 an hour)."""
    try:
        with email_links.requested_send(current_user):
            email_links.send_verify_link(db, current_user)
    except email_links.TooManySends as exc:
        raise HTTPException(status_code=429, detail=str(exc))
    except mail.MailError:
        logger.exception("Could not send the verify link to User %s", current_user.username)
        raise HTTPException(status_code=502, detail="The email could not be sent. Please try again in a moment.")
    return LinkSent(sent_to=current_user.email)


@router.post("/verify-email", response_model=EmailVerified)
@limiter.limit(_LOGIN_LIMIT)
def verify_email(request: Request, body: VerifyEmailRequest, db: Session = Depends(get_db)):
    """Public — the link works in any browser, logged in or not: the token is the proof."""
    try:
        link = email_links.use(db, body.token, EmailLinkPurpose.verify)
    except email_links.InvalidLink as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if link.user.email_verified_at is None:
        link.user.email_verified_at = email_links.now()
    db.commit()
    return EmailVerified()
