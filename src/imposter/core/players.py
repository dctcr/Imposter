"""Players and the roster (spec §3.1, §15.1).

The roster is the list of saved players in **seating order**. Every player has a stable
UUID4-hex ID that is never reused, so history stays attached to the person through renames,
reordering, sitting out and coming back (D-13).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace

from imposter.core import codes
from imposter.core.rules import AVATAR_PALETTE_SIZE, MAX_PLAYERS, MAX_ROSTER, NAME_MAX_LENGTH
from imposter.shared.ids import IdFactory, uuid4_hex
from imposter.shared.issues import Issue, error, has_errors, warning
from imposter.shared.text import (
    clean_display,
    has_control_characters,
    has_visible_character,
    name_key,
)

UNDO_DEPTH = 10
"""How many removals can still be undone."""


@dataclass(frozen=True, slots=True)
class Player:
    """A saved player."""

    id: str
    name: str
    active: bool = True
    color: int = 0
    """Index into the avatar palette."""


@dataclass(frozen=True, slots=True)
class RemovedPlayer:
    """A removal that can be undone with its token."""

    token: str
    player: Player
    index: int


def validate_name(
    raw: str, players: Iterable[Player], *, exclude_id: str | None = None
) -> tuple[str, list[Issue]]:
    """Clean a player name and check it (spec §15.1).

    Returns the cleaned name and the issues found. Names must be 1–20 characters with a
    visible character and no control characters, and unique by ``name_key`` across the
    whole roster (a player may rename themselves to a case variant of their own name).
    """
    cleaned = clean_display(raw)
    issues: list[Issue] = []
    if has_control_characters(cleaned):
        issues.append(error(codes.NAME_CONTROL_CHARS))
    elif not cleaned or not has_visible_character(cleaned):
        issues.append(error(codes.NAME_EMPTY))
    elif len(cleaned) > NAME_MAX_LENGTH:
        issues.append(error(codes.NAME_TOO_LONG, limit=NAME_MAX_LENGTH))
    else:
        key = name_key(cleaned)
        if any(p.id != exclude_id and name_key(p.name) == key for p in players):
            issues.append(error(codes.NAME_TAKEN))
    return cleaned, issues


class Roster:
    """Mutable roster with validated operations. Order is seating order."""

    def __init__(self, players: Iterable[Player] = (), *, id_factory: IdFactory = uuid4_hex):
        self._players: list[Player] = list(players)
        self._new_id = id_factory
        self._removed: list[RemovedPlayer] = []

    # ------------------------------------------------------------------ queries
    @property
    def players(self) -> tuple[Player, ...]:
        """All players in seating order."""
        return tuple(self._players)

    @property
    def active_players(self) -> tuple[Player, ...]:
        """Active players in seating order."""
        return tuple(p for p in self._players if p.active)

    @property
    def active_count(self) -> int:
        """Number of active players."""
        return sum(1 for p in self._players if p.active)

    def __len__(self) -> int:
        return len(self._players)

    def get(self, player_id: str) -> Player | None:
        """Return the player with this ID, or ``None``."""
        return next((p for p in self._players if p.id == player_id), None)

    def index_of(self, player_id: str) -> int:
        """Seating index of a player, or -1."""
        return next((i for i, p in enumerate(self._players) if p.id == player_id), -1)

    @property
    def can_add(self) -> bool:
        """Whether another player fits in the roster."""
        return len(self._players) < MAX_ROSTER

    # ------------------------------------------------------------------ operations
    def add(self, raw_name: str) -> tuple[Player | None, list[Issue]]:
        """Add a player at the end of the seating order.

        New players are active, unless 20 players are already active: then they are added
        sitting out, with a warning.
        """
        if not self.can_add:
            return None, [error(codes.ROSTER_FULL, limit=MAX_ROSTER)]
        name, issues = validate_name(raw_name, self._players)
        if has_errors(issues):
            return None, issues
        active = self.active_count < MAX_PLAYERS
        if not active:
            issues.append(warning(codes.ADDED_SITTING_OUT, limit=MAX_PLAYERS))
        player = Player(self._new_id(), name, active, self._next_color())
        self._players.append(player)
        return player, issues

    def rename(self, player_id: str, raw_name: str) -> list[Issue]:
        """Rename a player; the ID never changes."""
        index = self.index_of(player_id)
        if index < 0:
            return [error(codes.UNKNOWN_PLAYER)]
        name, issues = validate_name(raw_name, self._players, exclude_id=player_id)
        if not has_errors(issues):
            self._players[index] = replace(self._players[index], name=name)
        return issues

    def remove(self, player_id: str) -> tuple[RemovedPlayer | None, list[Issue]]:
        """Remove a player and return an undo record."""
        index = self.index_of(player_id)
        if index < 0:
            return None, [error(codes.UNKNOWN_PLAYER)]
        player = self._players.pop(index)
        record = RemovedPlayer(token=self._new_id(), player=player, index=index)
        self._removed.append(record)
        del self._removed[:-UNDO_DEPTH]
        return record, []

    def undo_remove(self, token: str) -> tuple[Player | None, list[Issue]]:
        """Restore a removed player at their old position (clamped).

        Refused if the token expired, the roster is full or the name has since been taken.
        A restored player sits out if 20 players are already active.
        """
        record = next((r for r in self._removed if r.token == token), None)
        if record is None:
            return None, [error(codes.UNDO_EXPIRED)]
        if not self.can_add:
            return None, [error(codes.ROSTER_FULL, limit=MAX_ROSTER)]
        _, issues = validate_name(record.player.name, self._players)
        if has_errors(issues):
            return None, issues
        player = record.player
        if player.active and self.active_count >= MAX_PLAYERS:
            player = replace(player, active=False)
            issues.append(warning(codes.ADDED_SITTING_OUT, limit=MAX_PLAYERS))
        self._players.insert(min(record.index, len(self._players)), player)
        self._removed.remove(record)
        return player, issues

    def move(self, player_id: str, new_index: int) -> list[Issue]:
        """Move a player to a new seating position (clamped to the roster)."""
        index = self.index_of(player_id)
        if index < 0:
            return [error(codes.UNKNOWN_PLAYER)]
        player = self._players.pop(index)
        self._players.insert(max(0, min(new_index, len(self._players))), player)
        return []

    def set_active(self, player_id: str, active: bool) -> list[Issue]:
        """Mark a player as playing or sitting out (a 21st active player is refused)."""
        index = self.index_of(player_id)
        if index < 0:
            return [error(codes.UNKNOWN_PLAYER)]
        current = self._players[index]
        if active and not current.active and self.active_count >= MAX_PLAYERS:
            return [error(codes.TOO_MANY_ACTIVE, limit=MAX_PLAYERS)]
        self._players[index] = replace(current, active=active)
        return []

    def clear(self) -> None:
        """Remove every player (Settings → reset players); undo is not offered."""
        self._players.clear()
        self._removed.clear()

    def _next_color(self) -> int:
        return least_used_color(self._players)


def least_used_color(players: Iterable[Player]) -> int:
    """The least-used avatar color, lowest index first (deterministic)."""
    used = Counter(p.color for p in players)
    return min(range(AVATAR_PALETTE_SIZE), key=lambda c: (used.get(c, 0), c))
