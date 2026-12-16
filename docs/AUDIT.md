# Post-MVP audit (v0.1.0)

An audit of the implemented MVP as a product: code, gameplay, interface and release
readiness. It records what was checked, what was found, what was fixed, and what is
recommended next. The specification stays authoritative. Decisions taken here are in its
decision log (D-52 to D-54), and its change log (Appendix F, version 1.5) lists what changed.

**Method.**

- **Code:** read every module of `app`, `persistence` and `core` plus the reveal, lobby and settings screens.
- **Static checks:** ruff, mypy (strict), radon (complexity), vulture (dead code), pylint's duplicate-code check.
- **Content:** strict validation plus an analysis of hint and related-word coverage.
- **Interface:** every screen rendered in both themes, at the minimum (720 × 540) and default (1100 × 760) window sizes.
- **Packaging:** a PyInstaller build made and run on Linux, plus CI builds on Windows, macOS and Linux.
- **Tests:** the full suite after every change.

**Severity scale.**

| Severity | Meaning |
|---|---|
| High | Wrong results, lost data, or a broken game |
| Medium | A real problem players or maintainers will meet |
| Low | An annoyance, or a risk in rare conditions |
| Info | No change needed |

Cost: S (under an hour), M (a day), L (several days).

## 1. Technical audit

The architecture holds up:

- **Layers:** the layers (`shared ← content ← core ← persistence ← app ← ui`) are enforced by a test, and there are no import cycles.
- **State and errors:** round state lives in one state machine with phase guards, and saves never raise into the UI (they become notices).
- **Dependencies:** there is one runtime dependency, pinned.
- **Complexity:** pylint finds no duplicated code, and radon finds no function above complexity C (the highest is `validate_custom_word` at 20).
- **Exception handling:** broad `except` clauses appear only where they belong, at the composition root and in error recovery.

No High findings.

| ID | Finding | Severity | Cost | Status |
|---|---|---|---|---|
| T-1 | On Windows a virus scanner, indexer or sync tool can hold a just-written file, so the atomic rename fails with *access denied*. The save was then lost until the next one, with a "couldn't save" notice. | Medium | S | **Fixed:** up to 4 retries (≤ 0.5 s), Windows only (D-53) |
| T-2 | A second migration from the same schema version (e.g. after a downgrade) overwrote the earlier `backups/<name>.v<N>.json`. | Low | S | **Fixed:** unique names |
| T-3 | Dead code: `ContentCatalog.has_entry`, `DISCUSSION_PHASES`, `ROUND_SCREENS`, `RevealScreen.card_texts`, and the unused tokens `SPACING`, `RADIUS_PILL` and `REDUCED_MOTION_MS`. `WINDOW_DEFAULT` duplicated the persistence default. | Low | S | **Fixed:** removed |
| T-4 | When a user pack is temporarily unreadable (e.g. a typo while editing), start-up reconciliation drops its category from a saved selection and prunes its word history (§9.5 step 8). After the file is fixed, the category has to be selected again. | Low | M | Recommended: reconcile only against categories whose file loaded; changes §9.5 |
| T-5 | If `backups/` is not writable but the data folder is, a migration goes ahead without the pre-migration copy (the failure is only logged). | Low | S | Recommended before the first schema v2: don't save a migrated file whose copy failed. No exposure today: every file is at v1 |
| T-6 | Four `assert`s narrow types for invariants. Python's `-O` would remove them. | Info | — | The build keeps `optimize=0` explicitly |
| T-7 | `ContentOverview.files_loaded` is filled from `categories_loaded`. The numbers are equal today (one category per file); only the name is wrong. | Info | S | Left as is |
| T-8 | `ui/window.py` imports `PauseOverlay` inside a method, because the screens import the window module. | Info | — | Acceptable; commented in the code |

**Performance.** Every NFR-4 budget is met, measured from source in this container:

| Measure | Result | Budget |
|---|---|---|
| Content load | 31 ms | 200 ms |
| Round start | 0.5 ms | 50 ms |
| Screen change | 11 ms median, 31 ms worst | 100 ms |
| Start to window shown | 0.26–0.45 s | 3 s |
| Packaged self-test | about 0.3 s | — |

The packaged self-test covers Qt start-up, content, fonts and one round. A cold start on a real laptop still needs a manual check (§5).

**Documentation accuracy.**

- The README, the roadmap and the content guide matched the code. Two items were stale: packaging was listed as "Later", and the content guide's hint-leak table was still open.
- Both are updated.

## 2. Gameplay audit

| ID | Finding | Severity | Cost | Status |
|---|---|---|---|---|
| G-1 | Eight bundled hints gave the word away, e.g. "Grass" for *Grasshopper* and "Glass" for *Magnifying Glass*. An imposter who draws one can simply name the word (spec Appendix B, H04). | Medium | S | **Fixed:** replaced; strict validation now has 0 warnings, and a test keeps H04 at zero |
| G-2 | A custom hint was blocked only if it contained the whole word, so "Grass" for *Grasshopper* passed silently. | Low | S | **Fixed:** new warning W12, using the same rule as H04; the setter can still start (D-52) |
| G-3 | **Imposter selection** is fair and not predictable. A fresh run (`tools/simulate_selection.py`, 3 000 rounds × 3 seeds) gives a repeat ratio of 0.52–0.56 for one imposter (acceptance ≤ 0.65) and 0.64–0.79 for several (≤ 0.90), guessability ≤ 1.40 × chance (the worst case is N = 3), and every χ² p ≥ 0.43, consistent with equal shares. This agrees with Appendix C. | Info | — | No change. Random is one click away for groups who prefer it |
| G-4 | **Starting player:** uniform, and independent of roles (D-22). It gives nothing away. | Info | — | No change |
| G-5 | **Role concealment:**<br>• Hidden cards carry no role.<br>• Classic cards share one layout.<br>• Losing focus hides the card.<br>• History is written only after a round closes, and logs never hold secrets (tested).<br>One residual tell remains: with hints on, a Classic imposter's card has one more line ("Hint: …"). Only someone looking at the screen can see it, and the reveal flow already guards against that. | Low | S | Accepted: padding crew cards with an empty line would look odd |
| G-6 | **Multiple imposters** share one hint (Classic) or one word (Hidden). This is by design; G06 warns about it in Hidden. | Info | — | No change; "a different word per imposter" is on the roadmap as a rule variant |
| G-7 | **Content quality, still open:**<br>• 10 identical hint sets (H07);<br>• 28 related pairs sharing a name token (R07), e.g. *Hulk* and *She-Hulk* as a Hidden pair;<br>• 7 words in two categories (E07), e.g. *Crab* as an animal and as food. When both categories are enabled, such a word can recur soon, because each category has its own word bag;<br>• weak *Dodo* hints. | Low | M | Recommended: content review pass before release (see `CONTENT_GUIDE.md`) |
| G-8 | **Word repetition** is under control: no word repeats within a category until its pool is used up, and the bags carry over across restarts and filter changes (tested statistically). At 150 words per category, a group playing 10 rounds an evening sees no repeat for weeks. | Info | — | No change |
| G-9 | **Hint balance:** every bundled word has exactly 3 hints. The most-shared hints are vague ("Savory" × 30), which suits bluffing. Graded hint difficulty would need tagged hints (content schema v2). | Info | — | Roadmap |
| G-10 | **Setup:** from launch to the first card takes Play, typing the names (Enter after each) and Start round. Options persist, and Play again reuses everything. Custom words: the setter sits out (G01 explains when that leaves too few players), and nothing typed survives leaving the screen. | Info | — | No change |

## 3. Prioritized defects and improvements

**Done in this audit,** each with regression tests and a full-suite run:

1. G-1: bundled hint leaks.
2. T-1: Windows rename retry.
3. U-2: the lobby at the minimum window size.
4. G-2: custom-hint warning W12.
5. U-1: the empty-lobby layout.
6. U-3: the position of the destructive reset.
7. T-2: unique pre-migration copies.
8. T-3: dead code.
9. Packaging and per-OS builds (§5).

**Recommended next,** in order:

| # | Item | Why | Cost |
|---|---|---|---|
| 1 | Manual QA and playtests on Windows and macOS (§16.6) | The only checks automation can't do: real hardware, real players | M |
| 2 | Content review pass (G-7) | Content decides the fun (§19) | M |
| 3 | App icon, plus a Windows version resource | Release builds use the default icon | S + design |
| 4 | T-4: keep user-pack categories selected while their file is broken | Avoids silently losing a selection | M |
| 5 | U-4: one style for top-right navigation | Consistency | S |
| 6 | T-5: guard migrations whose copy failed | Before the first schema v2 | S |

## 4. UI/UX review

Both themes are consistent: the same structure, tokens and contrast. Contrast is covered by tests, and the screens were checked visually.

| ID | Finding | Severity | Status |
|---|---|---|---|
| U-1 | In an empty lobby the summary card stretched to fill the spare height. | Low | **Fixed:** the empty-state hint takes the space |
| U-2 | At 720 × 540 the lobby showed only two player rows. The count line, the summary card and two stacked start buttons took the height. | Medium | **Fixed:** the count sits beside the title, Start round and Custom word share one row, and the summary card is slimmer. Four rows fit |
| U-3 | Settings: the red "Reset everything" sat between neutral buttons, above "Open data folder". | Low | **Fixed:** Open data folder comes first; the destructive reset comes last, set apart |
| U-4 | Top-right navigation varies: "Main menu" and "Cancel" are text buttons, while "Back" in Settings and How to play is outlined. | Low | Recommended |
| U-5 | The focus ring is blue while the accent is purple. | Info | Kept: deliberate, so focus stays visible on accent buttons (contrast tested) |
| U-6 | At the default size the results screen has spare height between the word card and the actions. | Info | Kept; a natural place for round statistics later |
| U-7 | No app or window icon (D-44 deferred the icon set). | Low | Recommended before a public release |

Other points checked:

- The reveal flow: lockout, separate button positions, auto-hide.
- The pause overlay.
- Keyboard-only play (AC-14).
- Error messages, which name the problem and the fix, with a quick fix where one exists.

No other changes are justified. Decorative additions were avoided, as the brief asked.

## 5. Release readiness

**Packaging** (`packaging/imposter.spec`, `.github/workflows/build.yml`):

- **Builds:** one-folder, windowed builds for Windows (x64), macOS (arm64, `.app`) and Linux (x64, built on Ubuntu 22.04).
- **CI checks:** CI builds each one, runs `--self-test` on the built app, records the size against the 150 MB budget, and uploads `ImposterGame-<version>-<os>-<arch>` archives.
- **Sizes:** Windows 95 MB, Linux 143–145 MB, against a 150 MB budget. On Linux, stripping the binaries and leaving out Qt's unused translations brought the build down from 165 MB. More room is available by leaving out the GTK platform theme (about 15 MB of system libraries).
- **Local checks:** a Linux build was unpacked to a new folder and self-tested there. Its GUI was launched with a new data folder, killed, and restarted, which recovered the stale single-instance lock.

**User data across updates.**

- An update replaces the app folder. User data lives in the per-user data folder and is kept.
- The app never writes into `packs/`.
- A file written by a newer version is left read-only.
- A migration first keeps a copy of the old file.
- `tests/scenarios/test_upgrade.py` covers two cases:
  - a new bundle that removes, changes and adds categories keeps players, options, imposter history and packs byte for byte;
  - a bundle whose content fails to load changes nothing on disk.

**Versioning.**

- The app version follows SemVer, from a single source (`imposter/__init__.py`), and appears in the About panel, `--version`, the macOS bundle and the artifact names.
- Data files carry their own schema versions.
- Pushing a `v*` tag builds the release.

| Area | Status |
|---|---|
| Features of the MVP (P0, P1) | Ready |
| Automated tests, CI | Ready |
| Clean install and launch | Linux: verified locally (unpack, self-test, GUI launch). Windows: built and self-tested in CI. macOS: CI build pending at the time of writing. Windows and macOS still need the manual QA pass (below) |
| Dependencies complete | Ready: the built app runs with no Python installed. On Linux, Qt needs the usual X11/xcb libraries (`libxcb-cursor0` on some minimal installs) |
| Bundled and user content | Ready |
| Persistent data across updates | Ready (tested) |
| User documentation | Ready: README (install, first run, update, uninstall, known issues), How to play in the app |
| Manual QA and playtests (§16.6) | **Open** |
| Content review (G-7), trademark review of the Marvel category before *public* distribution (§19) | **Open** |
| App icon | **Open** |
| Code signing and notarization | Not planned for v0.1.0: unsigned builds show SmartScreen and Gatekeeper warnings; the README gives the first-run steps |

**Verdict:** ready for a private or friends-and-family v0.1.0 once the manual QA pass is done. A public release also needs the content review, an icon, an LGPL compliance review (§19) and, ideally, signing.

### Known issues

- Unsigned builds: Windows SmartScreen and macOS Gatekeeper warn on first launch.
- Linux: some minimal installs lack `libxcb-cursor0`, which Qt 6 needs for X11.
- The default app icon is used.
- In-progress rounds are not resumable after a crash (by design, §19).
- T-4: a user-pack category whose file is broken at start-up leaves a saved selection.

## 6. Feature expansion roadmap

Ratings use 1 (low) to 5 (high). For the costs, a high number is bad.

| Feature | Gameplay value | Convenience | Effort | Architectural impact | Maintenance | Defect risk | Verdict |
|---|---|---|---|---|---|---|---|
| Voting and elimination (in-app vote, tally, last-chance word guess) | 5 | 3 | 3 (M) | 3: a `VOTING` phase in the state machine | 3 | 3: secrecy and flows | **v0.2**: completes the game loop, and is the prerequisite for statistics |
| Saved game presets | 2 | 4 | 1 (S) | 1: `GameConfig` is already self-contained | 1 | 1 | **v0.2**: best value for its cost |
| Word-pack import and export, with a validation preview | 3 | 4 | 3 (M) | 1: `packs/` and the validator library exist | 2 | 2 | **v0.3** |
| In-app category editor | 3 | 3 | 5 (L) | 2: the app's first writes into user content | 4: heavy UI | 3 | **v0.4**, after import and export |
| Player statistics | 3 | 2 | 3 (M) | 3: needs an append-only round log, and outcomes from voting | 3 | 2 | **v0.4**, after voting |
| Additional modes and rule variants (imposters know each other, a word per imposter, surprise no-imposter rounds) | 3 | 2 | 2 (S each) | 2: declarative mode options exist | 2 each | 2 | **Later**: pick one or two after playtests show demand. A no-imposter round interacts with selection fairness |
| Configurable round timers | — | — | — | — | — | — | **Exists:** the discussion timer (on/off, duration). A per-turn timer would be S if playtests ask for it |
| Variable hint difficulty | 2 | 1 | 4: schema v2 plus 1,800 hints to grade | 2 | 3 | 2 | **Later**: mostly content work |
| Additional languages | 3 for non-English groups | 3 | 3 (UI) + 5 (content) | 2: `tr()` and the content `language` field exist | 5 | 2 | **On demand** |
| Custom themes | 1 | 1 | 2 (S) | 1: tokens | 3: user palettes need contrast checks | 2 | **Not planned**: novelty; light, dark and system cover the need |
| Mobile | 4: phones suit pass-and-play | 4 | 5 (XL): a new client | 5 | 5 | 4 | **Separate project** (D-04): the pure core, the spec, the JSON content and the golden vectors carry over |

**Proposed sequence.**

1. **v0.1.0:** this audit, manual QA, content review and an icon.
2. **v0.2 "Finish the round":** voting and elimination, and presets.
3. **v0.3 "Your words":** pack import and export.
4. **v0.4:** the editor and statistics.
5. **After that:** variants, hint difficulty and localization, as playtests and players ask.

## 7. Testing and regression results

Every change above was followed by a full run. After the final change:

| Check | Result |
|---|---|
| `ruff check`, `ruff format --check` | Clean (133 files) |
| `mypy` (strict, 71 files) | No issues |
| `imposter-content validate --strict` | 602 words · 0 errors · 0 warnings · 45 info (was 8 warnings) |
| `pytest` (unit, scenario, statistical, GUI) | **788 passed**, 0 failed (was 774); 62 s, or 99 s with coverage |
| Coverage, lines and branches (§16.1 targets) | shared 100 %, content 98 %, core 98 %, persistence 97 %, app 98 %, ui 89 %; 94 % overall |
| `--self-test` from source and from the Linux build | Passed |
| CI on GitHub (`ci.yml`) | Passed on every pushed commit |
| Builds on GitHub (`build.yml`, run 49651220433) | Windows x64: built, self-test passed, 95 MB installed (38 MB zip). Linux x64 (Ubuntu 22.04): built, self-test passed, 143 MB (54 MB archive). macOS arm64: waiting for a GitHub runner when this was written; its result is in the same run |

New tests:

- `test_upgrade.py`: two update scenarios.
- Lobby at the minimum size, and the empty-lobby layout.
- The order of the settings reset buttons.
- W12, in the core matrix and in the GUI.
- The rename retry: works, fails cleanly, and doesn't retry off Windows.
- Unique pre-migration copies.
- H04 kept at zero.
