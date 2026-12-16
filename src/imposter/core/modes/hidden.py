"""Hidden Imposter (spec §13.4).

Every card reads "Your word". Regular players get the secret word; imposters get one
related word (shared by all imposters) and are not told their role. Cards carry no role
field, so the UI cannot present them differently (S2, D-23).
"""

from __future__ import annotations

from collections.abc import Mapping

from imposter.content.catalog import ContentCatalog
from imposter.content.model import WordEntry
from imposter.core.config import GameConfig, OptionValue
from imposter.core.modes.base import (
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
from imposter.core.wordbag import choose_alternate
from imposter.shared.errors import ContentError
from imposter.shared.issues import Issue


class HiddenMode:
    """Hidden Imposter: imposters receive a related word instead of the secret."""

    id = "hidden"
    options: tuple[OptionDescriptor, ...] = ()

    def max_imposters(self, players: int) -> int:
        """Imposters are a strict minority."""
        return max_imposters(players)

    def is_eligible(self, entry: WordEntry, options: Mapping[str, OptionValue]) -> bool:
        """A word needs at least one valid related word (same category)."""
        return bool(entry.related)

    def custom_word_fields(self, options: Mapping[str, OptionValue]) -> CustomWordFields:
        """An alternate word is required; hints do not apply."""
        return CustomWordFields(alternate=FieldRequirement.REQUIRED)

    def validate(self, config: GameConfig, catalog: ContentCatalog) -> list[Issue]:
        """No Hidden-specific configuration issues (G06 is a common warning)."""
        return []

    def deal(self, context: DealContext) -> Deal:
        """Deal role-free cards; only the word text differs between roles."""
        exposed: tuple[str, ...] = ()
        if context.custom is not None:
            alternate = context.custom.alternate or ""
        else:
            entry_id = context.secret.entry_id
            entry = context.catalog.get_entry(entry_id) if entry_id else None
            if entry is None or not entry.related:
                raise ContentError("secret word has no related word")
            alternate_id = choose_alternate(entry.related, context.used_in_category, context.rng)
            alternate = context.catalog.entry(alternate_id).word
            exposed = (alternate_id,)
        if not alternate:
            raise ContentError("no alternate word")
        label = context.secret.category_label if context.show_category else None
        cards = {
            player_id: PlayerCard(
                Headline.YOUR_WORD,
                alternate if player_id in context.imposters else context.secret.text,
                label,
            )
            for player_id in context.participants
        }
        return Deal(
            cards=cards, details=ResultDetails(alternate=alternate), exposed_entries=exposed
        )
