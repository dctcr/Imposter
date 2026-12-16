# Imposter
Imposter Game with added configuration: an offline, single-device, pass-and-play social deduction party game for desktop (Python + PySide6).

One device goes around the table. Each player privately looks at a card: most see the secret word, and the imposters don't (Classic), or see a different, related word (Hidden). Then everyone talks, and the group tries to find the imposters.

## Project status

**MVP implemented and audited (v0.1.0).** CI builds the app for Windows, macOS and Linux. Before tagging the release, three things are still open: manual playtesting, a content review and an app icon. See [`docs/AUDIT.md`](docs/AUDIT.md) and [`docs/ROADMAP.md`](docs/ROADMAP.md).

- Two modes: **Classic** (with optional shared hints) and **Hidden** (imposters get a related word), 1 or more imposters, 3–20 players.
- Fair imposter rotation (Balanced selection over a 20-round history) and words that don't repeat until a category is used up (word bags).
- Custom words, from a player who then sits out or from someone outside the game.
- Private reveal: each player confirms who they are before their card shows, with a short lockout against double taps, auto-hide when the window loses focus, and a pause overlay.
- A persistent roster, configuration and history, with atomic saves, backups and recovery from damaged files.
- 602 bundled words in 4 categories, plus user content packs. Fully offline.

## Installing a release build

The builds need no Python. Download the archive for your system: `ImposterGame-<version>-<os>-<arch>`, from the **Build** workflow's artifacts or a release. Unpack it anywhere.

- **Windows:** run `ImposterGame\ImposterGame.exe`. The build is not signed, so SmartScreen may warn on the first launch: choose **More info**, then **Run anyway**.
- **macOS (Apple silicon):** move `ImposterGame.app` to Applications. The build is not signed or notarized, so the first time, Control-click the app and choose **Open**. If macOS still refuses, open **System Settings → Privacy & Security** and choose **Open Anyway**.
- **Linux (x64):** run `ImposterGame/ImposterGame`. Qt needs the usual X11 libraries. On a minimal system, install `libxcb-cursor0` if the app doesn't start.

**Updating:** replace the app folder (or `.app`) with the new one. Players, settings, history and your own word packs live in the per-user data folder (below), so an update keeps them.

**Uninstalling:** delete the app folder. To also remove players and history, delete the data folder.

**Known issues:**

- The unsigned builds trigger the warnings above.
- The app uses the default icon.
- A round in progress is lost if the app crashes (by design: secrets are never written to disk).

More in [`docs/AUDIT.md`](docs/AUDIT.md#known-issues).

## Requirements (running from source)

- Python 3.13 (see `.python-version`)
- [uv](https://docs.astral.sh/uv/) (recommended). Plain `pip` works too.
- On Linux without a desktop, the offscreen Qt platform needs `libegl1`.

## Setup and launch

```bash
uv sync
```

```bash
uv run imposter-game
```

`uv run python -m imposter` starts the same app. Options:

| Option | Effect |
|---|---|
| `--data-dir PATH` | Keep players, settings and history in `PATH` instead of the per-user app data folder |
| `--debug` | Verbose logging, also to the console |
| `--seed N` | Seed the random generator (development only) |
| `--self-test` | Run a headless check and exit (0 on success) |
| `--version` | Print the version |

By default, user data lives in the per-user app data folder (spec §10.4):

- Linux: `~/.local/share/ImposterGame/`
- Windows: `%APPDATA%\ImposterGame\`
- macOS: `~/Library/Application Support/ImposterGame/`

User content packs go in its `packs/` folder.

Without uv, run the setup inside a virtual environment:

```bash
pip install -e .
```

Then launch:

```bash
imposter-game
```

## Development

Run every suite: unit, scenario, statistical and GUI. GUI tests run offscreen automatically.

```bash
uv run pytest
```

Skip the slow suites (statistics, long sessions and the GUI random walk):

```bash
uv run pytest -m "not slow"
```

Lint and format check:

```bash
uv run ruff check src tests tools && uv run ruff format --check src tests tools
```

Type check:

```bash
uv run mypy
```

Validate the bundled content as a release would:

```bash
uv run imposter-content validate --strict
```

Build the release app for the current OS (PyInstaller, one-folder). The result is in `dist/`:

```bash
uv sync --group build && uv run pyinstaller packaging/imposter.spec --noconfirm --clean
```

Then check the built app:

```bash
dist/ImposterGame/ImposterGame --self-test
```

On macOS the executable is `dist/ImposterGame.app/Contents/MacOS/ImposterGame`. Headless machines need `QT_QPA_PLATFORM=offscreen`. CI builds all three systems on version tags and whenever the packaging changes (`.github/workflows/build.yml`).

`tools/simulate_selection.py` reproduces the imposter-selection statistics (spec Appendix C). `tools/convert_legacy_content.py` converts legacy word lists. CI runs the same checks on every push (`.github/workflows/ci.yml`).

## Repository layout

```
src/imposter/
  shared/           text normalization, issues, errors, ID factories
  content/          content model, parser, validator, catalog, loader, CLI
  core/             rules, players, configuration, selection, word bag, modes, round, session
  persistence/      atomic JSON store, migrations, codecs, repositories
  app/              AppServices (use cases), views, notices, timer, logging
  ui/               PySide6 window, screens, widgets, theme, assets (the only layer importing Qt)
  data/categories/  bundled categories (JSON, schema v1)
tests/              unit suites per layer, scenarios/, stats/, ui/, fixtures/
tools/              selection simulator, legacy content converter
packaging/          PyInstaller spec and the bundled license texts
docs/               specification, content guide, roadmap, audit
```

Layers depend only downward (`shared ← content ← core ← persistence ← app ← ui`). `tests/test_architecture.py` enforces this.

## Documentation

- [`docs/SPECIFICATION.md`](docs/SPECIFICATION.md): the authoritative specification. It covers requirements, game rules, architecture, content and data schemas, algorithms, UI, edge cases, testing, and the decision log (Appendix A).
- [`docs/CONTENT_GUIDE.md`](docs/CONTENT_GUIDE.md): how to write and validate word categories and user packs.
- [`docs/ROADMAP.md`](docs/ROADMAP.md): milestone checklist and what's next.
- [`docs/AUDIT.md`](docs/AUDIT.md): the post-MVP audit. It covers findings, fixes, release readiness and the feature roadmap.

## License

Apache License 2.0 (see `LICENSE`). The bundled Nunito font is under the SIL Open Font License (`src/imposter/ui/assets/fonts/OFL.txt`). Release builds include Qt and Qt for Python (PySide6) under the GNU LGPL v3. They ship all three license texts in their `licenses/` folder.
