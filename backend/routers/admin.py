"""Admin routes: every User with their games and last activity, and deleting a User. Admins only."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from auth import get_admin_user
from database import get_db
from models import EmailLink, Game, GameStatus, Player, User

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
    db.delete(user)
    db.commit()
    return {"detail": f"{user.username} deleted"}
