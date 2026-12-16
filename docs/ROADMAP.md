# Roadmap and milestone checklist

Status of the MVP (v0.1.0) implementation. The specification's milestones (§17, M0–M10)
are grouped into five implementation milestones. Each box is checked only when its code is
merged *and* its tests run green.

## M1 — Application foundation (spec M0, M1, part of M2)

- [x] `pyproject.toml` (hatchling, PEP 735 groups), `uv.lock`, `.python-version`, ruff / mypy / pytest configuration
- [x] `src/` layout, `.gitignore` exception for the PyInstaller spec, `.gitattributes`, `.editorconfig`
- [x] `shared`: text normalization, issues, errors, ID factories
- [x] `content`: model, parser, cross-file validator, catalog, loader (several roots), CLI with strict mode
- [x] Converter tool; bundled content moved into the package and migrated to schema v1
- [x] Content fix E-1 (dodo reference); strict validation passes
- [x] One fixture per validation code; clean valid fixture set
- [x] Core models: rules and limits, roster with stable player IDs, game configuration values
- [x] Architecture test (layer imports, no global randomness, no import cycles, no network modules)
- [x] `docs/CONTENT_GUIDE.md`

## M2 — Core game engine (spec M2–M5)

- [x] Configuration validation (§15.2) and content compatibility (C01–C03)
- [x] Imposter selection: Balanced and Random, multiple imposters, history window, `tools/simulate_selection.py`
- [x] Word bag: category policies, draws with pool-scoped reset, alternates, hints
- [x] Mode interface, Classic, Hidden, registry
- [x] Custom words (setter sits out, validation, database match)
- [x] Round state machine (T1–T14) and `GameSession` commits (§9.3)
- [x] Unit and property suites (§16.3 core, modes, round state machine)

## M3 — Persistence and app services (spec M6)

- [x] `jsonstore`: atomic writes, backups, quarantine, tolerant reads
- [x] Migration framework and codecs; settings, roster and history repositories
- [x] Read-only handling of newer files; recovery notices
- [x] User packs from `<data>/packs`
- [x] `AppServices`, views, discussion timer, logging setup
- [x] Headless end-to-end, restart, corruption and secrecy (S5, S6) suites

## M4 — GUI (spec M7, M8)

- [x] Theme tokens and QSS, theme manager (follows the system scheme), bundled Nunito, navigator, widget library
- [x] Main menu, lobby, game configuration, custom word, reveal (RP1–RP10), discussion, results, settings, how to play, pause overlay
- [x] Entry point: `python -m imposter`, `imposter-game`, `--self-test`, `--data-dir`, `--seed`, single-instance lock, error recovery
- [x] pytest-qt suites (§16.4): smoke in both themes, contrast, secrecy and reveal protections, lobby, options, custom word, discussion, full games, settings, entry point
- [ ] Line-icon set (deferred, D-44)

## M5 — Integration and MVP verification (spec M9 partial)

- [x] Scenario suite (`tests/scenarios/`): player limits, AC-02 group sizes, multiple imposters, churn, cancel and restart in every phase, every mode with database and custom words, missing hints and related words, category selections, pool exhaustion, restarts, malformed content and user data, concealment
- [x] Long randomized sessions through `AppServices` (3 seeds × 700 steps, restarts mid-round, log secrecy)
- [x] Statistical suites (§11.9, §12.9), also end to end through `AppServices` (`tests/stats/`)
- [x] GUI random walk (3 seeds × 500 steps; 20 more seeds run once) and a keyboard-only game (AC-14)
- [x] Defects found and fixed: an Undo toast that followed players into the round, and a refused undo that hid its reason (D-51)
- [x] Coverage targets of §16.1 met (shared 100 %, content 98 %, core 98 %, persistence 97 %, app 98 %; lines and branches)
- [x] CI workflow (`.github/workflows/ci.yml`)
- [x] Final documentation pass: README, CHANGELOG, specification 1.4

## Post-MVP audit (spec M10, part of M9)

Findings, fixes and the readiness assessment are in [`AUDIT.md`](AUDIT.md).

- [x] Technical, gameplay and UI/UX audits, with fixes and regression tests: hint leaks, W12, the Windows rename retry, the lobby at the minimum size, the settings order, unique migration copies, dead code
- [x] PyInstaller spec (`packaging/imposter.spec`): one-folder, windowed, license texts bundled, 145 MB on Linux (budget 150 MB)
- [x] `build.yml`: per-OS builds, `--self-test` on each built app, the size against the budget, archives
- [x] Update safety: `tests/scenarios/test_upgrade.py`
- [x] User documentation: install, first run, update, uninstall, known issues (README)

## Release hardening (audit follow-up)

What was raised and what changed is in [`AUDIT.md`](AUDIT.md#8-follow-up-release-hardening).

- [x] macOS: separate Apple silicon and Intel builds for macOS 14.4 or later, checked file by file (`tools/inspect_bundle.py`)
- [x] Linux: the glibc 2.35 baseline, checked in every build; Qt's GTK theme left out; tested on five distributions
- [x] `--gui-smoke-test` on each unpacked archive: Cocoa, Windows, X11 and Wayland
- [x] Persistence: encoding errors, unavailable packs keep their selection and history, no migration without its copy, the data-folder fallback
- [x] CI tests Python 3.12, Windows and macOS
- [x] Release job: a draft GitHub Release with the four archives, `SHA256SUMS.txt` and generated notes
- [x] Trademark notice; system requirements, checksums and Linux troubleshooting in the README

## Before publishing v0.1.0

- [ ] Manual QA and playtests (§16.6): the first launch from Finder on macOS 14 and 15, from Explorer on Windows 10 and 11, and on a Linux desktop; a cold-start check on a mid-range laptop (NFR-4)
- [ ] Content review of the remaining quality findings (`docs/CONTENT_GUIDE.md`, audit G-7)
- [ ] App icon, plus a Windows version resource
- [ ] Line-icon set (deferred, D-44)
- [ ] Review and publish the draft release `v0.1.0` that the Build workflow made; publishing creates the tag

## Next versions (proposed; see [`AUDIT.md`](AUDIT.md#6-feature-expansion-roadmap))

1. **v0.2:** voting and elimination, and saved presets.
2. **v0.3:** word-pack import and export.
3. **v0.4:** the in-app category editor and player statistics.
4. **Later, on demand:** rule variants, hint difficulty, localization. Mobile would be a separate project.
