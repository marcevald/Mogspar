"""Admin routes: every User, guest and Game, with their activity, and deleting them. Admins only."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from auth import get_admin_user
from database import get_db
from models import EmailLink, EmailLinkPurpose, Game, GameStatus, GameVariant, LoginEvent, Player, RoundStatus, User

router = APIRouter(prefix="/admin", tags=["admin"])

# A User in one of these games is "in a game now": deleting them asks for `force`
_CURRENT = (GameStatus.lobby, GameStatus.active, GameStatus.abandoned)


class CurrentGame(BaseModel):
    code: str
    status: GameStatus


class AdminUser(BaseModel):
    id: int
    username: str
    email: str
    email_verified: bool
    is_active: bool
    is_admin: bool
    created_at: datetime
    last_seen_at: datetime | None
    games_played: int                 # finished games they had a seat in
    current_games: list[CurrentGame]  # lobby, active or paused games they have a seat in


def _games_of(user: User) -> list[Game]:
    if user.player is None:
        return []
    return [gp.game for gp in user.player.game_players]


def _current_games(user: User) -> list[Game]:
    return [g for g in _games_of(user) if g.status in _CURRENT]


@router.get("/users", response_model=list[AdminUser])
def list_users(db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    users = db.query(User).order_by(User.username).all()
    result = []
    for user in users:
        games = _games_of(user)
        result.append(AdminUser(
            id=user.id,
            username=user.username,
            email=user.email,
            email_verified=user.email_verified,
            is_active=user.is_active,
            is_admin=user.is_admin,
            created_at=user.created_at,
            last_seen_at=user.last_seen_at,
            games_played=sum(1 for g in games if g.status == GameStatus.finished),
            current_games=[CurrentGame(code=g.code, status=g.status)
                           for g in sorted(games, key=lambda g: g.created_at, reverse=True)
                           if g.status in _CURRENT],
        ))
    return result


@router.delete("/users/{user_id}", response_model=dict)
def delete_user(user_id: int, force: bool = False,
                db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    """Delete a User's account, keeping the games they played.

    Their Player stays at the table as a name-only Player, so scores and stats are kept, and the
    games they were game master of pass to the admin. Refused (409) while they have a seat in a
    lobby, active or paused game, unless `force`.
    """
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account")
    current = _current_games(user)
    if current and not force:
        codes = ", ".join(g.code for g in current)
        raise HTTPException(status_code=409, detail=f"{user.username} is in a game now ({codes})")

    player = db.query(Player).filter(Player.user_id == user.id).first()
    if player is not None:
        player.user_id = None
    db.query(Game).filter(Game.game_master_id == user.id).update({Game.game_master_id: admin.id})
    db.query(EmailLink).filter(EmailLink.user_id == user.id).delete()
    db.query(LoginEvent).filter(LoginEvent.user_id == user.id).delete()
    db.delete(user)
    db.commit()
    return {"detail": f"{user.username} deleted"}


# ---------------------------------------------------------------------------
# Guests: name-only Players, added by a game master by name (no User)


class AdminGuest(BaseModel):
    id: int                           # the Player's id
    username: str
    created_at: datetime
    games_played: int                 # finished games they had a seat in
    current_games: list[CurrentGame]  # lobby, active or paused games they have a seat in


@router.get("/guests", response_model=list[AdminGuest])
def list_guests(db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    guests = db.query(Player).filter(Player.user_id.is_(None)).order_by(Player.username).all()
    result = []
    for guest in guests:
        games = [gp.game for gp in guest.game_players]
        result.append(AdminGuest(
            id=guest.id,
            username=guest.username,
            created_at=guest.created_at,
            games_played=sum(1 for g in games if g.status == GameStatus.finished),
            current_games=[CurrentGame(code=g.code, status=g.status)
                           for g in sorted(games, key=lambda g: g.created_at, reverse=True)
                           if g.status in _CURRENT],
        ))
    return result


@router.delete("/guests/{player_id}", response_model=dict)
def delete_guest(player_id: int, force: bool = False,
                 db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    """Delete a guest.

    A guest's bids and scores have nothing to fall back to, so one with a seat in a game that has
    started (active, paused or finished) can't be deleted (400). A seat in a lobby is taken away
    with the guest, with the seats behind closing up, but only with `force` (else 409).
    """
    guest = db.get(Player, player_id)
    if guest is None or guest.user_id is not None:
        raise HTTPException(status_code=404, detail="Guest not found")

    seats = list(guest.game_players)
    played = [gp.game for gp in seats if gp.game.status != GameStatus.lobby]
    if played:
        codes = ", ".join(g.code for g in played)
        raise HTTPException(status_code=400,
                            detail=f"{guest.username} has played in games ({codes}) and can't be deleted")
    if seats and not force:
        codes = ", ".join(gp.game.code for gp in seats)
        raise HTTPException(status_code=409, detail=f"{guest.username} is in a lobby now ({codes})")

    for gp in seats:
        game, removed_seat = gp.game, gp.seat_index
        db.delete(gp)
        db.flush()
        for other in game.players:
            if other.seat_index > removed_seat:
                other.seat_index -= 1
    db.delete(guest)
    db.commit()
    return {"detail": f"{guest.username} deleted"}


# ---------------------------------------------------------------------------
# Games


class AdminGame(BaseModel):
    code: str
    status: GameStatus
    variant: GameVariant
    game_master_username: str
    players: list[str]                # usernames in seat order
    rounds_played: int                # finished rounds
    created_at: datetime
    started_at: datetime | None       # null in the lobby
    finished_at: datetime | None
    last_activity_at: datetime        # the latest of created, joined, started, bid, result, finished


def _started_at(game: Game) -> datetime | None:
    """When the game was started; for games from before `started_at` was kept, its first bid."""
    if game.started_at is not None or game.status == GameStatus.lobby:
        return game.started_at
    bid_times = [b.created_at for r in game.rounds for b in r.bids]
    return min(bid_times) if bid_times else None


def _last_activity(game: Game) -> datetime:
    times = [game.created_at, game.started_at, game.finished_at]
    times += [gp.joined_at for gp in game.players]
    for r in game.rounds:
        times += [b.created_at for b in r.bids]
        times += [t.created_at for t in r.trick_results]
    return max(t for t in times if t is not None)


@router.get("/games", response_model=list[AdminGame])
def list_games(status: Literal["active", "finished"] = Query(...),
               db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    """`active`: games in the lobby, being played or paused. `finished`: finished games. Latest activity first."""
    statuses = _CURRENT if status == "active" else (GameStatus.finished,)
    games = db.query(Game).filter(Game.status.in_(statuses)).all()
    result = [AdminGame(
        code=g.code,
        status=g.status,
        variant=g.variant,
        game_master_username=g.game_master.username,
        players=[gp.player.username for gp in g.players],
        rounds_played=sum(1 for r in g.rounds if r.status == RoundStatus.finished),
        created_at=g.created_at,
        started_at=_started_at(g),
        finished_at=g.finished_at,
        last_activity_at=_last_activity(g),
    ) for g in games]
    result.sort(key=lambda g: g.last_activity_at, reverse=True)
    return result


@router.delete("/games/{code}", response_model=dict)
def delete_game(code: str, db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    """Permanently delete a game, whatever its status, with its rounds, bids and results."""
    game = db.query(Game).filter(Game.code == code).first()
    if game is None:
        raise HTTPException(status_code=404, detail="Game not found")
    db.delete(game)  # cascades to game_players, rounds → bids & trick_results
    db.commit()
    return {"detail": f"Game {code} deleted"}


# ---------------------------------------------------------------------------
# Activity: recent logins and mails

ACTIVITY_LIMIT = 100  # the newest this many of each


class AdminLogin(BaseModel):
    at: datetime
    username: str | None   # null: the name typed matched no User
    success: bool


class AdminMail(BaseModel):
    at: datetime
    username: str
    purpose: EmailLinkPurpose
    to: str                # the new address for an email change, else the User's address
    requested: bool        # the User asked for it (Resend, change email)
    opened: bool           # the link was used


class AdminActivity(BaseModel):
    logins: list[AdminLogin]
    mails: list[AdminMail]


@router.get("/activity", response_model=AdminActivity)
def activity(db: Session = Depends(get_db), admin: User = Depends(get_admin_user)):
    """The newest logins and mailed links, newest first. Every stored link is a mail that went
    out: a link whose mail failed is deleted (`email_links._send_link`)."""
    logins = (db.query(LoginEvent).order_by(LoginEvent.created_at.desc(), LoginEvent.id.desc())
              .limit(ACTIVITY_LIMIT).all())
    links = (db.query(EmailLink).order_by(EmailLink.created_at.desc(), EmailLink.id.desc())
             .limit(ACTIVITY_LIMIT).all())
    return AdminActivity(
        logins=[AdminLogin(at=e.created_at, username=e.user.username if e.user else None, success=e.success)
                for e in logins],
        mails=[AdminMail(at=link.created_at, username=link.user.username, purpose=link.purpose,
                         to=link.new_email or link.user.email, requested=link.requested,
                         opened=link.used_at is not None)
               for link in links],
    )
