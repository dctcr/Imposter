"""Content notices (K-codes) and startup reconciliation (spec §9.5 step 8, §15.4).

User-data notices (U-codes) come from :mod:`imposter.persistence.codes`. Notices are issues:
the UI maps each code to a translatable message and shows them as non-blocking banners.
"""

from __future__ import annotations

import logging
from dataclasses import replace

from imposter.content.catalog import ContentCatalog
from imposter.content.load import ContentReport
from imposter.content.model import Source
from imposter.persistence.model import HistoryState, Settings
from imposter.shared.issues import Issue, Severity, error, info, warning

log = logging.getLogger(__name__)

CONTENT_MISSING = "K01"
"""No category could be loaded: database rounds are unavailable, custom words still work."""
CONTENT_FILES_SKIPPED = "K02"
"""Content files were skipped because they are invalid. Params: count."""
CATEGORIES_REMOVED = "K03"
"""Selected categories no longer exist and were removed from the configuration. Params: count."""
USER_PACK_ISSUES = "K04"
"""Problems were found in user content packs (see Settings → Content). Params: count."""


def content_notices(report: ContentReport, catalog: ContentCatalog) -> list[Issue]:
    """Startup notices for the content that was (or was not) loaded."""
    notices: list[Issue] = []
    if catalog.is_empty:
        notices.append(error(CONTENT_MISSING))
    skipped = len(report.skipped_files)
    if skipped:
        notices.append(warning(CONTENT_FILES_SKIPPED, count=skipped))
    user_problems = sum(
        1
        for file in report.files
        if file.source is Source.USER
        for issue in file.issues
        if issue.severity is not Severity.INFO
    )
    if user_problems:
        notices.append(info(USER_PACK_ISSUES, count=user_problems))
    return notices


def reconcile(
    settings: Settings, history: HistoryState, catalog: ContentCatalog
) -> tuple[Settings, bool, bool, list[Issue]]:
    """Align stored data with the loaded content (spec §9.5 step 8).

    Drops unknown category IDs from the configuration (with a notice when the selection is
    in effect) and prunes unknown word IDs and empty bags (debug log only). History entries
    of players who left the roster are kept: they age out on their own. Nothing is changed
    when no content loaded at all, so a broken installation cannot wipe stored data.

    Returns:
        The settings, whether they changed, whether history changed, and notices.
    """
    if catalog.is_empty:
        return settings, False, False, []
    notices: list[Issue] = []
    categories = settings.game.categories
    known = tuple(c for c in categories.selected if catalog.has_category(c))
    settings_changed = known != categories.selected
    if settings_changed:
        removed = len(categories.selected) - len(known)
        log.info("removed %d unknown categories from the configuration", removed)
        if not categories.use_all:
            notices.append(warning(CATEGORIES_REMOVED, count=removed))
        game = replace(settings.game, categories=replace(categories, selected=known))
        settings = replace(settings, game=game)

    def known_word(category_id: str, word_id: str) -> bool:
        entry = catalog.get_entry(word_id)
        return entry is not None and entry.category_id == category_id

    pruned = history.words.prune(known_word)
    if pruned:
        log.debug("pruned %d unknown word IDs from the word history", pruned)
    return settings, settings_changed, pruned > 0, notices
