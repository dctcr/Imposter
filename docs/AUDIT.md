# Post-MVP audit (v0.1.0)

An audit of the implemented MVP as a product: code, gameplay, interface and release
readiness. It records what was checked, what was found, what was fixed, and what is
recommended next. The specification stays authoritative. Decisions taken here are in its
decision log (D-52 to D-54), and its change log (Appendix F, version 1.5) lists what changed.
A later review of the release plan is in §8; it added D-55 to D-63 (version 1.6).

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
| T-4 | When a user pack is temporarily unreadable (e.g. a typo while editing), start-up reconciliation drops its category from a saved selection and prunes its word history (§9.5 step 8). After the file is fixed, the category has to be selected again. | Low | M | **Fixed in the follow-up** (§8, R-7; D-56): the category stays selected and keeps its history while its file is unreadable |
| T-5 | If `backups/` is not writable but the data folder is, a migration goes ahead without the pre-migration copy (the failure is only logged). | Low | S | **Fixed in the follow-up** (§8, R-7; D-59): the migrated file is not saved, and the session uses it read-only (U11) |
| T-6 | Four `assert`s narrow types for invariants. Python's `-O` would remove them. | Info | — | The build keeps `optimize=0` explicitly |
| T-7 | `ContentOverview.files_loaded` is filled from `categories_loaded`. The numbers are equal today (one category per file); only the name is wrong. | Info | S | Left as is |
| T-8 | `ui/window.py` imports `PauseOverlay` inside a method, because the screens import the window module. | Info | — | Acceptable; commented in the code |
| T-9 | Spec §2 draws the style sheet over Fusion, but Fusion was never set. Windows and macOS drew with their native styles, whose sizes and margins no one had reviewed. Found in the follow-up. | Medium | S | **Fixed** |
| T-10 | A lobby row was as wide as its player's name. Long names, or Windows' wider text, pushed the rows past the list, and the horizontal scroll bar that appeared left no row fully visible at 720 × 540. Found in the follow-up, on Windows CI. | Medium | S | **Fixed:** a long name is cut with "…"; the full name is in the tooltip and stays the accessible text |
| T-11 | The GUI tests drew in the test platform's default font, not the bundled Nunito the game uses. On Windows that font made the lobby's summary card 8 px taller and failed the four-row check. Found in the follow-up. | Low | S | **Fixed:** the tests load the bundled font |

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
| 4 | ~~T-4: keep user-pack categories selected while their file is broken~~ Done in the follow-up (§8) | Avoids silently losing a selection | M |
| 5 | U-4: one style for top-right navigation | Consistency | S |
| 6 | ~~T-5: guard migrations whose copy failed~~ Done in the follow-up (§8) | Before the first schema v2 | S |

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

- **Builds:** one-folder, windowed builds for Windows (x64), macOS (Apple silicon and Intel, `.app`) and Linux (x64, built on Ubuntu 22.04).
- **CI checks:** CI builds each one and checks its binaries against the oldest supported system. It archives the build, unpacks the archive into a fresh folder, and runs the self-test and the GUI smoke test there. It records the size against the 150 MB budget (§8).
- **Sizes:** Windows 97 MB, macOS 71–72 MB and Linux 118 MB, against a 150 MB budget. On Linux, stripping the binaries, leaving out Qt's unused translations and (in the follow-up) the GTK platform theme brought the build down from 165 MB.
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
- Pushing a `v*` tag, or running the Build workflow with **Draft release**, builds and tests everything and then creates a draft GitHub Release, which a person publishes (D-58).

| Area | Status |
|---|---|
| Features of the MVP (P0, P1) | Ready |
| Automated tests, CI | Ready |
| Clean install and launch | Every archive is unpacked and started on a real display in CI: Windows, macOS 15 on both architectures, macOS 26, and five Linux distributions (§8). Still manual: the first launch from Finder and Explorer, past Gatekeeper and SmartScreen (§16.6) |
| Dependencies complete | Ready: the built app runs with no Python installed. On Linux it needs the system libraries the README lists for each distribution; four distributions were tested with only those installed |
| Bundled and user content | Ready |
| Persistent data across updates | Ready (tested) |
| User documentation | Ready: README (system requirements, install, checksums, first run, Linux troubleshooting, update, uninstall, known issues), How to play in the app |
| Release process | Ready: CI makes a draft release with the four archives, `SHA256SUMS.txt` and generated notes, after every check passes (D-58) |
| Manual QA and playtests (§16.6) | **Open** |
| Content review (G-7), trademark review of the Marvel category before *public* distribution (§19). A notice that the game is independent of Marvel and Disney is in the README, the About panel and the release notes; it is not a legal review | **Open** |
| App icon | **Open** |
| Code signing and notarization | Not planned for v0.1.0: unsigned builds show SmartScreen and Gatekeeper warnings; the README gives the first-run steps |

**Verdict:** ready for a private or friends-and-family v0.1.0 once the manual QA pass is done. A public release also needs the content review, an icon, an LGPL compliance review (§19) and, ideally, signing.

### Known issues

- Unsigned builds: Windows SmartScreen and macOS Gatekeeper warn on first launch.
- Linux: a minimal or server install may lack the OpenGL, EGL or X11 base libraries; the README lists them for each distribution, with troubleshooting steps.
- macOS 14.4 to 14.x and Windows 10 are not tested in CI: GitHub has no runners for them. They are checked by hand before a release (§16.6).
- The default app icon is used.
- In-progress rounds are not resumable after a crash (by design, §19).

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

Every change above was followed by a full run. After the final change of the audit (the follow-up's results are in §8):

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

## 8. Follow-up: release hardening

On 2026-12-16 the project owner reviewed the release plan and raised ten points, R-1 to R-10. Each was checked against the code and the builds before anything changed. Where a proposal had a better alternative, that was taken, with the reason recorded. The decisions are D-55 to D-63 in the specification (version 1.6).

| ID | Point raised (severity as raised) | Outcome |
|---|---|---|
| R-1 | No Intel macOS build (possibly High) | Separate Apple silicon and Intel builds on `macos-15` and `macos-15-intel`, as proposed, not universal2 (D-55). Intel was left out by the 1.5 scope (arm64 only), not for a technical reason. Both builds pass every check in the evidence table below |
| R-2 | The oldest supported macOS was undocumented (High) | Measured in the built apps (`inspect_bundle.py macos`):<br>• Qt's 23 frameworks and plugins declare macOS 14.4.<br>• Python and its extensions declare 10.15 (Intel) or 11.0 (Apple silicon); PyInstaller's launcher declares 10.13.<br>• Six PySide6 binding files declare 26.0, the default of the SDK they were built with.<br>The six are allowed for three reasons. Their 166 imported system symbols all exist on macOS 14.4: libc++ basics (the newest, `__libcpp_verbose_abort`, is from macOS 13.3), libSystem, libobjc and four long-standing framework classes, with no weak imports. dyld does not enforce the declared version. And they run on macOS 15 in CI.<br>`LSMinimumSystemVersion` is 14.4, and the README and the release notes say so. Any other file that declares a newer system fails the build. Qt was not downgraded |
| R-3 | The macOS self-test ran offscreen only | `--gui-smoke-test` (D-61) opens the real window on the system's display, with a temporary data folder. It visits every screen, plays a scripted round through the event loop, checks that a second copy is refused, and exits. CI runs it on each unpacked archive: Cocoa (both macOS builds, and Apple silicon again on macOS 26), Windows, X11 (Xvfb) and Wayland (Weston). The first launch from Finder, through Gatekeeper, stays a manual check (§16.6) |
| R-4 | Linux compatibility (Medium) | The documented baseline is glibc 2.35, from Ubuntu 22.04, which is also the build machine (D-60). Ubuntu 20.04, Debian 11, musl systems such as Alpine, and ARM64 are listed as unsupported. `inspect_bundle.py linux --max-glibc 2.35` fails a build whose files need more. The floor is 2.35 rather than PySide6's 2.34 because PyInstaller copies some of the build machine's libraries (`libgcc_s`) |
| R-5 | Qt's system libraries and display servers | The README lists the libraries for apt, dnf and pacman, matching what `inspect_bundle.py` reports for each build. Its troubleshooting section has the three commands proposed, plus `ldd`. X11 and Wayland are both smoke-tested, and four distributions run the archive with only the listed packages installed |
| R-6 | Linux ARM64 | Documented as not built yet (D-60) |
| R-7 | Persistence and reliability | • **Encoding errors** (Medium): data that JSON can't encode now fails the save like any other write error, with the usual notice.<br>• **Broken packs** (Medium): an unreadable file keeps its category selected and keeps its history ("unavailable"). Fixing the file brings both back (D-56, was T-4).<br>• **Migration without its copy** (Low): the migrated file is not written. The session uses it read-only (U11), and the next start tries again (D-59, was T-5).<br>• **Empty data path** (Low): the system's usual folder is used instead (D-57).<br>• **Single-instance lock** (Medium, unverified on macOS and Windows): the smoke test starts a second copy on the same data folder, which must refuse to start. It refuses on Cocoa, Windows, X11 and Wayland |
| R-8 | `requires-python >= 3.12` was untested, and the README said 3.13 | 3.12 stays the minimum, and CI runs the full suite on it (D-62). The README says 3.12 or later |
| R-9 | No release workflow (High) | A `release` job (D-58) runs only for a `v*` tag, or for a manual run with **Draft release** checked, and only after every build and verification job has passed. It:<br>• checks that the tag matches the app version, and that an existing tag names the commit that was built;<br>• checks for exactly the four archives, then writes and verifies `SHA256SUMS.txt`;<br>• generates the notes from the README and the changelog;<br>• creates a draft GitHub Release, which a person publishes.<br>Only this job can write to the repository (`contents: write`). Every build goes through Build → Archive → Extract → Compare → Test |
| R-10 | Trademark notice for the Marvel category | In the README, the About panel and the release notes. It is not a legal review, which stays open (§19) |

**Proposals changed or extended:**

- **The macOS minimum (R-2).** GitHub has retired its macOS 14 runners, so CI can't run the oldest supported system. A minimum of 15.0, the oldest macOS CI can run, was rejected: it would turn away Macs on 14.4 to 14.x, which Qt 6.12 supports. 14.4 stays, backed by the import analysis and a manual check before each release, and CI adds the newest macOS (26).
- **Archive checks.** Each unpacked archive is compared with the build: every file, folder and link, with content hashes and, off Windows, file modes. On macOS, `codesign --verify --deep --strict` also checks the ad-hoc signature. A damaged archive fails before release.
- **Python for builds.** Builds use uv's managed Python on every runner, never a system or Homebrew Python, which can need a newer macOS than the app supports.
- **Windows archives** are written with Python's `zipfile`, so entry names use standard `/` separators.
- **Release notes** are generated, not written by hand, and the job fails if an archive in the release is not named in them.
- **Linux size** (not raised). Qt's GTK 3 theme and the embedded-device plugins are left out (D-63). They had brought the build machine's GTK, Pango and Cairo into the archive. The build went from 197 native libraries and 143 MB to 136 and 118 MB.

**Discrepancies found along the way** (fixed unless stated):

- T-9, T-10 and T-11 (§1): Fusion was never set; long names widened the lobby rows; the GUI tests used the platform's default font.
- The macOS build had never completed: §5 and §7 recorded it as waiting for a runner. Both macOS builds now pass every check.
- The specification's NFR-6 and §5.1 still said macOS 13+ on Apple silicon only, with Linux as best effort. They now match E-3.
- The Known-issues entry for T-4 said a broken pack "leaves a saved selection". In fact the selection was removed. The entry is gone now that T-4 is fixed.
- On Linux, PyInstaller copies every library the build machine provides, except the C library family, the graphics libraries (GL, EGL, DRM), `libxcb` and the Wayland client libraries. That set the glibc floor (R-4) and brought in GTK (D-63). `inspect_bundle.py` now reports what the system must provide.
- T-7, a misnamed counter, is still left as is.

**Evidence** (Build run 49884239574 on commit 958e5c4, and CI run 49886485470 on 5fc6e44; the later commits change only tests and documentation):

| Build | Built on | Installed, archive | Binaries | Unpacked and tested |
|---|---|---|---|---|
| Windows x64 | Windows Server 2025 | 97 MB, 36 MB | — | 231 entries identical. Self-test and smoke test (`windows`) passed |
| macOS arm64 | macOS 15.8.3 | 71 MB, 25 MB | 75 Mach-O files: 11.0 × 46, 14.4 × 23, 26.0 × 6 (allowed) | 198 entries identical, signature valid. Self-test and smoke test (`cocoa`) passed, on macOS 15.8.3 and on macOS 26.7.3 |
| macOS x64 | macOS 15.8.3 (Intel) | 72 MB, 27 MB | 75 Mach-O files: 10.13 × 1, 10.15 × 45, 14.4 × 23, 26.0 × 6 (allowed) | 198 entries identical, signature valid. Self-test and smoke test (`cocoa`) passed |
| Linux x64 | Ubuntu 22.04 | 118 MB, 45 MB | 136 ELF files, newest glibc symbol 2.35 | 190 entries identical. Self-test and smoke tests (`xcb`, `wayland`) passed. Also passed (self-test, `xcb` smoke test) on Debian 12 (glibc 2.36), Ubuntu 24.04 (2.39), Fedora 45 and Arch Linux (2.44) |

| Check | Result |
|---|---|
| CI tests | Linux with Python 3.12: the full suite. Windows and macOS with Python 3.13: everything but the slow statistical tests. All passed |
| Local run (Linux, Python 3.13) | `pytest`: **864 passed** (was 788). `ruff check` and `ruff format --check`: clean (145 files). mypy (strict, 74 files): no issues. `imposter-content validate --strict`: 602 words, 0 errors, 0 warnings, 45 info. `--self-test`: passed |

**Still manual before publishing** (§16.6): download each archive from the draft release and check it against `SHA256SUMS.txt`; launch it the way a player would, from Finder on macOS 14 and 15 (Apple silicon and Intel), from Explorer on Windows 10 and 11, and on a Linux desktop with X11 and with Wayland; then the playtests, the content review and the icon, as in §5.
