from datetime import datetime
from enum import Enum as PyEnum
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class GameStatus(str, PyEnum):
    lobby = "lobby"
    active = "active"
    finished = "finished"
    abandoned = "abandoned"


class GameVariant(str, PyEnum):
    mogspar = "mogspar"
    pirat_bridge = "pirat_bridge"


class EmailLinkPurpose(str, PyEnum):
    verify = "verify"
    reset = "reset"


class RoundStatus(str, PyEnum):
    bidding = "bidding"
    playing = "playing"
    finished = "finished"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Set when the User opens a verify link sent to their email; null means not yet a Verified email
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Set when the User resets their password; login tokens issued before it are refused
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # May use the admin page; set with `python -m scripts.set_admin USERNAME`
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    # When the User last logged in or used the app (written at most every `LAST_SEEN_EVERY`)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # The game the app shows them (Home, New game, stats); null until they pick one
    current_variant: Mapped[GameVariant | None] = mapped_column(Enum(GameVariant), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    player: Mapped[Optional["Player"]] = relationship(back_populates="user", uselist=False)

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None


class EmailLink(Base):
    """A one-time link mailed to a User (see `email_links.py`). Only a hash of its token is kept."""
    __tablename__ = "email_links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    purpose: Mapped[EmailLinkPurpose] = mapped_column(Enum(EmailLinkPurpose), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    # For an email change: the address the link was sent to, which replaces the User's when opened
    new_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Asked for by the logged-in User (Resend, change email): these count toward the send limits
    requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Set when a newer link of the same purpose went out to the User; the link no longer works
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Set from the app's clock (`clock.now()`): the send limits count links by it
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    user: Mapped["User"] = relationship()


class LoginEvent(Base):
    """One `POST /auth/login`, for the admin page's activity list. The name typed isn't kept:
    `user_id` is null when it matched no User (a password typed into the name field stays out)."""
    __tablename__ = "login_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True, nullable=True)
    # False for a wrong password, an unknown name, or a disabled User
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True, nullable=False)

    user: Mapped[Optional["User"]] = relationship()


class Player(Base):
    """Represents any player — registered (user_id set) or unregistered (user_id None)."""
    __tablename__ = "players"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    user: Mapped[Optional["User"]] = relationship(back_populates="player")
    game_players: Mapped[list["GamePlayer"]] = relationship(back_populates="player")
    bids: Mapped[list["Bid"]] = relationship(back_populates="player")
    trick_results: Mapped[list["TrickResult"]] = relationship(back_populates="player")


class Game(Base):
    __tablename__ = "games"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, index=True, nullable=False)
    status: Mapped[GameStatus] = mapped_column(Enum(GameStatus), default=GameStatus.lobby, nullable=False)
    game_master_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    # Set by `start` (from `clock.now()`); null in the lobby, and for games started before it existed
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    initial_dealer_seat: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_cards_override: Mapped[int | None] = mapped_column(Integer, nullable=True)
    variant: Mapped[GameVariant] = mapped_column(Enum(GameVariant), default=GameVariant.mogspar, nullable=False)

    game_master: Mapped["User"] = relationship(foreign_keys=[game_master_id])
    players: Mapped[list["GamePlayer"]] = relationship(back_populates="game", order_by="GamePlayer.seat_index", cascade="all, delete-orphan")
    rounds: Mapped[list["Round"]] = relationship(back_populates="game", order_by="Round.round_number", cascade="all, delete-orphan")


class GamePlayer(Base):
    __tablename__ = "game_players"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id"), nullable=False)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False)
    seat_index: Mapped[int] = mapped_column(Integer, nullable=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("game_id", "player_id", name="uq_game_player"),
        UniqueConstraint("game_id", "seat_index", name="uq_game_seat"),
    )

    game: Mapped["Game"] = relationship(back_populates="players")
    player: Mapped["Player"] = relationship(back_populates="game_players")


class Round(Base):
    __tablename__ = "rounds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id"), nullable=False)
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    cards_per_player: Mapped[int] = mapped_column(Integer, nullable=False)
    first_player_seat: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[RoundStatus] = mapped_column(Enum(RoundStatus), default=RoundStatus.bidding, nullable=False)

    __table_args__ = (
        UniqueConstraint("game_id", "round_number", name="uq_game_round"),
    )

    game: Mapped["Game"] = relationship(back_populates="rounds")
    bids: Mapped[list["Bid"]] = relationship(back_populates="round", cascade="all, delete-orphan")
    trick_results: Mapped[list["TrickResult"]] = relationship(back_populates="round", cascade="all, delete-orphan")


class Bid(Base):
    __tablename__ = "bids"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    round_id: Mapped[int] = mapped_column(ForeignKey("rounds.id"), nullable=False)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False)
    bid: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("round_id", "player_id", name="uq_round_bid"),
    )

    round: Mapped["Round"] = relationship(back_populates="bids")
    player: Mapped["Player"] = relationship(back_populates="bids")


class TrickResult(Base):
    __tablename__ = "trick_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    round_id: Mapped[int] = mapped_column(ForeignKey("rounds.id"), nullable=False)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), nullable=False)
    tricks_won: Mapped[int] = mapped_column(Integer, nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    __table_args__ = (
        UniqueConstraint("round_id", "player_id", name="uq_round_trick_result"),
    )

    round: Mapped["Round"] = relationship(back_populates="trick_results")
    player: Mapped["Player"] = relationship(back_populates="trick_results")
