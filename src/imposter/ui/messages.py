"""Issue codes → translatable messages (spec §14.8: one module maps every code).

The core and persistence layers return codes with numeric or ID parameters only; this module
turns them into short, friendly, imperative English through Qt's translation system.
Category IDs in parameters are shown as category names when a resolver is given.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping

from PySide6.QtCore import QCoreApplication

from imposter.content.codes import CODES
from imposter.shared.issues import Issue, ParamValue


def tr(text: str) -> str:
    """Translate a UI string (context ``Imposter``)."""
    return QCoreApplication.translate("Imposter", text)


def _plural(count: object, one: str, many: str) -> str:
    return one if count == 1 else many


def _too_few(p: Mapping[str, ParamValue]) -> str:
    missing = int(p.get("minimum", 3)) - int(p.get("count", 0))
    if p.get("setter_excluded"):
        return tr("The word setter sits out: add {n} more {players} to play a custom word.").format(
            n=missing, players=_plural(missing, tr("player"), tr("players"))
        )
    return tr("Add {n} more {players} to start.").format(
        n=missing, players=_plural(missing, tr("player"), tr("players"))
    )


_TEMPLATES: dict[str, str | Callable[[Mapping[str, ParamValue]], str]] = {
    # players
    "P01": "Enter a name.",
    "P02": "Names can be at most {limit} characters.",
    "P03": "Names can't contain control characters.",
    "P04": "Someone already has that name.",
    "P05": "The player list is full ({limit} players).",
    "P06": "At most {limit} players can play at once.",
    "P07": "That player no longer exists.",
    "P08": "{limit} players are already playing, so the new player sits out for now.",
    "P09": "That removal can no longer be undone.",
    # configuration
    "G01": _too_few,
    "G02": "At most {maximum} players can play at once ({count} are playing).",
    "G03": "{count} imposters is too many for this group: the maximum is {maximum}.",
    "G04": "Choose at least one difficulty.",
    "G05": "{count} imposters is more than recommended ({recommended}).",
    "G06": "With {count} imposters in Hidden mode, the imposters all get the same word.",
    "G07": "Choose a game mode.",
    "G08": "Turn on at least one category.",
    "C01": "{category} has no words for these settings and is skipped.",
    "C02": "No words match these settings: turn on more categories or difficulties.",
    "C03": "{category} has only {size} words for these settings, so words will repeat often.",
    # custom words
    "W01": "Choose who sets the word.",
    "W02": "The word setter must be one of the players.",
    "W03": "Enter a secret word.",
    "W04": "The secret word can be at most {limit} characters.",
    "W05": 'Enter a hint for the imposters, or choose "No hint".',
    "W06": "The hint can be at most {limit} characters.",
    "W07": "The hint can't contain the secret word.",
    "W08": "Enter the imposters' word.",
    "W09": "The imposters' word can be at most {limit} characters.",
    "W10": "The imposters' word must differ from the secret word.",
    "W11": "The category label can be at most {limit} characters.",
    "W12": "The hint shares part of the secret word, so the imposters may guess it.",
    # user data
    "U01": "Your {file} were damaged, so the last good copy was restored.",
    "U02": "Your {file} were damaged and could not be restored, so the defaults are used.",
    "U03": "Your {file} were saved by a newer version of the game. They are left untouched,"
    " and changes this session won't be saved.",
    "U04": "Your {file} were upgraded to the new format.",
    "U05": "A setting in your {file} was invalid and was reset ({field}).",
    "U06": "{count} damaged {entries} in your {file} were dropped.",
    "U07": "{count} saved {players} had to be repaired (name, ID or color).",
    "U08": "Only {limit} players can play at once: {count} now sit out.",
    "U09": "Your {file} couldn't be saved. The game will try again.",
    "U10": "The game can't save to its data folder: changes won't be kept.",
    "U11": "Your {file} were upgraded to the new format, but a copy of the old file couldn't"
    " be kept, so they are left as they were: changes won't be saved this session.",
    # content notices
    "K01": "No word lists could be loaded. You can still play with custom words.",
    "K02": "{count} word {files} could not be loaded.",
    "K03": "{count} selected {categories} no longer exist and were turned off.",
    "K04": "Your own word packs have {count} {problems}: see Settings → Content.",
}

_FILES = {"settings": "settings", "roster": "players", "history": "game history"}


def issue_text(issue: Issue, category_name: Callable[[str], str] | None = None) -> str:
    """The message for an issue (content codes fall back to their summaries)."""
    params: dict[str, ParamValue] = dict(issue.params)
    if "file" in params:
        params["file"] = tr(_FILES.get(str(params["file"]), str(params["file"])))
    if "category" in params and category_name is not None:
        params["category"] = category_name(str(params["category"]))
    count = params.get("count")
    params.setdefault("players", _plural(count, tr("player"), tr("players")))
    params.setdefault("entries", _plural(count, tr("entry"), tr("entries")))
    params.setdefault("files", _plural(count, tr("file"), tr("files")))
    params.setdefault("categories", _plural(count, tr("category"), tr("categories")))
    params.setdefault("problems", _plural(count, tr("problem"), tr("problems")))
    template = _TEMPLATES.get(issue.code)
    if callable(template):
        return template(params)
    if template is not None:
        try:
            return tr(template).format(**params)
        except (KeyError, IndexError, ValueError):
            return tr(template)
    info = CODES.get(issue.code)
    summary = info.summary if info is not None else tr("Unexpected problem")
    where = f" ({issue.location})" if issue.location else ""
    return f"{issue.code}{where}: {summary}"


QUICK_FIX_CODES = frozenset({"G03", "G04", "G08"})
"""Codes the lobby and options screens offer a one-click fix for (spec §14.5)."""


# ---------------------------------------------------------------------- display names
_MODE_NAMES = {"classic": "Classic", "hidden": "Hidden"}
_MODE_DESCRIPTIONS = {
    "classic": "Imposters know they're the imposter and must blend in.",
    "hidden": "Imposters get a similar word and don't know they're the imposter.",
}
_OPTION_LABELS = {("classic", "hints"): "Give the imposters a hint"}
_DIFFICULTIES = {"easy": "Easy", "medium": "Medium", "hard": "Hard"}
_STRATEGIES = {
    "balanced": ("Balanced", "Players who were imposter recently are picked less often."),
    "random": ("Random", "Every player has the same chance every round."),
}
_WEIGHTINGS = {
    "equal_category": ("Each category equally", "Small categories come up as often as big ones."),
    "equal_word": ("Each word equally", "Big categories come up more often."),
}


def mode_name(mode_id: str) -> str:
    """A mode's display name."""
    return tr(_MODE_NAMES.get(mode_id, mode_id))


def mode_description(mode_id: str) -> str:
    """A mode's one-line description."""
    return tr(_MODE_DESCRIPTIONS.get(mode_id, ""))


def option_label(mode_id: str, key: str) -> str:
    """The label of a mode option."""
    return tr(_OPTION_LABELS.get((mode_id, key), key.replace("_", " ").capitalize()))


def difficulty_name(value: str) -> str:
    """A difficulty's display name."""
    return tr(_DIFFICULTIES.get(value, value))


def strategy_text(value: str) -> tuple[str, str]:
    """An imposter-selection strategy's name and one-line explanation."""
    name, explanation = _STRATEGIES.get(value, (value, ""))
    return tr(name), tr(explanation)


def weighting_text(value: str) -> tuple[str, str]:
    """A category weighting's name and one-line explanation."""
    name, explanation = _WEIGHTINGS.get(value, (value, ""))
    return tr(name), tr(explanation)


def plural(count: int, one: str, many: str) -> str:
    """``one`` or ``many`` (already translated) by count."""
    return one if count == 1 else many


_OPTION_SUMMARIES = {("classic", "hints"): ("Hints on", "Hints off")}


def option_summary(mode_id: str, key: str, value: object) -> str | None:
    """A short "Hints on"-style summary of a boolean mode option, if it has one."""
    texts = _OPTION_SUMMARIES.get((mode_id, key))
    if texts is None:
        return None
    return tr(texts[0] if value is True else texts[1])


def clock_text(seconds: float) -> str:
    """``m:ss``, rounded up so the display reaches 0:00 exactly when the time is up."""
    whole = max(0, math.ceil(seconds - 1e-9))
    return f"{whole // 60}:{whole % 60:02d}"
