"""Configuration validation against roster, catalog and mode (spec §15.2, §10.3 C01–C03).

Blocking errors disable Start and carry a quick fix where one exists; warnings still allow
Start. The imposter count is never clamped silently: G03 suggests a valid count instead.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from imposter.content.catalog import ContentCatalog
from imposter.core import codes
from imposter.core.config import GameConfig
from imposter.core.custom import CustomWordSpec, validate_custom_word
from imposter.core.modes import get_mode
from imposter.core.modes.base import GameMode, eligibility_rule, resolve_options
from imposter.core.players import Player
from imposter.core.rules import (
    MAX_PLAYERS,
    MIN_PLAYERS,
    SMALL_POOL_THRESHOLD,
    recommended_imposters,
)
from imposter.shared.issues import Issue, Severity, error, info, warning


@dataclass(frozen=True, slots=True)
class CategoryPool:
    """Eligibility of one category under the current mode and filters."""

    category_id: str
    name: str
    enabled: bool
    eligible: int
    unrated_excluded: int
    """Unrated words left out because a strict difficulty subset is selected."""


@dataclass(frozen=True, slots=True)
class SetupCheck:
    """Validation outcome plus the numbers the configuration screen shows."""

    issues: tuple[Issue, ...]
    pools: tuple[CategoryPool, ...]
    participants: int
    max_imposters: int
    recommended_imposters: int

    @property
    def errors(self) -> tuple[Issue, ...]:
        """Blocking issues."""
        return tuple(i for i in self.issues if i.severity is Severity.ERROR)

    @property
    def warnings(self) -> tuple[Issue, ...]:
        """Non-blocking warnings."""
        return tuple(i for i in self.issues if i.severity is Severity.WARNING)

    @property
    def can_start(self) -> bool:
        """Whether no blocking issue remains."""
        return not self.errors


def participants_for(
    active_players: Sequence[Player], custom: CustomWordSpec | None
) -> tuple[Player, ...]:
    """Active players minus a custom-word setter, in seating order."""
    setter = custom.setter_player_id if custom is not None else None
    return tuple(p for p in active_players if p.active and p.id != setter)


def category_pools(
    config: GameConfig, catalog: ContentCatalog, mode: GameMode
) -> tuple[CategoryPool, ...]:
    """Eligible-pool sizes for every loaded category (enabled or not), in catalog order."""
    options = resolve_options(mode, config.options_for(mode.id))
    rule = eligibility_rule(mode, options)
    enabled = set(config.categories.enabled_ids(catalog))
    strict_subset = bool(config.difficulties) and len(config.difficulties) < 3
    pools: list[CategoryPool] = []
    for category in catalog.categories:
        eligible = len(catalog.eligible_ids(category.id, config.difficulties, rule))
        unrated = catalog.unrated_count(category.id, rule) if strict_subset else 0
        pools.append(
            CategoryPool(category.id, category.name, category.id in enabled, eligible, unrated)
        )
    return tuple(pools)


def check_setup(
    config: GameConfig,
    active_players: Sequence[Player],
    catalog: ContentCatalog,
    custom: CustomWordSpec | None = None,
) -> SetupCheck:
    """Validate the next round: players, imposters, content and (if any) the custom word."""
    issues: list[Issue] = []
    mode = get_mode(config.mode)
    participants = participants_for(active_players, custom)
    count = len(participants)
    setter_excluded = custom is not None and custom.setter_player_id is not None
    if mode is None:
        issues.append(error(codes.UNKNOWN_MODE))
        return SetupCheck(tuple(issues), (), count, 0, recommended_imposters(count))

    maximum = mode.max_imposters(count)
    recommended = min(recommended_imposters(count), max(maximum, 1))
    k = config.imposter_count
    if count < MIN_PLAYERS:
        issues.append(
            error(
                codes.TOO_FEW_PLAYERS,
                count=count,
                minimum=MIN_PLAYERS,
                setter_excluded=setter_excluded,
            )
        )
    elif count > MAX_PLAYERS:
        issues.append(error(codes.TOO_MANY_PLAYERS, count=count, maximum=MAX_PLAYERS))
    elif not 1 <= k <= maximum:
        suggested = min(max(k, 1), maximum)
        issues.append(
            error(codes.IMPOSTER_COUNT_INVALID, count=k, maximum=maximum, suggested=suggested)
        )
    else:
        if k > recommended:
            issues.append(warning(codes.ABOVE_RECOMMENDATION, count=k, recommended=recommended))
        if mode.id == "hidden" and k >= 2:
            issues.append(warning(codes.HIDDEN_SHARED_WORD, count=k))

    pools = category_pools(config, catalog, mode)
    if not config.difficulties:
        issues.append(error(codes.NO_DIFFICULTY))
    elif custom is None:
        issues.extend(_content_issues(pools))
    issues.extend(mode.validate(config, catalog))

    if custom is not None:
        options = resolve_options(mode, config.options_for(mode.id))
        active_ids = {p.id for p in active_players if p.active}
        issues.extend(validate_custom_word(custom, mode.custom_word_fields(options), active_ids))
    return SetupCheck(tuple(issues), pools, count, maximum, recommended)


def _content_issues(pools: Sequence[CategoryPool]) -> list[Issue]:
    if not pools:  # no content loaded at all: nothing could be enabled (§15.4)
        return [error(codes.NO_ELIGIBLE_WORDS)]
    enabled = [p for p in pools if p.enabled]
    if not enabled:
        return [error(codes.NO_CATEGORY_ENABLED)]
    issues: list[Issue] = []
    for pool in enabled:
        if pool.eligible == 0:
            issues.append(warning(codes.CATEGORY_EMPTY, category=pool.category_id))
        elif pool.eligible < SMALL_POOL_THRESHOLD:
            issues.append(info(codes.SMALL_POOL, category=pool.category_id, size=pool.eligible))
    if all(p.eligible == 0 for p in enabled):
        issues.append(error(codes.NO_ELIGIBLE_WORDS))
    return issues
