"""Classic Imposter (spec §13.3).

Regular players see the secret word; imposters see "You are the imposter" and, when hints
are on, one hint shared by every imposter. Cards use the same neutral layout for every role.
"""

from __future__ import annotations

from collections.abc import Mapping

from imposter.content.catalog import ContentCatalog
from imposter.content.model import WordEntry
from imposter.core.config import GameConfig, OptionValue
from imposter.core.modes.base import (
    BoolOption,
    CustomWordFields,
    Deal,
    DealContext,
    FieldRequirement,
    Headline,
    OptionDescriptor,
    PlayerCard,
    ResultDetails,
)
from imposter.core.rules import max_imposters
from imposter.core.wordbag import choose_hint
from imposter.shared.errors import ContentError
from imposter.shared.issues import Issue

HINTS = "hints"


class ClassicMode:
    """Classic Imposter with optional hints (off by default, E-4)."""

    id = "classic"
    options: tuple[OptionDescriptor, ...] = (BoolOption(HINTS, default=False),)

    def max_imposters(self, players: int) -> int:
        """Imposters are a strict minority."""
        return max_imposters(players)

    def is_eligible(self, entry: WordEntry, options: Mapping[str, OptionValue]) -> bool:
        """With hints on, a word needs at least one usable hint."""
        return bool(entry.hints) if options.get(HINTS) is True else True

    def custom_word_fields(self, options: Mapping[str, OptionValue]) -> CustomWordFields:
        """With hints on, the setter must enter a hint or choose "No hint"."""
        hint = FieldRequirement.REQUIRED if options.get(HINTS) is True else FieldRequirement.HIDDEN
        return CustomWordFields(hint=hint)

    def validate(self, config: GameConfig, catalog: ContentCatalog) -> list[Issue]:
        """No Classic-specific configuration issues."""
        return []

    def deal(self, context: DealContext) -> Deal:
        """Deal neutral cards; imposters share one hint when hints are on."""
        hints_on = context.options.get(HINTS) is True
        hint: str | None = None
        if hints_on:
            if context.custom is not None:
                hint = None if context.custom.no_hint else context.custom.hint
            else:
                entry_id = context.secret.entry_id
                entry = context.catalog.get_entry(entry_id) if entry_id else None
                if entry is None or not entry.hints:
                    raise ContentError("secret word has no usable hint")
                hint = choose_hint(entry.hints, context.rng)
        label = context.secret.category_label if context.show_category else None
        cards: dict[str, PlayerCard] = {}
        for player_id in context.participants:
            if player_id in context.imposters:
                cards[player_id] = PlayerCard(
                    Headline.YOU_ARE_IMPOSTER, "", label, hint if hints_on else None
                )
            else:
                cards[player_id] = PlayerCard(Headline.YOUR_WORD, context.secret.text, label)
        return Deal(cards=cards, details=ResultDetails(hint_shown=hints_on, hint=hint))
