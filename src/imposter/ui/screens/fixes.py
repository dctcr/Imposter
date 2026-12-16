"""One-click fixes for configuration issues (spec §14.5: "Use 1 imposter")."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from imposter.app.services import AppServices
from imposter.content.model import ALL_DIFFICULTIES
from imposter.core.config import GameConfig
from imposter.shared.issues import Issue
from imposter.ui.messages import QUICK_FIX_CODES, tr

type Fix = tuple[str, Callable[[], None]]


def _change(code: str, issue: Issue) -> tuple[str, Callable[[GameConfig], GameConfig]] | None:
    if code == "G03":
        count = int(dict(issue.params).get("suggested", 1))
        text = tr("Use 1 imposter") if count == 1 else tr("Use {n} imposters").format(n=count)
        return text, lambda c: replace(c, imposter_count=count)
    if code == "G04":
        return tr("Use every difficulty"), lambda c: replace(c, difficulties=ALL_DIFFICULTIES)
    if code == "G08":
        return tr("Use all categories"), lambda c: replace(
            c, categories=replace(c.categories, use_all=True)
        )
    return None


def quick_fixes(services: AppServices, after: Callable[[], None]) -> Callable[[Issue], Fix | None]:
    """A ``quick_fix`` callback for :class:`IssueList`: applies the change, then ``after()``."""

    def fix(issue: Issue) -> Fix | None:
        if issue.code not in QUICK_FIX_CODES:
            return None
        change = _change(issue.code, issue)
        if change is None:
            return None
        text, transform = change

        def apply() -> None:
            services.update_config(transform(services.config))
            after()

        return text, apply

    return fix
