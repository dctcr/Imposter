# Imposter
Imposter Game with added configuration: an offline, single-device, pass-and-play social deduction party game for desktop (Python + PySide6).

One device goes around the table. Each player privately looks at a card: most see the secret word, and the imposters don't (Classic), or see a different, related word (Hidden). Then everyone talks, and the group tries to find the imposters.

## Project status

**MVP implemented and audited (v0.1.0).** CI builds and tests the app for Windows, macOS (Apple silicon and Intel) and Linux, and collects the archives into a draft GitHub Release, which is published by hand. Still open before publishing: manual playtesting, a content review, an app icon, and a first launch from Finder and Explorer on real machines (Gatekeeper and SmartScreen). See [`docs/AUDIT.md`](docs/AUDIT.md) and [`docs/ROADMAP.md`](docs/ROADMAP.md).

- Two modes: **Classic** (with optional shared hints) and **Hidden** (imposters get a related word), 1 or more imposters, 3–20 players.
- Fair imposter rotation (Balanced selection over a 20-round history) and words that don't repeat until a category is used up (word bags).
- Custom words, from a player who then sits out or from someone outside the game.
- Private reveal: each player confirms who they are before their card shows, with a short lockout against double taps, auto-hide when the window loses focus, and a pause overlay.
- A persistent roster, configuration and history, with atomic saves, backups and recovery from damaged files.
- 602 bundled words in 4 categories, plus user content packs. Fully offline.

## System requirements

| System | Download | Needs |
|---|---|---|
| Windows | `ImposterGame-<version>-windows-x64.zip` | Windows 10 or 11, 64-bit (x64) |
| macOS, Apple silicon | `ImposterGame-<version>-macos-arm64.zip` | macOS 14.4 (Sonoma) or later |
| macOS, Intel | `ImposterGame-<version>-macos-x64.zip` | macOS 14.4 (Sonoma) or later |
| Linux | `ImposterGame-<version>-linux-x64.tar.gz` | x64 with glibc 2.35 or later, such as Ubuntu 22.04 or Debian 12 and newer, with an X11 or Wayland desktop |

CI tests every archive after unpacking it, on these systems:

- Windows Server 2025, which shares its base with Windows 11 24H2.
- macOS 15 on Apple silicon and Intel, and macOS 26 on Apple silicon.
- Linux: Ubuntu 22.04 (X11 and Wayland), Ubuntu 24.04, Debian 12, Fedora and Arch Linux.

GitHub no longer offers macOS 14 machines, so CI can't test 14.4 to 14.x. They are checked by hand before a release.

Not supported:

- macOS before 14.4: Qt 6.12 needs 14.4. On an older Mac, macOS says the app needs a newer version.
- Linux with an older glibc, such as Ubuntu 20.04, Debian 11 or RHEL 8.
- Linux distributions built on musl, such as Alpine.
- 32-bit systems.
- Linux on ARM64: there is no build yet. Windows on Arm may run the x64 build through emulation, but this is untested.

**Linux libraries.** The archive bundles Qt and most of what it needs. The OpenGL, EGL and X11 base libraries come from the system, and on Wayland the Wayland client libraries. A desktop installation has them; a minimal or server installation may need:

```bash
sudo apt install libgl1 libegl1 libxcb1 libfontconfig1                # Debian, Ubuntu
```

```bash
sudo dnf install mesa-libGL mesa-libEGL libxcb fontconfig             # Fedora
```

```bash
sudo pacman -S --needed mesa libxcb fontconfig                        # Arch Linux
```

## Installing a release build

The builds need no Python. Download the archive for your system (see [System requirements](#system-requirements)) from the [Releases](https://github.com/dctcr/Imposter/releases) page. Each **Build** workflow run also keeps them as artifacts for 30 days. Unpack the archive anywhere.

- **Windows:** right-click the archive, choose **Extract All**, then run `ImposterGame\ImposterGame.exe` from the extracted folder. Opening the `.exe` inside the zip doesn't work. The build is not signed, so SmartScreen may warn on the first launch: choose **More info**, then **Run anyway**.
- **macOS:** move `ImposterGame.app` to Applications and open it. The build is not signed with an Apple Developer ID or notarized, so macOS refuses to open it the first time: close the message, but don't move the app to the Bin. Then open **System Settings → Privacy & Security**, scroll to **Security**, choose **Open Anyway** next to the message about ImposterGame, and confirm. Later launches open normally.
- **Linux:** run `ImposterGame/ImposterGame` from the extracted folder.

### Checking a download

Each release lists the SHA-256 checksum of every archive in `SHA256SUMS.txt`. To check a download, compute its checksum and compare it with the archive's line in that file. PowerShell prints the checksum in capitals.

```powershell
Get-FileHash ImposterGame-<version>-windows-x64.zip
```

```bash
shasum -a 256 ImposterGame-<version>-macos-arm64.zip
```

```bash
sha256sum --check --ignore-missing SHA256SUMS.txt
```

The last command is for Linux: run it in the folder that holds the archive and `SHA256SUMS.txt`.

### Linux troubleshooting

If the app doesn't start, run it from a terminal. Qt then names what's missing. To see which platform plugins Qt tries and why one fails, run:

```bash
QT_DEBUG_PLUGINS=1 ./ImposterGame/ImposterGame
```

Qt uses Wayland on a Wayland desktop and X11 elsewhere. To choose one yourself, use X11 (XWayland on a Wayland desktop):

```bash
QT_QPA_PLATFORM=xcb ./ImposterGame/ImposterGame
```

or native Wayland:

```bash
QT_QPA_PLATFORM=wayland ./ImposterGame/ImposterGame
```

- *Could not load the Qt platform plugin "xcb"*: a system library is missing. Install the packages under [System requirements](#system-requirements). To list what's missing, run `ldd ImposterGame/_internal/PySide6/Qt/plugins/platforms/libqxcb.so | grep "not found"`.
- ``version `GLIBC_2.35' not found``: the system is older than the glibc baseline above.
- The log is in the data folder: `~/.local/share/ImposterGame/logs/imposter.log`.

### Updating, uninstalling and known issues

**Updating:** replace the app folder (or `.app`) with the new one. Players, settings, history and your own word packs (in `packs/`) live in the per-user data folder, so an update keeps them:

- Windows: `%APPDATA%\ImposterGame\`
- macOS: `~/Library/Application Support/ImposterGame/`
- Linux: `~/.local/share/ImposterGame/` (or under `$XDG_DATA_HOME`)

**Uninstalling:** delete the app folder. To also remove players and history, delete the data folder.

**Known issues:**

- The unsigned builds trigger the warnings above.
- The app uses the default icon.
- A round in progress is lost if the app crashes (by design: secrets are never written to disk).

More in [`docs/AUDIT.md`](docs/AUDIT.md#known-issues).

## Requirements (running from source)

- Python 3.12 or newer. Development and the release builds use 3.13 (`.python-version`); CI also runs the tests on 3.12.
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
| `--gui-smoke-test[=PLATFORM]` | Open the real window and play one round by itself, with a throwaway data folder unless `--data-dir` is given, then exit (0 on success). With `PLATFORM` (`cocoa`, `windows`, `xcb`, `wayland`), fail if Qt uses another display platform |
| `--version` | Print the version |

By default, user data lives in the per-user data folder listed under [Updating](#updating-uninstalling-and-known-issues) (spec §10.4). User content packs go in its `packs/` folder.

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

The build is for the system and processor architecture of the Python that runs PyInstaller. Then check the built app on the real display:

```bash
dist/ImposterGame/ImposterGame --gui-smoke-test
```

On macOS the executable is `dist/ImposterGame.app/Contents/MacOS/ImposterGame`. On a machine without a display, run `--self-test` with `QT_QPA_PLATFORM=offscreen` instead. `tools/inspect_bundle.py` checks the oldest system the build's binaries need: the macOS deployment targets against `LSMinimumSystemVersion`, and the Linux glibc symbol versions against the documented baseline.

CI builds the four archives on version tags, on demand and whenever the packaging changes (`.github/workflows/build.yml`). Each archive is unpacked into a fresh folder, compared file by file with the build, and tested there: the self-test, then the GUI smoke test on the system's own display (Cocoa, Windows, X11 under Xvfb, Wayland under a headless Weston). The Apple silicon build is also tested on macOS 26, and the Linux build on other distributions.

**Releasing:** set the version in `src/imposter/__init__.py` and date its changelog section (`## [x.y.z] - YYYY-MM-DD`). Then push the tag `vx.y.z`, or run the **Build** workflow with **Draft release** checked. Once every build and test has passed, the `release` job checks that the tag matches the version, writes `SHA256SUMS.txt` and creates a draft GitHub Release with the archives, the checksums and notes from this README and the changelog (`tools/release_notes.py`). Publishing the draft is a manual step, and it creates the tag on the commit the draft was built from, so build the draft from the commit you mean to release (normally `main`).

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
tools/              selection simulator, legacy content converter, build inspector, release notes
packaging/          PyInstaller spec and the bundled license texts
docs/               specification, content guide, roadmap, audit
```

Layers depend only downward (`shared ← content ← core ← persistence ← app ← ui`). `tests/test_architecture.py` enforces this.

## Documentation

- [`docs/SPECIFICATION.md`](docs/SPECIFICATION.md): the authoritative specification. It covers requirements, game rules, architecture, content and data schemas, algorithms, UI, edge cases, testing, and the decision log (Appendix A).
- [`docs/CONTENT_GUIDE.md`](docs/CONTENT_GUIDE.md): how to write and validate word categories and user packs.
- [`docs/ROADMAP.md`](docs/ROADMAP.md): milestone checklist and what's next.
- [`docs/AUDIT.md`](docs/AUDIT.md): the post-MVP audit. It covers findings, fixes, release readiness and the feature roadmap.

## Trademarks

Imposter Game is an independent project. It is not affiliated with or endorsed by Marvel, Disney or their rights holders. The "Marvel Characters" word category uses character names only to refer to the characters, with no logos or artwork. All third-party names and trademarks belong to their respective owners.

## License

Apache License 2.0 (see `LICENSE`). The bundled Gabarito and Nunito fonts are under the SIL Open Font License (`OFL-Gabarito.txt` and `OFL.txt` in `src/imposter/ui/assets/fonts/`). Release builds include Qt and Qt for Python (PySide6) under the GNU LGPL v3. They ship all the license texts in their `licenses/` folder.
