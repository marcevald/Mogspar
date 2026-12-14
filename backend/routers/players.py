"""Player search — registered and unregistered players."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import Game, GamePlayer, GameStatus, GameVariant, Player, User
from schemas import FrequentPlayerResponse, PlayerResponse

router = APIRouter(prefix="/players", tags=["players"])

# How many Players the "you often play with" list shows
FREQUENT_COUNT = 8


@router.get("", response_model=list[PlayerResponse])
def search_players(
    q: str = "",
    limit: int = Query(20, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),  # auth required
):
    """Search all known players (registered and unregistered) by username, A–Z.

    `limit` is 20 for typed searches; the game master's "Everyone" list asks for more.
    """
    query = db.query(Player)
    if q:
        query = query.filter(Player.username.ilike(f"%{q}%"))
    players = query.order_by(func.lower(Player.username), Player.username).limit(limit).all()
    return [PlayerResponse.from_player(p) for p in players]


@router.get("/frequent", response_model=list[FrequentPlayerResponse])
def frequent_players(
    variant: GameVariant | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The Players the logged-in User has shared the most finished games with, most first.

    With `variant`, only finished games of that variant count. Ties go A–Z. Empty for a User
    with no Player yet or no such finished games.
    """
    me = db.query(Player).filter(Player.user_id == current_user.id).first()
    if me is None:
        return []

    my_finished_games = (
        db.query(GamePlayer.game_id)
        .join(Game, Game.id == GamePlayer.game_id)
        .filter(GamePlayer.player_id == me.id, Game.status == GameStatus.finished)
    )
    if variant is not None:
        my_finished_games = my_finished_games.filter(Game.variant == variant)
    games_together = func.count(GamePlayer.game_id).label("games_together")
    rows = (
        db.query(Player, games_together)
        .join(GamePlayer, GamePlayer.player_id == Player.id)
        .filter(GamePlayer.game_id.in_(my_finished_games), Player.id != me.id)
        .group_by(Player.id)
        .order_by(games_together.desc(), func.lower(Player.username), Player.username)
        .limit(FREQUENT_COUNT)
        .all()
    )
    return [
        FrequentPlayerResponse(**PlayerResponse.from_player(p).model_dump(), games_together=n)
        for p, n in rows
    ]
