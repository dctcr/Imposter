"""Same seed, same sequence, independent of the hash seed (spec §12.9, NFR-5)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SCRIPT = """
import random
from imposter.content.load import ContentRoot, load_content
from imposter.content.model import Source
from imposter.core.config import GameConfig, CategoryWeighting
from imposter.core.players import Player
from imposter.core.session import GameSession
from imposter.shared.ids import SequentialIds
from pathlib import Path
import dataclasses, datetime
catalog = load_content([ContentRoot(Path(r"{root}"), Source.BUNDLED, "bundled")]).catalog
ids = SequentialIds()
players = [Player(ids(), f"P{{i}}", True, 0) for i in range(6)]
session = GameSession(catalog=catalog, rng=random.Random(1234), id_factory=SequentialIds(1000),
                      clock=lambda: datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC))
out = []
for mode in ["classic", "hidden"] * 15:
    config = dataclasses.replace(GameConfig(mode=mode, imposter_count=2),
                                 weighting=CategoryWeighting.EQUAL_WORD)
    rnd, _ = session.start_round(config, players)
    while rnd.phase.value != "discussion":
        rnd.reveal(); rnd.conceal()
    result, _ = session.show_results()
    out.append((result.secret_text, result.imposters, result.starting_player,
                result.details.alternate))
print(out)
"""


def _run(hash_seed: str) -> str:
    root = Path(__file__).resolve().parents[2] / "src" / "imposter" / "data" / "categories"
    env = dict(os.environ, PYTHONHASHSEED=hash_seed)
    completed = subprocess.run(
        [sys.executable, "-c", SCRIPT.format(root=root)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    return completed.stdout


def test_draw_sequence_independent_of_hash_seed() -> None:
    first = _run("1")
    assert first == _run("31337")
    assert first.count("(") >= 30
