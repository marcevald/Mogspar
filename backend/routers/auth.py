"""Auth routes: register, login, current-user, verifying an email, and resetting a forgotten password."""

import logging
import os

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

import clock
import email_links
import mail
from auth import create_access_token, get_current_user, get_logged_in_user, hash_password, mark_seen, verify_password
from config import settings
from database import get_db
from limiter import limiter
from models import EmailLinkPurpose, LoginEvent, Player, User
from schemas import (
    AuthConfig,
    ChangeEmailRequest,
    ChangeUsernameRequest,
    EmailVerified,
    ForgotPasswordReply,
    ForgotPasswordRequest,
    LinkSent,
    ResetPasswordRequest,
    SetCurrentVariantRequest,
    Token,
    UserCreate,
    UserResponse,
    VerifyEmailRequest,
)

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


def _find_by_identifier(db: Session, identifier: str) -> User | None:
    """The User a username or an email (any case) names, as login matches them."""
    # Usernames can't contain "@" and emails are stored in lowercase, so this is unambiguous.
    if "@" in identifier:
        return db.query(User).filter(User.email == identifier.lower()).first()
    return db.query(User).filter(User.username == identifier).first()


EMAIL_TAKEN = "This email is already used by another User"


def _check_username_free(db: Session, username: str, user: User | None = None) -> None:
    """400 unless `username` may be `user`'s (or a new User's): no "@" and no other User has it.

    Checked here rather than in the schema so the frontend gets a 400 with a readable detail.
    Login tells usernames from emails by the "@".
    """
    if "@" in username:
        raise HTTPException(status_code=400, detail='Username cannot contain "@"')
    other = db.query(User).filter(User.username == username).first()
    if other is not None and other is not user:
        raise HTTPException(status_code=400, detail="Username already taken")


def _send_requested_verify_link(db: Session, user: User, new_email: str | None) -> None:
    """Mail a verify link the logged-in User asked for (Resend, change email).

    429 if they are over `email_links.REQUESTED_SEND_LIMITS`, 502 if the mail fails (logged).
    """
    try:
        email_links.send_verify_link(db, user, new_email=new_email, requested=True)
    except email_links.TooManySends as exc:
        raise HTTPException(status_code=429, detail=str(exc))
    except mail.MailError:
        logger.exception("Could not send the verify link to User %s%s", user.username,
                         "'s new email" if new_email else "")
        raise HTTPException(status_code=502, detail="The email could not be sent. Please try again in a moment.")


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
@limiter.limit(_REGISTER_LIMIT)
def register(request: Request, body: UserCreate, db: Session = Depends(get_db)):
    if settings.invite_code and body.invite_code != settings.invite_code:
        raise HTTPException(status_code=403, detail="Invalid invite code")
    _check_username_free(db, body.username)
    if email_links.other_user_with_email(db, body.email):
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
    user = _find_by_identifier(db, form.username)
    if not user or not verify_password(form.password, user.password_hash):
        _record_login(db, user, success=False)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username, email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        _record_login(db, user, success=False)
        raise HTTPException(status_code=400, detail="Account is disabled")

    _record_login(db, user, success=True)
    mark_seen(db, user)
    token = create_access_token({"sub": user.username})
    return Token(access_token=token)


def _record_login(db: Session, user: User | None, success: bool) -> None:
    """Keep the login for the admin page's activity list and write it to the log.

    The name typed is never logged or kept: for an unknown name it may be a password.
    """
    db.add(LoginEvent(user_id=user.id if user else None, success=success, created_at=clock.now()))
    db.commit()
    who = user.username if user else "an unknown name"
    if success:
        logger.info("Login: %s", who)
    else:
        logger.warning("Failed login: %s", who)


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_logged_in_user), db: Session = Depends(get_db)):
    response = UserResponse.model_validate(current_user)
    response.pending_email = email_links.pending_email(db, current_user)
    response.verify_link_sent = email_links.verify_link_out(db, current_user)
    return response


@router.post("/resend-verification", response_model=LinkSent)
def resend_verification(current_user: User = Depends(get_logged_in_user), db: Session = Depends(get_db)):
    """Mail the logged-in User a new verify link (1 a minute, 5 an hour): to the address of a
    pending email change if there is one, otherwise to their current address."""
    pending = email_links.pending_email(db, current_user)
    _send_requested_verify_link(db, current_user, new_email=pending)
    return LinkSent(sent_to=pending or current_user.email)


@router.post("/change-email", response_model=LinkSent)
def change_email(body: ChangeEmailRequest, current_user: User = Depends(get_logged_in_user),
                 db: Session = Depends(get_db)):
    """Mail a verify link to a new address; the current one stays until that link is opened.

    Allowed with or without a Verified email, so a typo made at sign-up can be corrected.
    Shares Resend's limit.
    """
    if email_links.other_user_with_email(db, body.email, current_user):
        raise HTTPException(status_code=400, detail=EMAIL_TAKEN)
    # Changing back to the current address cancels a pending change: the link just verifies it
    new_email = None if body.email == current_user.email else body.email
    _send_requested_verify_link(db, current_user, new_email=new_email)
    return LinkSent(sent_to=body.email)


@router.post("/change-username", response_model=Token)
def change_username(body: ChangeUsernameRequest, current_user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """Rename the logged-in User and their Player, and return a login token for the new name.

    A login token names its User by username, so tokens for the old name (other devices)
    stop working. A name a name-only Player has is taken too: Players' names are unique.
    """
    _check_username_free(db, body.username, current_user)
    player = current_user.player
    other_player = db.query(Player).filter(Player.username == body.username).first()
    if other_player is not None and other_player is not player:
        raise HTTPException(status_code=400, detail="Username already taken")

    current_user.username = body.username
    if player is not None:
        player.username = body.username
    db.commit()
    return Token(access_token=create_access_token({"sub": current_user.username}))


@router.post("/current-variant", response_model=UserResponse)
def set_current_variant(body: SetCurrentVariantRequest, current_user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    """Pick the game the app shows the logged-in User: their games, new games and stats."""
    current_user.current_variant = body.variant
    db.commit()
    return me(current_user, db)


@router.post("/verify-email", response_model=EmailVerified)
@limiter.limit(_LOGIN_LIMIT)
def verify_email(request: Request, body: VerifyEmailRequest, db: Session = Depends(get_db)):
    """Public — the link works in any browser, logged in or not: the token is the proof."""
    try:
        link = email_links.redeem(db, body.token, EmailLinkPurpose.verify)
    except email_links.InvalidLink as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    user = link.user
    if link.new_email is not None:
        # An email change: the address the link reached becomes the User's Verified email,
        # unless another User has taken it since the link was sent
        if email_links.other_user_with_email(db, link.new_email, user):
            raise HTTPException(status_code=400, detail=EMAIL_TAKEN)
        user.email = link.new_email
        user.email_verified_at = clock.now()
    elif user.email_verified_at is None:
        user.email_verified_at = clock.now()
    db.commit()
    return EmailVerified()


@router.post("/forgot-password", response_model=ForgotPasswordReply)
@limiter.limit(_LOGIN_LIMIT)
def forgot_password(request: Request, body: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """Public — mails a reset link to an active User's email; the reply is the same either way."""
    user = _find_by_identifier(db, body.identifier.strip())
    if user is not None and user.is_active:
        try:
            email_links.send_reset_link(db, user)
        except mail.MailError:
            logger.exception("Could not send the reset link to User %s", user.username)
    return ForgotPasswordReply()


@router.post("/reset-password", response_model=Token)
@limiter.limit(_LOGIN_LIMIT)
def reset_password(request: Request, body: ResetPasswordRequest, db: Session = Depends(get_db)):
    """Public — the token is the proof. Sets the new password and logs the User in."""
    try:
        link = email_links.redeem(db, body.token, EmailLinkPurpose.reset)
    except email_links.InvalidLink as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    user = link.user
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Account is disabled")
    changed_at = clock.now()
    user.password_hash = hash_password(body.new_password)
    user.password_changed_at = changed_at
    # The link reached the User's email, which proves it as much as a verify link would
    if user.email_verified_at is None:
        user.email_verified_at = clock.now()
    db.commit()
    # Issued at the moment of the change, so this token works and every earlier one is refused
    return Token(access_token=create_access_token({"sub": user.username}, issued_at=changed_at))
