# Imposter Game — Project Specification

| | |
|---|---|
| **Document** | Authoritative development blueprint |
| **Version** | 1.7 (MVP implemented, packaged, audited and release-hardened; see Appendix F and `docs/AUDIT.md`) |
| **Date** | 2026-12-16 |
| **Scope** | MVP (v0.1.0) plus the architectural groundwork for later versions |
| **Status** | Being implemented. Progress: `docs/ROADMAP.md`. |

## How to use this document

- This document is the single source of truth for implementation. When implementation reveals a flaw, fix this document in the same change and add a line to the change log (Appendix F). Do not let code and spec drift apart.
- Sections 1–20 match the deliverables requested in the planning brief. The appendices hold the decision log, content audit, simulation data, glossary and open decisions.
- Tags show where each statement comes from:

| Tag | Meaning |
|---|---|
| **[REQ]** | Established requirement from the planning brief. |
| **[REC]** | Recommendation made by this spec. Binding unless this document is changed. |
| **[ASM]** | Assumption. Verify it; if it proves wrong, revisit the decisions that cite it. |

- Priorities: **P0** = MVP must-have · **P1** = MVP should-have (cut only under schedule pressure, and record the cut) · **Later** = deferred.
- *Must* / *must not* are binding. *Should* is a strong default that may be overridden with a recorded reason.

## Contents

1. [Executive project overview](#1-executive-project-overview)
2. [Technology stack evaluation and recommendation](#2-technology-stack-evaluation-and-recommendation)
3. [Functional requirements](#3-functional-requirements)
4. [Nonfunctional requirements](#4-nonfunctional-requirements)
5. [MVP scope and explicitly deferred features](#5-mvp-scope-and-explicitly-deferred-features)
6. [Proposed software architecture](#6-proposed-software-architecture)
7. [Module and component responsibilities](#7-module-and-component-responsibilities)
8. [Project directory structure and engineering standards](#8-project-directory-structure-and-engineering-standards)
9. [Application state and round lifecycle](#9-application-state-and-round-lifecycle)
10. [Content and persistence schemas](#10-content-and-persistence-schemas)
11. [Adaptive imposter-selection algorithm](#11-adaptive-imposter-selection-algorithm)
12. [Word selection and repetition prevention](#12-word-selection-and-repetition-prevention)
13. [Game-mode specifications](#13-game-mode-specifications)
14. [UI/UX design direction and screen navigation](#14-uiux-design-direction-and-screen-navigation)
15. [Edge cases, validation rules and failure behavior](#15-edge-cases-validation-rules-and-failure-behavior)
16. [Testing strategy](#16-testing-strategy)
17. [Development milestones](#17-development-milestones)
18. [MVP acceptance criteria and definition of done](#18-mvp-acceptance-criteria-and-definition-of-done)
19. [Architectural risks and trade-offs](#19-architectural-risks-and-trade-offs)
20. [Recommended future enhancements](#20-recommended-future-enhancements)
- Appendices: [A. Decision log](#appendix-a--decision-log) · [B. Content audit](#appendix-b--content-audit-2026-12-15) · [C. Selection simulation](#appendix-c--selection-simulation-methodology-and-results) · [D. Glossary](#appendix-d--glossary) · [E. Open decisions](#appendix-e--open-decisions-with-defaults) · [F. Change log](#appendix-f--document-change-log)

---

## 1. Executive project overview

**Imposter Game** is an offline, single-device, pass-and-play social deduction party game for desktop computers. Each round the app picks a secret word and secretly assigns one or more imposters. Players pass the device around and each privately views their card. The group then discusses to expose the imposter(s) and finally reveals the result. The next round starts with one action, reusing the same players and settings.

### 1.1 Goals

1. A polished party game that feels like a game, not a utility. [REQ]
2. Reliable secrecy: no accidental exposure of words or roles through the UI, logs or files. [REQ]
3. Imposter assignment that feels fair without becoming predictable. [REQ]
4. Data-driven content: adding a category means adding a JSON file, with no code changes. [REQ]
5. A small, testable, maintainable codebase that one developer can extend. [REQ]

### 1.2 Approach in one page

- **Stack:** Python ≥ 3.12, PySide6 (Qt Widgets), JSON, pytest, PyInstaller (one-folder builds). Everything outside the UI layer uses only the Python standard library. (§2)
- **Architecture:** four layers. `content` and `core` hold pure game logic, `persistence` holds the JSON stores, `app` holds headless use cases, and `ui` is the only layer that imports Qt. A test enforces the import rules. (§6)
- **Game modes:** Classic and Hidden Imposter sit behind a small `GameMode` interface. A mode decides word eligibility and card content; the engine owns everything else. (§13)
- **Imposter selection:** an additive, recency-weighted penalty with a floor, scaled by each round's imposter share. New players receive the group's mean weight. The default preset is "Balanced"; "Random" is the alternative. The defaults are backed by simulation. (§11, Appendix C)
- **Word selection:** each category keeps its own list of used words, and an exhausted pool is reset only for the words in that pool. For a fixed pool this behaves exactly like a shuffle bag, and it stays well-defined when filters or content change. (§12)
- **Content:** the existing files are migrated to a versioned v1 envelope. A validator distinguishes integrity errors from quality lint, and runs in strict mode in CI. (§10)
- **Secrecy by construction:** Hidden-mode cards carry no role field, the engine API is guarded by round phase, and nothing about an active round reaches logs or disk. (§9, §15.7)

### 1.3 Repository state at the time of writing

- **Content only:** `categories/animals.json` (152 entries), `food.json` (150), `objects.json` (150), `marvel.json` (150), 602 entries in total. No code yet. Apache-2.0 license and a standard Python `.gitignore`.
- **Current entry format:** each entry has `id`, `word`, `category`, `difficulty`, `hints` (always 3) and `similarWords` (2–3 word IDs). There is no category-level metadata or schema version.
- **Audit findings (Appendix B):**
  - 1 broken reference: `animals_dodo_bird` → `animals_pigeon`, which does not exist.
  - 5 hints that leak part of their own word, for example "Bedroom" for *Bed*.
  - 10 pairs of entries with identical hint sets.
  - The structure is otherwise clean: no duplicate IDs or words, a consistent ID scheme, and every entry is Hidden-mode eligible.

### 1.4 Critical review of the brief: refinements adopted

The brief is sound. These are the points where this spec deliberately departs from it, sharpens it or extends it.

| # | Brief | Problem found | Resolution | § |
|---|---|---|---|---|
| 1 | Additive weight reductions | When imposters are a large share of the group (e.g. 3 of 7), a fixed penalty causes near-alternation: guessing "whoever wasn't imposter last time" is right 1.5× more often than chance. | Scale each historical penalty by that round's non-imposter share. | 11.3 |
| 2 | Base weight for every eligible player | A newcomer has no penalties, so they get the maximum weight: 1.45× uniform odds in a 4-player group. That is a visible tell. | A player with no participation in the history window receives the mean weight of the established players. | 11.3 |
| 3 | Rolling 20-round history | With recency decay, rounds older than ~8 contribute < 1 %. | Keep 20 rounds as the storage bound and as the definition of "new player". Document the effective memory. | 11.6 |
| 4 | When a round enters history (undefined) | Counting at deal time punishes canceled rounds. Counting only at the results screen misses rounds the group ends early. | Commit exactly once, when the round closes, and only if it reached discussion. Idempotent by round ID. | 9.3 |
| 5 | Shuffle bag | A literal pre-shuffled list breaks when categories, filters or content change. | Per-category used-word lists with pool-scoped resets. | 12 |
| 6 | Equal-category vs equal-word | Ambiguous once pools deplete. | Precise definitions: category chosen uniformly vs in proportion to eligible size, then a uniform draw within that category's bag. | 12.3 |
| 7 | Configurable min/max players | A user-facing limit adds nothing, and 2 players is structurally broken. | Code constants: 3–20 active players, roster up to 50. | 15.1 |
| 8 | Max imposters by mode | No rule given. | Imposters must be a strict minority: k ≤ ⌊(N−1)/2⌋. The UI shows a recommendation without enforcing it. | 13.2 |
| 9 | Identical reveal interface (Hidden) | Needs a guarantee, not just care. | Cards carry no role field in Hidden mode, so the UI cannot differ. Covered by tests. | 13.4 |
| 10 | Reveal styling (Classic, unstated) | A distinct imposter screen (e.g. red) is visible across the table. | Neutral fixed-slot card for every role in every mode. | 14.6 |
| 11 | Randomized starting player | "Imposter never starts" variants leak information, because the starter is announced publicly. | Uniform over all participants, independent of roles. No option to change this. | 13.2 |
| 12 | Custom words | The person entering the word knows it, which breaks the round if they are picked as imposter. | The word setter sits out that round. | 13.5 |
| 13 | Content schema | The existing files lack the required category metadata and schema version. | Migrate to v1 with a converter tool. | 10.2 |
| 14 | Logs must not leak secrets | Disk files, exception messages and object reprs can leak too. | One rule: nothing secret leaves memory during an active round. Enforced by tests. | 15.7 |
| 15 | Future mobile support | PySide6 is not a practical mobile path. | Plan for portability through data, spec and RNG-free golden tests, not shared code. | 2.4 |
| 16 | "Multiple hints" | How many are shown is unspecified. | One hint per round, the same for all imposters. | 12.6 |
| 17 | Hints with Hidden mode | Meaningless, since imposters don't know their role. | The hint option is visibly disabled in Hidden mode, never silently ignored. | 13.4 |
| 18 | Difficulty filtering with optional difficulty | Behavior for unrated words is undefined. | Explicit rule: unrated words are included only when every level is selected. | 10.1 |
| 19 | (Not in brief) | Players forget their word mid-discussion. | Guarded "re-check my card" flow (P1). | 9.2 |

---

## 2. Technology stack evaluation and recommendation

### 2.1 Verdict

The preferred stack suits a desktop MVP. It is not a realistic route to mobile; see §2.4. Adopt it with these refinements:

| Concern | Recommendation | Tag |
|---|---|---|
| Language | Python ≥ 3.12. Pin the newest version that both PySide6 and PyInstaller officially support at implementation time, in `.python-version`. | REC, ASM |
| GUI toolkit | PySide6 with the **Qt Widgets** module, Fusion style, and token-driven QSS theming. | REC |
| GUI dependency | Depend on `PySide6-Essentials` only, not the `PySide6` meta-package. The meta-package pulls in the Addons (WebEngine, 3D, Multimedia, …) and greatly enlarges builds. | REC, ASM (verify module split) |
| Data format | JSON via the stdlib `json` module, for content and user data. No database. | REQ |
| Validation | Hand-written validators over frozen dataclasses. No pydantic or jsonschema at runtime. | REC |
| Tests | pytest; pytest-qt for a small set of GUI tests, run offscreen. | REQ, REC |
| Quality tools | ruff (lint and format); mypy (strict outside `ui`). | REC |
| Environment and locking | `pyproject.toml` (PEP 621) with PEP 735 dependency groups, and **uv** for the lockfile and environments. Plain `venv` + `pip` remains workable. | REC |
| Packaging | PyInstaller **one-folder** builds, made on each target OS in CI. Fallback if size or startup become problems: `pyside6-deploy`, which is Nuitka-based. | REC |

### 2.2 GUI framework comparison

| Option | Dev speed | Polish ceiling | Testability | Packaging | Mobile path | Verdict |
|---|---|---|---|---|---|---|
| **PySide6 / Qt Widgets** | High (all Python) | Medium-high (QSS + custom painting) | High (pytest-qt) | Mature | None practical | **Recommended** |
| PySide6 / Qt Quick (QML) | Medium (second language, bridge boilerplate) | High (GPU, declarative motion) | Medium | Mature | Android preview only | Revisit only if fluid animation becomes a top priority |
| Kivy | Medium | Medium (custom, non-native look) | Medium | Moderate | Android/iOS | Only if mobile becomes primary *and* staying in Python is required |
| Flet (Flutter for Python) | Medium-high | High | Low-medium | Needs Flutter toolchain | Yes | Young; heavier stack |
| Tkinter / CustomTkinter | High | Low-medium | Medium | Easy | None | Not enough polish |
| Web UI (Tauri/Electron + TS) | Medium | High | High | Good | PWA / Capacitor | Leaves the Python stack |

**PyQt6 is rejected** because it is GPL or commercial; PySide6 is LGPL.

### 2.3 Widgets rather than QML (D-03)

- Widgets keep everything in Python and are simple to test with pytest-qt. They easily support the big-card, high-contrast look a party game needs. Motion comes from `QPropertyAnimation` and custom-painted widgets.
- QML would give smoother animation, but at the cost of a second language, Python↔QML property bridging and harder tests.
- QML's main strategic advantage is mobile, and PySide6 does not offer a credible mobile route anyway (§2.4). That advantage is moot here.
- Keep screens thin (§6) so a different frontend could replace them later.

### 2.4 Mobile reality check

- As far as this spec's author knows, PySide6 does not support iOS, and its Android deployment is a technical preview. [ASM: re-verify before any mobile decision]
- A realistic mobile version therefore means a new frontend, and probably a port of the small core, in a mobile-capable stack.
- What carries over:
  - the JSON content and its schema;
  - the algorithms specified in §11–§13;
  - RNG-free golden test vectors (§16.2), which let a port be checked against the Python reference.
- **Needed now:** a pure, small, deterministic core with documented algorithms and data formats.
- **Not needed now:** any mobile abstraction layer.

### 2.5 Licensing notes [ASM: not legal advice; review before public distribution]

- Qt and PySide6 are available under LGPLv3. The app's own Apache-2.0 license is compatible with using them as dynamically linked libraries.
- Ship **one-folder** builds, which keep the Qt libraries as separate, replaceable files. Bundle the license texts and show a third-party notice in About.
- Fonts: use SIL Open Font License families and bundle their license.

### 2.6 Deliberately not used

| Not used | Why |
|---|---|
| SQLite or any database | The data is tiny; JSON is readable, diffable and adequate. |
| pydantic, attrs, jsonschema (runtime) | The schemas are small; hand-written validators give better error messages with no dependency. |
| platformdirs | Qt's `QStandardPaths` resolves the data directory in the composition root, which passes a `Path` into the Qt-free layers. |
| DI container, event bus, plugin loader, ORM, async framework | No problem in this app needs them. |
| Any networking code | Offline requirement [REQ]: no telemetry, update checks or accounts. |

---

## 3. Functional requirements

### 3.1 Players and roster

| ID | Requirement | Source | Pri |
|---|---|---|---|
| FR-P1 | Add players with custom names; adding is fast (type a name, press Enter, repeat). | REQ / REC | P0 |
| FR-P2 | Rename a player. Their internal ID never changes. | REQ | P0 |
| FR-P3 | Remove a player, with undo. | REQ / REC | P0 |
| FR-P4 | Reorder players. Roster order is the **seating order**, used for the reveal sequence and the discussion order. | REQ / REC | P0 |
| FR-P5 | Every player has a stable internal ID (UUID4); IDs are never reused. | REQ | P0 |
| FR-P6 | The roster persists between sessions. | REQ | P0 |
| FR-P7 | Mark a player as **sitting out** without deleting them, keeping their ID and history. This is how players leave and return. | REC | P0 |
| FR-P8 | Validate names (§15.1). | REQ | P0 |
| FR-P9 | Enforce limits: 3–20 active players and at most 50 in the roster (code constants). | REQ / REC | P0 |
| FR-P10 | Auto-assign each player an avatar color from the theme palette. | REC | P1 |

### 3.2 Game configuration

| ID | Requirement | Source | Pri |
|---|---|---|---|
| FR-C1 | Choose the mode: Classic or Hidden Imposter. | REQ | P0 |
| FR-C2 | Choose the imposter count, from 1 to the maximum for the mode and player count; show a recommendation. | REQ | P0 |
| FR-C3 | Classic mode: turn imposter hints on or off. | REQ | P0 |
| FR-C4 | Choose the imposter selection strategy: Balanced (adaptive) or Random. | REQ | P0 |
| FR-C5 | Enable one, several or all categories. | REQ | P0 |
| FR-C6 | Choose the category weighting: equal-category or equal-word. | REQ | P0 |
| FR-C7 | Filter by difficulty: any non-empty subset of easy, medium and hard. | REQ | P0 |
| FR-C8 | Show the category on cards: on or off. | REC | P0 |
| FR-C9 | Discussion timer: off, or from 30 s to 15 min in 30 s steps. | REQ (optional) | P1 |
| FR-C10 | The configuration persists, and "Play again" reuses it. | REQ | P0 |
| FR-C11 | Live eligibility feedback: eligible words per category under the current mode and filters; blocking errors vs non-blocking warnings. | REC | P0 |

### 3.3 Rounds

| ID | Requirement | Source | Pri |
|---|---|---|---|
| FR-R1 | Start a round: draw a word (database or custom) and select the imposters per the configuration. | REQ | P0 |
| FR-R2 | Private reveal in seating order: for each player, a handoff screen, then reveal, then conceal. | REQ | P0 |
| FR-R3 | Discussion: show a random starting player (uniform and independent of roles), the turn order and an optional timer. | REQ | P0 |
| FR-R4 | Results: show the imposters, the secret word, the imposter word (Hidden) and the hint (Classic). | REQ | P0 |
| FR-R5 | "Play again" with the same configuration in one action. | REQ | P0 |
| FR-R6 | Cancel a round, with confirmation. Canceled rounds never count toward imposter history. | REQ (defined here) | P0 |
| FR-R7 | Re-check your own card during discussion through the guarded handoff flow. | REC | P1 |

### 3.4 Custom words

| ID | Requirement | Source | Pri |
|---|---|---|---|
| FR-W1 | Enter any custom secret word or phrase instead of drawing one. | REQ | P0 |
| FR-W2 | Classic with hints on: enter a hint, or explicitly choose "no hint". | REQ | P0 |
| FR-W3 | Hidden mode: an alternate word is required. | REQ | P0 |
| FR-W4 | Optional category label for the round (default "Custom"). | REC | P1 |
| FR-W5 | If the word matches a database word or alias, offer to prefill its hint, alternate word and category. | REQ (may) | P1 |
| FR-W6 | The word setter must be designated explicitly and sits out the round. | REC | P0 |
| FR-W7 | Custom words are never written to the content database or persisted at all. | REQ | P0 |

### 3.5 Content

| ID | Requirement | Source | Pri |
|---|---|---|---|
| FR-K1 | Discover and load category files automatically. New categories or words need no code changes. | REQ | P0 |
| FR-K2 | Validate content at load time; skip invalid parts and record them in a report. | REQ | P0 |
| FR-K3 | Validator CLI with a strict mode, used in CI. | REC | P0 |
| FR-K4 | Content report in Settings: categories, counts and issues. | REC | P1 |
| FR-K5 | The loader accepts several content roots (bundled now, user packs later). | REC | P0 (loader only) |

### 3.6 Selection and history

| ID | Requirement | Source | Pri |
|---|---|---|---|
| FR-S1 | Adaptive imposter selection per §11. | REQ | P0 |
| FR-S2 | Uniform random selection strategy. | REQ | P0 |
| FR-S3 | Reset imposter history. | REQ | P0 |
| FR-S4 | Prevent word repetition per §12, and allow resetting word history. | REQ | P0 |

### 3.7 Application shell

| ID | Requirement | Source | Pri |
|---|---|---|---|
| FR-A1 | Screens: main menu, lobby, game configuration, private reveal, discussion, results, settings, how to play. | REQ | P0 |
| FR-A2 | Theme: follow the system, light or dark. | REQ ("where practical") | P0 |
| FR-A3 | Reduced-motion setting. | REC | P1 |
| FR-A4 | Fullscreen toggle (F11). | REC | P1 |
| FR-A5 | Data resets (imposter history, word history, players, everything), each with confirmation. | REC | P0 |
| FR-A6 | Single-instance guard, so two copies cannot write the same files. | REC | P0 |
| FR-A7 | Non-blocking notices for recovered data and content issues. | REC | P0 |

---

## 4. Nonfunctional requirements

| ID | Area | Requirement | Tag |
|---|---|---|---|
| NFR-1 | Offline | No network access in any code path: no accounts, telemetry or update checks. | REQ |
| NFR-2 | Secrecy | No secret of an active round (word, alternate word, hint, roles) appears in logs, on disk, in exception messages or in object reprs. See §15.7. | REQ / REC |
| NFR-3 | Reliability | Saves are atomic; missing or corrupt files are recovered; a crash never corrupts user data. | REC |
| NFR-4 | Performance | On a mid-range 2020+ laptop: cold start ≤ 3 s (one-folder build); screen change ≤ 100 ms (excluding animation); content load (~600 words) ≤ 200 ms; round start ≤ 50 ms. | REC |
| NFR-5 | Determinism | All randomness comes from an injected RNG; a seeded run is fully reproducible. | REQ |
| NFR-6 | Platforms | Windows 10/11 x64; macOS 14.4 or later on Apple silicon and Intel; Linux x64 with glibc 2.35 or later, on X11 or Wayland. Each is built and tested in CI (§8.3, D-55, D-60). | REC (E-3, resolved in 1.6) |
| NFR-7 | Accessibility | WCAG 2.1 AA contrast in both themes; full keyboard operation; primary targets ≥ 48 px high, others ≥ 44 px; never rely on color alone. | REC |
| NFR-8 | Maintainability | Enforced layering; mypy strict outside `ui`; ruff clean; core line coverage ≥ 90 %. | REC |
| NFR-9 | Extensibility | A new category is a new JSON file; a new mode is one module plus a registry entry; every data file has a schema version and migrations. | REQ |
| NFR-10 | Usability | A first game is playable within 2 minutes of first launch without reading help; "Play again" is one action. | REC |
| NFR-11 | Content robustness | Invalid content never crashes the app; game rules never change silently because content is missing. | REQ |
| NFR-12 | Footprint | Installed size ≤ 150 MB; memory ≤ 200 MB. | REC, ASM (depends on Qt) |
| NFR-13 | Safety | Content is data only (never evaluated); content files are size-limited; only files inside the configured content roots are read. | REC |

---

## 5. MVP scope and explicitly deferred features

### 5.1 In the MVP (v0.1.0)

- **Modes:** Classic (with optional hints) and Hidden Imposter.
- **Players:** a persistent roster with add, rename, remove (with undo), reorder and sit-out; validation and limits.
- **Configuration:**
  - mode, imposter count, selection strategy (Balanced or Random);
  - categories, category weighting and difficulty filter;
  - hints, category display and discussion timer;
  - live eligibility feedback.
- **Word selection:** per-category bag with repetition prevention, plus custom words (setter sits out; optional database match and prefill).
- **Round flow:**
  - private reveal with exposure protections;
  - discussion with a random starter, turn order, optional timer and card re-check (P1);
  - results, then "Play again".
- **Content:** a schema v1 loader and validator, a CLI with strict mode, migrated bundled content, and a content report (P1).
- **Persistence:** settings, roster and history in versioned JSON with atomic writes and recovery.
- **App shell:** main menu, settings (theme, reduced motion, data resets, about), how to play, and system/light/dark themes.
- **Delivery:** PyInstaller builds for Windows (x64), macOS (Apple silicon and Intel) and Linux (x64), released as a draft GitHub Release with checksums (§8.3).

### 5.2 Deferred, with the groundwork done now

| Feature | Why deferred | Groundwork in the MVP |
|---|---|---|
| Voting and elimination | Not part of the core loop | All round phases live in one state machine, so adding a `VOTING` phase between discussion and results is a local change. |
| Player statistics | Needs outcome data (voting) | Stable player IDs; committed round records hold participants and imposters; the history file is versioned. |
| Saved configuration presets | Convenience | `GameConfig` is self-contained and serializable; a preset is a named `GameConfig`. |
| User word packs, import and export | UI surface and support cost | The loader takes several content roots and tags each category's source; the validator is usable as both library and CLI; bundled and user data are already separated (§10.4). |
| In-app category and word editors | Large UI | Same as above, plus a clean parse/validate API that an editor can call on every keystroke. |
| Configurable hint difficulty | Content work | Schema versioning and migrations exist; hints can become objects in schema v2. |
| Custom visual themes | Polish | All styling comes from design tokens; QSS is generated from them. |
| More timers (per turn, reveal) | Scope | The timer is a small clock-injected class. |
| Additional languages | Scope | UI strings go through Qt `tr()`; the core returns issue codes, not sentences; content declares `language`. |
| Sound effects | Need QtMultimedia, which is in Addons and enlarges builds | Visual alerts only. |
| Mobile | Different stack (§2.4) | Pure core, documented algorithms, RNG-free golden tests. |
| Small rule variants | Scope | Mode options are declarative (§13.1). Candidates: press-and-hold reveal; imposters know each other; a different alternate word per imposter; surprise rounds with no imposter; tag filters; TV/presenter mode. |

### 5.3 Out of scope (not planned)

Online multiplayer, accounts, cloud sync, telemetry, advertising or monetization, and auto-update.

---

## 6. Proposed software architecture

### 6.1 Layers and dependency rules

```
┌──────────────────────────────────────────────────────────────┐
│ ui        PySide6 screens · widgets · theme · navigator       │  ← the only layer that imports Qt
└───────────────▲──────────────────────────────────────────────┘
                │ calls use cases, renders view models
┌───────────────┴──────────────────────────────────────────────┐
│ app       AppServices (use cases) · views · DiscussionTimer   │  ← headless, fully testable
└──────▲─────────────────────▲─────────────────────▲───────────┘
       │                     │                     │
┌──────┴───────────┐  ┌──────┴─────────────┐  ┌────┴────────────────┐
│ core             │  │ content            │  │ persistence          │
│ rules · players  │─▶│ model · parse      │  │ jsonstore · codecs   │
│ config · modes   │  │ validate · catalog │  │ migrations · repos   │
│ selection · bag  │  │ load               │  │                      │
│ round · session  │  └─────────┬──────────┘  └──────────┬───────────┘
└────────┬─────────┘            │                        │
         └──────────────────────┴──────────┬─────────────┘
                                ┌──────────▼───────────┐
                                │ shared               │
                                │ text · issues        │
                                │ errors · ids         │
                                └──────────────────────┘
```

Rules, enforced by `tests/test_architecture.py` through an AST import scan:

1. Only `imposter.ui` may import `PySide6`.
2. `shared` imports only the standard library.
3. `content` imports only the standard library and `shared`.
4. `core` imports the standard library, `shared` and `content` (models and catalog only, never `content.load`).
5. `persistence` imports the standard library, `shared`, and model types from `core` and `content`.
6. `app` may import everything except `ui`. Only `ui` and the entry point import `app`.
7. No module outside `ui` calls the module-level functions of `random` (such as `random.choice`). Randomness always comes from an injected `random.Random` instance.

### 6.2 Design principles

- **Functional core, imperative shell.** Weights, sampling, word draws and dealing are pure functions over immutable inputs plus an RNG. State changes happen in a few explicit places: `Round`, `GameSession` and `AppServices`.
- **Immutable values, contained mutation.** Content, configuration, cards and results are frozen dataclasses. Mutable state is confined to the roster, the round state machine and the histories.
- **Explicit dependencies.** The RNG, clock, ID factory and data directory are passed in. There are no globals or singletons, and no hidden I/O in the core.
- **Errors as data at the boundaries.** User-input validation returns `Issue` lists carrying codes. Exceptions are reserved for programming errors and I/O failures.
- **Secrecy by construction.** Cards carry no role field (Hidden mode), the API is phase-guarded, secret fields are excluded from reprs, and nothing is written during a round (§15.7).
- **Thin UI.** Screens render view models from `AppServices` and forward user intents; game rules never live in the UI. This is "MVP-lite" without a framework.
- **Single composition root.** `ui/main.py` builds the RNG, paths, stores, services and window. Nothing else constructs infrastructure.

### 6.3 Example flow: starting a round

1. The lobby calls `services.start_round(custom=None)`.
2. `AppServices` validates the configuration against the roster, the catalog and the mode, and returns blocking issues if there are any.
3. `GameSession` performs these steps:
   1. Close any round still open, committing it if it reached discussion.
   2. Choose a category and draw a word (§12).
   3. Select the imposters (§11).
   4. Draw the starting player.
   5. Let the mode deal the cards (§13).
   6. Create `Round(phase=HANDOFF, index=0)`.
4. `AppServices` returns a `HandoffView` (first player's name, position *1 of N*). It contains no secrets.
5. The navigator shows the reveal screen. Each reveal calls `services.reveal_current()`, which returns a `PlayerCard` only in a valid phase. Each conceal calls `services.conceal_current()`.
6. When the last player conceals, the round moves to `DISCUSSION` and the UI shows `services.discussion_view()`.
7. `services.show_results()` commits the round, persists history and returns a `ResultView`.

### 6.4 State ownership

| State | Owner | Lifetime | Persisted |
|---|---|---|---|
| Content catalog | `AppServices` (immutable) | Application run | No (rebuilt from files at startup) |
| App preferences and game configuration | `AppServices` | Application run | `settings.json`, saved on change |
| Roster | `AppServices` | Application run | `roster.json`, saved on change |
| Imposter-selection history | `GameSession` | Application run | `history.json`, at round boundaries |
| Word history (bags) | `GameSession` | Application run | `history.json`, at round boundaries |
| Current round | `GameSession` | One round | **Never** |
| Navigation and widget state | `ui` | Application run | Window geometry only |

---

## 7. Module and component responsibilities

| Module | Responsibility | Must not |
|---|---|---|
| `shared/text.py` | Text normalization: `clean_display`, `match_key`, `name_key`, `tokens` (§10.1). | Depend on anything outside the standard library. |
| `shared/issues.py` | `Severity` (ERROR/WARNING/INFO), `Issue(code, severity, params, location)`. | Contain user-facing English sentences (the UI maps codes to text). |
| `shared/errors.py` | Exception hierarchy: `ImposterError` → `PhaseError`, `ContentError`, `PersistenceError`, `ValidationError(issues)`. | Interpolate secret values into messages. |
| `shared/ids.py` | `IdFactory` type and the default UUID4 hex factory. | — |
| `content/model.py` | Frozen `Category`, `WordEntry` and the `Difficulty` enum. | Perform I/O. |
| `content/parse.py` | Turn a dict into model objects plus issues, per file and per entry (§10.3). | Read files. |
| `content/validate.py` | Cross-entry and cross-file checks: duplicates, references, lint. | Mutate its inputs. |
| `content/catalog.py` | `ContentCatalog`: categories and words by ID; normalized lookup over words and aliases; resolution of related words; eligibility queries and counts per configuration. | Know about rounds or history. |
| `content/load.py` | Discover `*.json` files in content roots (bundled first, then user), enforce size limits, parse and validate, build the catalog and a `ContentReport`. | Silently swallow issues. |
| `content/__main__.py` | CLI: `validate [--strict] [paths…]` and `stats`. | — |
| `core/rules.py` | Limits and constants; `max_imposters(N)`; `recommended_imposters(N)`. | — |
| `core/players.py` | `Player`, `Roster` operations (add, rename, remove, move, set active), name validation. | Know about the UI or files. |
| `core/config.py` | Immutable `GameConfig`, `SelectionConfig`, `CategorySelection`, `TimerConfig`. | — |
| `core/validation.py` | Configuration validation against players, catalog and mode (§15.2): participants, eligible pools, imposter limits (D-33). | Mutate the configuration. |
| `core/custom.py` | `CustomWordSpec`, custom-word validation (§13.5), acceptance of a database match (D-33). | Persist custom words. |
| `core/codes.py` | Core issue codes (§15.9). | Contain user-facing sentences. |
| `core/selection.py` | `SelectionHistory` (bounded), weight computation, weighted sampling without replacement. | Use global randomness. |
| `core/wordbag.py` | `WordHistory` (per-category used lists), category choice policies, draws, exposure marking, pool-scoped reset. | Iterate sets while consuming randomness (always sort first). |
| `core/modes/` | `GameMode` protocol, `PlayerCard`, `Deal`, option descriptors; `classic.py`; `hidden.py`; an explicit registry in `__init__.py`. | Perform selection or history updates. |
| `core/round.py` | `Round` state machine with guarded transitions; `RoundResult`. | Persist anything. |
| `core/session.py` | `GameSession`: start, close and cancel rounds; owns the in-memory histories; produces commit records. | Do I/O. |
| `persistence/jsonstore.py` | Atomic write, backup, quarantine of corrupt files, tolerant read. | Know about domain types. |
| `persistence/migrations.py` | Per-file migration chains (vN → vN+1). | — |
| `persistence/codecs.py` | Convert domain objects to and from JSON-ready dicts; supply defaults and issues for bad fields. | — |
| `persistence/repositories.py` | Settings, roster and history repositories: load with recovery, save, read-only mode for files from newer versions. | — |
| `persistence/model.py` | `Settings`, `AppPreferences` (theme, reduced motion, window), `HistoryState`. | Contain game rules. |
| `persistence/codes.py` | User-data notice codes (U01–U11, §15.9). | Carry player names or words in parameters. |
| `app/services.py` | `AppServices`: every use case the UI needs (§9.6), persistence timing, notices. | Import Qt. |
| `app/views.py` | Read models for the UI (`LobbyView`, `ConfigView`, `HandoffView`, `DiscussionView`, `ResultView`, …). | Carry secrets beyond their purpose. |
| `app/timer.py` | `DiscussionTimer`: start, pause, resume, reset, remaining time (injected monotonic clock). | Import Qt. |
| `app/notices.py` | Content notice codes (K01–K04) and startup reconciliation (§9.5 step 8). | Change stored data when no content loaded (D-39). |
| `app/logging_setup.py` | Logging configuration (§15.8). | Log secrets. |
| `ui/main.py` | Composition root: QApplication, app name, single-instance lock, data directory, logging, content load, services, theme, fonts, exception hooks, main window. | Contain game rules. |
| `ui/navigator.py` | `QStackedWidget` navigation, guards that ask `AppServices` whether a destination is allowed, transitions, `on_enter`/`on_leave` screen hooks. | — |
| `ui/theme/` | Tokens (palettes, spacing, type scale), QSS generation, font loading, system color-scheme tracking. | Hard-code colors in screens. |
| `ui/widgets/` | Reusable components: buttons, card, reveal card, player list (drag to reorder), stepper, chip group, toggle, toast, confirm dialog, timer ring, avatar. | Call game logic directly. |
| `ui/screens/` | One module per screen; render views and forward intents. | Hold secret data after `on_leave` or after conceal. |

---

## 8. Project directory structure and engineering standards

### 8.1 Directory layout

```
Imposter/
├── pyproject.toml                # metadata, deps (PEP 621), dependency groups (PEP 735), tool config
├── uv.lock                       # locked versions (committed)
├── .python-version
├── README.md                     # quick start: setup, run, test, build
├── CHANGELOG.md                  # Keep a Changelog format
├── LICENSE                       # Apache-2.0
├── .gitignore                    # add "!packaging/imposter.spec" (template ignores *.spec)
├── .github/workflows/
│   ├── ci.yml                    # ruff, mypy, pytest (offscreen), strict content validation
│   └── build.yml                 # PyInstaller builds per OS on tags / manual dispatch
├── docs/
│   ├── SPECIFICATION.md          # this document
│   ├── CONTENT_GUIDE.md          # authoring and quality rules for categories (M1)
│   └── decisions/                # optional lightweight ADRs for changes to this spec
├── packaging/
│   ├── imposter.spec             # PyInstaller spec (one-folder, windowed)
│   ├── icons/                    # app.ico, app.icns, app.png
│   └── licenses/                 # third-party license texts shipped with builds
├── tools/
│   ├── convert_legacy_content.py # v0 bare array → v1 envelope (M1)
│   └── simulate_selection.py     # reproduces Appendix C (M3)
├── src/imposter/
│   ├── __init__.py               # __version__ (single source of truth)
│   ├── __main__.py               # `python -m imposter` → ui.main.run()
│   ├── shared/                   # text.py, issues.py, errors.py, ids.py
│   ├── content/                  # model.py, parse.py, validate.py, catalog.py, load.py, __main__.py
│   ├── core/
│   │   ├── rules.py  codes.py  players.py  config.py  validation.py  custom.py
│   │   ├── selection.py  wordbag.py  round.py  session.py
│   │   └── modes/                # __init__.py (registry), base.py, classic.py, hidden.py
│   ├── persistence/              # jsonstore.py, migrations.py, codecs.py, repositories.py, model.py, codes.py
│   ├── app/                      # services.py, views.py, timer.py, logging_setup.py, notices.py
│   ├── data/
│   │   └── categories/           # bundled content, schema v1 (moved from /categories)
│   └── ui/
│       ├── main.py               # composition root, CLI flags, --self-test, single-instance lock
│       ├── window.py  navigator.py  messages.py   # main window; phase-guarded navigation; tr() texts
│       ├── theme/                # tokens.py, stylesheet.py, fonts.py, manager.py
│       ├── widgets/              # common.py: buttons, cards, avatars, stepper, banners, toasts, ring
│       ├── screens/              # main_menu, lobby, game_options, custom_word, reveal,
│       │                         # discussion, results, settings, how_to_play,
│       │                         # pause (overlay), fixes (one-click fixes for G03/G04/G08)
│       └── assets/               # fonts/ (+ OFL license), help/how_to_play.md (icons: D-44)
└── tests/
    ├── conftest.py               # rng(seed), fake clock, sequential IDs, tmp data dir
    ├── fixtures/content/         # one minimal file per validation rule + a valid set
    ├── shared/  content/  core/  persistence/  app/  ui/
    ├── stats/                    # @pytest.mark.slow statistical suites
    └── test_architecture.py      # import rules and randomness usage
```

Notes:

- **Bundled content moves to `src/imposter/data/categories/` (D-08)** through `git mv` during M1, in the same change that converts the files to v1. This lets `importlib.resources` find the content in development, in tests and in frozen builds alike, with no path special-casing. Alternative: if an external content pipeline depends on `/categories`, keep the files there and point both the loader and PyInstaller's `datas` at it. That costs one path special case.
- **`.gitignore`:** the current template ignores `*.spec`, so the PyInstaller spec needs an explicit exception. It also ignores `lib/`, so no source directory should use that name.

### 8.2 Engineering standards

| Area | Standard |
|---|---|
| Style | PEP 8 via `ruff format` (line length 100). Ruff rule sets: E, F, W, I, B, UP, SIM, RUF, N, plus D (Google convention) for public APIs outside tests. |
| Naming | snake_case for modules, functions and variables; PascalCase for classes; UPPER_SNAKE for constants. Qt slots are named `_on_<source>_<signal>`, screens `<Name>Screen`, tests `test_<unit>_<behavior>`. JSON keys are snake_case. Player IDs are UUID4 hex; word IDs are `<category>_<snake_word>`; issue codes follow §10.3. No abbreviations beyond the common ones (id, rng, ui). |
| Type annotations | Every signature is annotated, using modern syntax (PEP 604 unions, built-in generics). Values are frozen, slotted dataclasses; closed sets are `Enum`/`StrEnum`; interfaces are `Protocol`s (`GameMode`, `Clock`). mypy runs in `--strict` mode on `shared`, `content`, `core`, `persistence` and `app`; `ui` is checked non-strictly. `Any` is allowed only at the JSON boundaries (parsing and codecs), where it is validated immediately. |
| Documentation | Every module has a docstring stating its responsibility. Public classes and functions have docstrings (Google style; Args/Returns/Raises only when not obvious). Comments explain *why*, not *what*. Documents: README (quick start), this spec, `CONTENT_GUIDE.md` and `CHANGELOG.md`. Add an ADR in `docs/decisions/` whenever a decision in this spec changes. |
| Error handling | Exceptions are for bugs and I/O failures; user-input validation returns `Issue` lists. The hierarchy lives in `shared/errors.py`. No bare `except:`. Catch narrowly at the boundaries (repositories, `AppServices`, the UI's global hook). Never swallow an exception without logging it. Exception messages never contain secret values (S4). |
| Dependencies | Runtime: `PySide6-Essentials` only, pinned to an exact version. Dev group: pytest, pytest-qt, ruff, mypy. Build group: pyinstaller. `uv.lock` is committed. Upgrades are deliberate: a dedicated commit, the full test suite, and a manual smoke test on Windows and macOS. Any new dependency needs a written justification in its PR, and a spec update if it affects the architecture. |
| Data validation | Validate only at the boundaries: content files (§10.3), persisted files (§10.8) and user input (§15). Internal code trusts typed, validated objects and does not re-validate defensively. |
| Randomness and time | Inject `random.Random` and a monotonic clock. Never call the module-level `random` functions. Never consume randomness while iterating a set; sort first. |
| State | No global mutable state and no singletons; only module-level constants. |
| Persistence | Only through the repositories and `jsonstore` (§10.8): atomic writes, versioned files, and writes only at the defined moments (§6.4, §9.3). |
| Logging | Standard `logging` with per-module loggers (`logging.getLogger(__name__)`); policy in §15.8. |
| Testing | §16. Every bug fix comes with a regression test. |
| Version control | `main` is always releasable (CI green). Branches are short-lived (`feature/…`, `fix/…`, `content/…`, `docs/…`). Commits follow Conventional Commits (`feat:`, `fix:`, `content:`, `docs:`, `test:`, `refactor:`, `build:`, `chore:`), and pull requests are squash-merged. Content changes go in their own commits and must pass strict validation. Releases are tagged with SemVer (`vX.Y.Z`), and CHANGELOG is updated for user-visible changes. Never commit user data, builds or secrets. |
| Versioning | The app version follows SemVer and lives in `imposter/__init__.py` as the single source. Each data file carries its own integer `schema_version`, independent of the app version. |

### 8.3 Packaging and distribution

- **Tool:** PyInstaller in one-folder, windowed mode, with the spec file at `packaging/imposter.spec`.
- **Bundle contents:**
  - the application code;
  - `imposter/data/categories/*.json`;
  - `ui/assets` (fonts, icons, help);
  - license texts: the app's Apache-2.0, LGPL for Qt and PySide6, OFL for the fonts.
- **Excluded:** unused Qt modules (WebEngine, 3D, Multimedia, Quick/QML unless adopted), tests and tools. Qt's own translations are left out too, because the app installs no translator. Linux binaries are stripped of debug symbols (D-54). On Linux, the GTK 3 platform theme and the embedded-device platform plugins (EGLFS, LinuxFB, VNC and others, with their input plugins) are left out, and so are the libraries only they need (D-63).
- **License texts:** in a `licenses/` folder (next to the executable on Windows and Linux, inside the bundle on macOS). The LGPL-3.0 text includes the GPL-3.0 text it supplements.
- **Builds:** GitHub Actions (`build.yml`) builds each platform on its own runner, for that runner's processor architecture. PyInstaller builds for the Python that runs it, and uv installs a python-build-standalone interpreter on every runner (never a system or Homebrew Python, whose libraries can need a newer system). Each archive is named `ImposterGame-<version>-<os>-<arch>`.

| Platform | Runner | Archive | Oldest system | Later |
|---|---|---|---|---|
| Windows x64 | `windows-latest` | Zip of the app folder | Windows 10 or 11 (Qt's support) | Optional installer, e.g. Inno Setup; a Windows on Arm build |
| macOS arm64 | `macos-15` | Zipped `.app` | macOS 14.4 (D-55) | Signing and notarization (needs an Apple Developer account) |
| macOS x86-64 | `macos-15-intel` | Zipped `.app` | macOS 14.4 (D-55) | As for arm64 |
| Linux x64 | `ubuntu-22.04` | `tar.gz` of the app folder | glibc 2.35, Ubuntu 22.04 (D-60) | AppImage; an ARM64 build |

- **Separate macOS builds, not universal2 (D-55):** a universal2 app needs every binary in both architectures, including the Python interpreter, Qt and PySide6, and is about twice the download. With separate builds, each is tested on its own hardware, and a problem in one architecture doesn't block the other.
- **Oldest system, checked (`tools/inspect_bundle.py`):**
  - **macOS:** the bundle declares `LSMinimumSystemVersion` 14.4, so an older macOS refuses to open it with a clear message. The tool reads each Mach-O file's deployment target and fails the build if a file needs a newer macOS than the bundle declares, or lacks the build's architecture. The PySide6 binding modules are the exception (D-55).
  - **Linux:** the tool reads every ELF file's glibc symbol versions and fails the build if any needs a newer glibc than 2.35. It also lists the libraries the system must provide.
- **Verification (build, archive, extract, test):** each archive is unpacked into a fresh folder and compared with the build file by file (contents, symlinks, executable bits). The unpacked copy is then tested:
  - `--self-test`, offscreen;
  - `--gui-smoke-test` on the platform's own display (§9.5, D-61): Cocoa, Windows, X11 under Xvfb, and Wayland under a headless Weston;
  - on macOS, `codesign --verify --deep --strict`: PyInstaller signs the bundle ad hoc, so this checks that the archive kept the bundle intact.

  The arm64 build is also run on the newest macOS (26), and the Linux build on Debian 12, Ubuntu 24.04, Fedora and Arch Linux, with only the packages the README lists. GitHub no longer offers macOS 14 runners, so the oldest macOS tested in CI is 15. macOS 14.4 to 14.x is covered by the binary checks and by the manual first launch (§16.6). The bundle size is recorded against the 150 MB budget.
- **Release (D-58):** for a `v*` tag, or a manual run with "Draft release", the `release` job waits for every build and verification job. It checks that the tag matches `__version__`, and that an existing tag names the built commit. It then writes `SHA256SUMS.txt` and creates, or replaces, a **draft** GitHub Release. The draft holds the four archives, the checksums, and notes generated from the README and the changelog (`tools/release_notes.py`). Only this job may write to the repository. Publishing is a manual step.
- **Unsigned MVP builds:** expect Windows SmartScreen and macOS Gatekeeper warnings. Document the first-run steps; code signing comes later (§19).
- **Updating:** users replace the app folder; their data persists (§10.9).

---

## 9. Application state and round lifecycle

### 9.1 Navigation

```mermaid
flowchart LR
    Menu[Main menu] -->|Play| Lobby
    Menu -->|How to play| Help[How to play]
    Menu -->|Settings| Settings
    Lobby -->|Game options| Options[Game configuration]
    Options -->|Done| Lobby
    Lobby -->|Start round| Reveal[Private reveal]
    Lobby -->|Custom word| Custom[Custom word setup]
    Custom -->|Start| Reveal
    Reveal -->|last player concealed| Discussion
    Discussion -->|Reveal results| Results
    Results -->|Play again| Reveal
    Results -->|Custom word| Custom
    Results -->|Back to lobby| Lobby
    Reveal -.->|Pause, cancel round| Lobby
    Discussion -.->|Pause, end round| Lobby
```

How to play and Settings return to the screen that opened them. Settings cannot be opened during an active round. How to play can be opened from the discussion pause menu but not during the reveal sequence.

### 9.2 Round state machine

```mermaid
stateDiagram-v2
    [*] --> Handoff: start_round
    Handoff --> Revealed: reveal
    Revealed --> Handoff: conceal, more players remain
    Revealed --> Handoff: focus lost, same player
    Revealed --> Discussion: conceal, last player
    Handoff --> Canceled: cancel
    Revealed --> Canceled: cancel
    Discussion --> PeekHandoff: re-check a card
    PeekHandoff --> PeekRevealed: reveal
    PeekHandoff --> Discussion: back
    PeekRevealed --> Discussion: conceal or focus lost
    Discussion --> Results: show_results, commits
    Discussion --> Closed: end_round or app exit, commits
    Results --> Closed: play again, lobby, menu or exit
    Canceled --> [*]
    Closed --> [*]
```

Authoritative transition table (any other phase–event pair raises `PhaseError` and changes nothing):

| # | From | Event | Guard | To | Effects |
|---|---|---|---|---|---|
| T1 | (none) | `start_round` | Configuration valid; any previous round closed | `HANDOFF(0)` | Fixes in memory: word, alternate or hint, imposters, starting player, cards |
| T2 | `HANDOFF(i)` | `reveal` | — | `REVEALED(i)` | Returns `card(i)` |
| T3 | `REVEALED(i)` | `conceal` | i < n−1 | `HANDOFF(i+1)` | UI clears the card first |
| T4 | `REVEALED(i)` | `conceal` | i = n−1 | `DISCUSSION` | Sets `reached_discussion` |
| T5 | `REVEALED(i)` | `focus_lost` | — | `HANDOFF(i)` | UI clears the card; same player |
| T6 | `HANDOFF(i)` or `REVEALED(i)` | `cancel` | Confirmed | `CANCELED` | Commits word exposure only |
| T7 | `DISCUSSION` | `peek(p)` | p is a participant | `PEEK_HANDOFF(p)` | — |
| T8 | `PEEK_HANDOFF(p)` | `reveal` | — | `PEEK_REVEALED(p)` | Returns `card(p)` |
| T9 | `PEEK_HANDOFF(p)` | `back` | — | `DISCUSSION` | — |
| T10 | `PEEK_REVEALED(p)` | `conceal` or `focus_lost` | — | `DISCUSSION` | UI clears the card |
| T11 | `DISCUSSION` | `show_results` | Confirmed | `RESULTS` | Full commit; returns the result |
| T12 | `DISCUSSION` | `end_round` | Confirmed | `CLOSED` | Full commit |
| T13 | `RESULTS` | Leave (play again, lobby, menu, exit) | — | `CLOSED` | None (already committed) |
| T14 | Any open phase | `app_exit` | Confirmed | `CANCELED` before discussion, otherwise `CLOSED` | Commits per §9.3 |

The 600 ms input lockout on handoff screens (§14.6) is enforced by the UI, not the engine.

### 9.3 History commit rules (authoritative)

1. **Imposter history:** a round is appended *if and only if* it reached `DISCUSSION`. The append happens when the round closes (T11, T12, T14) and is keyed by `round_id`, so committing twice is a no-op.
2. **Word exposure:** when a round closes or is canceled, after dealing and at any phase, the words some players may have seen are marked used in their category's bag:
   - the secret word;
   - the Hidden-mode alternate word;
   - a database entry matched by a custom word.

   A round canceled before anyone revealed still marks its word. This keeps the rule simple, and the cost is negligible.
3. **Persistence timing:** `history.json` is written immediately after a commit and at no other time during play. **Nothing about an active round is ever on disk.**
4. **Crash or forced kill mid-round:** nothing is committed and the round is lost. This is accepted and documented.
5. **Rounds are strictly sequential:** `start_round` first closes any open round according to the rules above.

### 9.4 Round contents (fixed at deal time)

| Field | Notes | Secret |
|---|---|---|
| `round_id` | UUID4 hex | No |
| `mode_id`, configuration snapshot | Frozen copy; editing settings mid-round cannot affect the round | No |
| `participants` | Seating order; excludes players sitting out and the custom-word setter | No |
| `imposters` | Player IDs | **Yes** |
| `secret` | Text, entry ID (database words only), category ID, category label | **Yes** |
| `alternate` | Hidden mode only | **Yes** |
| `hint` | Classic mode with hints only; may be an explicit "no hint" | **Yes** |
| `cards` | One `PlayerCard` per participant | **Yes** |
| `starting_player` | Drawn at deal time; exposed only from `DISCUSSION` on | Withheld until discussion |
| `setter` | Custom-word rounds only | No |
| `phase`, `reveal_index`, `reached_discussion` | State machine | No |

### 9.5 Startup and shutdown

**Startup**

1. Parse the CLI flags:
   - `--data-dir PATH`
   - `--debug`
   - `--seed N` (development only)
   - `--self-test`
   - `--gui-smoke-test[=PLATFORM]`
2. Create the `QApplication` and set the display name and the constant internal app ID used for paths (D-32).
3. Resolve the data directory (`QStandardPaths.AppDataLocation`, or `--data-dir`) and create it if missing. If Qt reports no location or a relative one, use the system's usual folder instead (§10.4, D-57).
4. Acquire the single-instance lock (`QLockFile` at `<data>/instance.lock`). If another instance holds it, say so and exit.
5. Configure logging (§15.8).
6. Load content from the content roots, producing the catalog and a content report.
7. Load settings, roster and history through the repositories, which migrate, recover or open read-only as needed. Collect the resulting notices.
8. Reconcile stored data with the loaded content:
   - drop unknown category IDs from the configuration;
   - prune unknown word IDs and empty bags;
   - keep the selection and word history of a category whose file failed to load: it is unavailable, not removed (D-56);
   - keep history entries for players no longer in the roster, since they age out on their own.
9. Create the RNG (`random.Random()` seeded from OS entropy, or from `--seed`), then `GameSession` and `AppServices`.
10. Apply the theme and fonts, build the main window, and show the main menu with any notices.

**Shutdown:** closing the app during an active round asks for confirmation. If the user confirms, the round is committed or canceled per §9.3. Then pending saves are flushed and the lock is released.

**`--self-test`** (used on frozen builds in CI): runs startup steps 1–9 headless against a temporary data directory, plays one seeded round through `AppServices`, and exits with code 0 on success, 1 on failure.

**`--gui-smoke-test[=PLATFORM]`** (D-61): runs the real startup, steps 1–10, against a temporary data directory unless `--data-dir` is given. In the Qt event loop it then visits every screen and checks that each is drawn. It switches the theme, adds four players and plays one round through the reveal, discussion and results screens by clicking the real widgets. It starts a second instance, which must be refused (exit code 2), then closes the window and checks what was saved. It exits with code 0 on success, 1 on failure and 2 if another instance holds the data directory, and fails after 120 s. With `PLATFORM` (`cocoa`, `windows`, `xcb`, `wayland`, …) it also fails if Qt chose another display platform. Confirmation dialogs are answered automatically, and an error dialog fails the test.

### 9.6 `AppServices`: the UI-facing use cases

| Group | Operation | Returns | Allowed when |
|---|---|---|---|
| Lobby | `lobby_view()` | Players, counts, configuration summary, start readiness and issues | Always |
| | `add_player(name)`, `rename_player(id, name)` | Issues or the updated view | No active round |
| | `remove_player(id)` and `undo_remove(token)` | An undo token, then the view | No active round |
| | `move_player(id, index)`, `set_active(id, active)` | Updated view | No active round |
| Configuration | `config_view()` | Configuration, limits, recommendation, eligibility counts, issues | Always |
| | `update_config(change)` | Issues | No active round |
| Custom word | `match_custom_word(text)` | Matching database entries (category, word, whether it has hints and related words) | No active round |
| Round | `start_round(custom)` (`custom` may be absent) | Issues, or a `HandoffView` | No active round, or the previous round is in `DISCUSSION` or `RESULTS` |
| | `current_handoff()` | `HandoffView` (name, avatar, position *i of n*) | `HANDOFF` |
| | `reveal_current()` | `PlayerCard` | `HANDOFF` |
| | `conceal_current()` | The next `HandoffView`, or a `DiscussionView` | `REVEALED` |
| | `auto_conceal()` | `HandoffView` for the same player | `REVEALED`, `PEEK_REVEALED` |
| | `discussion_view()` | Category (if shown), imposter count, starting player, turn order, timer settings | `DISCUSSION` |
| | `begin_peek(id)`, `reveal_peek()`, `end_peek()` | Handoff view, card, discussion view | `DISCUSSION` and `PEEK_*` |
| | `show_results()` | `ResultView` | `DISCUSSION` |
| | `end_round()` | — | `DISCUSSION` |
| | `cancel_round()` | — | `HANDOFF`, `REVEALED` |
| Data | `reset_imposter_history()`, `reset_word_history()`, `reset_players()`, `reset_all()` | — | No active round |
| | `content_report()`, `pending_notices()` | Report and notice lists | Always |
| | `content_overview()` | Per-category counts by difficulty and by mode, plus issues (Settings → Content) | Always |
| Other | `custom_word_context()` | Required custom-word fields for the mode, and the possible setters | Always |
| | `result_view()`, `leave_results()` | The shown results; leaving them (T13) | `RESULTS` |
| | `preferences`, `update_preferences(p)` | Theme, reduced motion, window state; saved when no round is in progress (D-41) | Always |
| | `shutdown(preferences)` | Commits or cancels an open round (T14) and saves pending preferences | Always |

---

## 10. Content and persistence schemas

### 10.1 Content schema v1

An illustrative example. The `aliases`, `tags` and minimal entry below are examples, not existing content.

```json
{
  "schema_version": 1,
  "id": "animals",
  "name": "Animals",
  "description": "Pets, wildlife and everything in between.",
  "language": "en",
  "words": [
    {
      "id": "animals_dog",
      "word": "Dog",
      "difficulty": "easy",
      "hints": ["Companion", "Social", "Playful"],
      "related": ["animals_wolf", "animals_fox", "animals_cat"],
      "aliases": ["Hound"],
      "tags": ["pet", "mammal"]
    },
    {
      "id": "animals_axolotl",
      "word": "Axolotl"
    }
  ]
}
```

The second entry is the minimal valid form. It can be drawn in Classic mode without hints. It is ineligible for Classic with hints (no hints) and for Hidden mode (no related words).

**Category fields**

| Field | Type | Required | Rules |
|---|---|---|---|
| `schema_version` | integer | Yes | Must be a version the loader supports (1) |
| `id` | string | Yes | `^[a-z0-9]+(_[a-z0-9]+)*$`, ≤ 64 characters, globally unique, permanent; should equal the file name stem |
| `name` | string | Yes | Display name, 1–40 characters |
| `description` | string | No | ≤ 200 characters |
| `language` | string | No | BCP-47 tag, default `"en"`; informational in v1 |
| `words` | array | Yes | At least one valid entry |

**Word-entry fields**

| Field | Type | Required | Rules |
|---|---|---|---|
| `id` | string | Yes | Same pattern as the category ID, ≤ 64 characters, globally unique, **permanent** (never reused); should be prefixed `<category_id>_` |
| `word` | string | Yes | Display text, 1–40 characters after cleanup (hard limit 100) |
| `difficulty` | `"easy"`, `"medium"` or `"hard"` | No | Missing means *unrated* |
| `hints` | array of strings | No | 1–40 characters each. A hint is *usable* when it is non-empty and not equal to the word or one of its aliases |
| `related` | array of word IDs | No | Must exist, be in the same category, not be the entry itself, and not repeat. Relations are **directional**: only the forward list is used |
| `aliases` | array of strings | No | Alternative names for the same thing. Used for duplicate detection, hint-leak checks and custom-word matching. Never displayed in v1 |
| `tags` | array of strings | No | Lowercase kebab-case, ≤ 30 characters. Loaded and validated but unused in v1 (reserved for filters) |

**Text normalization** (`shared/text.py`, used everywhere comparisons happen)

| Function | Definition | Example |
|---|---|---|
| `clean_display` | NFC, trim, collapse internal whitespace | `"  Ice   Cream "` → `"Ice Cream"` |
| `match_key` | NFKC → casefold → strip diacritics → keep only letters and digits | `"Spider-Man"` → `"spiderman"`; `"Crème Brûlée"` → `"cremebrulee"`; `"X-23"` → `"x23"` |
| `tokens` | NFKC → casefold → strip diacritics → split on non-alphanumerics → keep tokens of ≥ 3 characters | `"Kang the Conqueror"` → `{kang, the, conqueror}` |
| `name_key` | NFKC → casefold → collapse whitespace; punctuation and diacritics are kept | `"ALEX"` and `"alex"` collide; `"José"` and `"Jose"` do not |

**Eligibility** (computed by the catalog; the UI shows the counts)

| Configuration | A word is eligible when |
|---|---|
| Classic, hints off | It is a valid entry |
| Classic, hints on | It has ≥ 1 usable hint |
| Hidden Imposter | It has ≥ 1 valid related word |
| Difficulty filter = all three levels ("Any") | No restriction; unrated words are included |
| Difficulty filter = a strict subset | Its difficulty is in the subset. Unrated words are excluded, and the UI shows how many |

**Versioning policy**

- `schema_version` is an integer, bumped only for **breaking** changes: removing or renaming a field, or changing its meaning.
- Adding an optional field is non-breaking and needs no bump. Older app versions ignore unknown keys with a warning, while strict mode, run by current code in CI, knows every field.
- The loader migrates older versions in memory. A file with a newer version is skipped with an error issue. That can only happen for future user packs, since bundled content always matches the app.
- **IDs are permanent contracts.** A category or word ID is never reused for a different thing. Changing a word's display text keeps its ID, and therefore its history.

### 10.2 Migrating the current files (v0 → v1)

| v0 (current) | v1 |
|---|---|
| Bare top-level array | Object envelope |
| — | `"schema_version": 1` |
| `category` repeated in every entry | Category `id` stated once. The converter checks that all entries agree, then drops the field |
| — | `name` from a mapping: `animals` → "Animals", `food` → "Food", `objects` → "Objects", `marvel` → "Marvel Characters" |
| — | `description` (optional; written by the content owner) |
| — | `"language": "en"` |
| `similarWords` | `related` |
| `id`, `word`, `difficulty`, `hints` | Unchanged |

**Converter** (`tools/convert_legacy_content.py`):

- Reads a v0 file plus `--name` and `--description`, and writes v1 in a diff-friendly format: stable key order, 2-space indent, UTF-8, trailing newline.
- Refuses to overwrite unless given `--in-place`.
- Prints entry counts before and after.
- Is idempotent: v1 input is left unchanged.
- Keep it while the external content pipeline still emits v0.

**Content fixes before release:**

- **Error in strict mode:** `animals_dodo_bird` references `animals_pigeon`, which does not exist. The content owner chooses between pointing it at an existing bird (`animals_ostrich`, `animals_penguin` or `animals_turkey`) and adding a *Pigeon* entry.
- **Warnings worth fixing:** the 5 leaking hints listed in Appendix B.

### 10.3 Content validation rules

Issues fall into two classes:

- **Integrity** issues make data wrong or unusable.
- **Quality** issues are heuristic lint.

At runtime the loader never crashes: it skips or repairs, records an issue, and carries on. **Strict mode** (`--strict`, always on in CI for bundled content) turns every integrity warning into an error. Quality findings never fail a build, but the release checklist (§18.3) requires reviewing them.

| Code | Check | Runtime handling | Runtime severity | Strict |
|---|---|---|---|---|
| **File** | | | | |
| F01 | Not valid UTF-8 JSON | File skipped | Error | Error |
| F02 | File larger than 5 MB | File skipped | Error | Error |
| F03 | Top level is not an object with `schema_version` (e.g. a legacy v0 array) | Skipped; the message names the converter | Error | Error |
| F04 | `schema_version` newer than supported | File skipped | Error | Error |
| F05 | `id` missing or invalid | File skipped | Error | Error |
| F06 | `id` duplicates an already-loaded category | Later file skipped (bundled content loads first) | Error | Error |
| F07 | `name` missing, empty or longer than 40 characters | Skipped if missing or empty; truncated if too long | Error / Warning | Error |
| F08 | `words` missing, not an array, or containing no valid entries | File skipped | Error | Error |
| F09 | File name stem differs from `id` | Loaded | Warning | Error |
| F10 | Unknown top-level key | Ignored | Warning | Error |
| F11 | `description` or `language` invalid (wrong type, description over 200 characters, language not a BCP-47-shaped tag) | Field ignored; default used | Warning | Error |
| F12 | File resolves outside its content root (e.g. a symlink) | File skipped (NFR-13) | Error | Error |
| **Entry** | | | | |
| E01 | Entry not an object, or `id` missing or invalid | Entry skipped | Error | Error |
| E02 | Word ID duplicates an ID anywhere in loaded content | Later entry skipped | Error | Error |
| E03 | ID not prefixed with `<category_id>_` | Loaded | Warning | Error |
| E04 | `word` missing, empty (including no letters or digits at all) or longer than 100 characters | Entry skipped | Error | Error |
| E05 | `word` longer than 40 characters | Loaded (the UI auto-fits text) | Warning | Warning |
| E06 | Word or alias collides by `match_key` with another entry in the same category | Later entry skipped | Warning | Error |
| E07 | Same word in different categories (e.g. a *black widow* spider and the Marvel hero) | Loaded | Info | Info |
| E08 | Invalid `difficulty` value | Treated as unrated | Warning | Error |
| E09 | Optional field has the wrong type | Field ignored | Warning | Error |
| E10 | Unknown entry key | Ignored | Warning | Error |
| **Hints** | | | | |
| H01 | Empty or whitespace-only hint | Dropped | Warning | Error |
| H02 | Duplicate hint in one entry (by `match_key`) | Deduplicated | Warning | Error |
| H03 | Hint equals the word or one of its aliases | Dropped | Warning | Error |
| H04 | Hint contains a token or prefix-stem of the word or an alias: some hint token and some word/alias token (each ≥ 3 characters, via `tokens`) where one is a prefix of the other (e.g. "Bedroom" for *Bed*, "Grass" for *Grasshopper*) | Kept | Warning (quality) | Warning |
| H05 | Hint longer than 40 characters | Kept | Warning (quality) | Warning |
| H06 | No usable hints | Kept; ineligible for Classic with hints | Info | Info |
| H07 | Hint set identical to another entry's in the same category | Kept | Info (quality) | Info |
| **Related words** | | | | |
| R01 | Reference to an unknown ID | Dropped | Warning | Error |
| R02 | Self-reference | Dropped | Warning | Error |
| R03 | Reference to another category | Dropped | Warning | Error |
| R04 | Duplicate reference | Deduplicated | Warning | Error |
| R05 | Referenced word has the same `match_key` as this word or an alias (defense in depth: files cannot trigger it, because E06 already skips colliding entries; catalogs built in code can) | Dropped | Warning | Error |
| R06 | No valid related words | Kept; ineligible for Hidden | Info | Info |
| R07 | Related pair shares a name token (e.g. Potato and Sweet Potato) | Kept | Info (quality) | Info |
| R08 | Relation not reciprocated | Kept | Verbose output only | — |
| **Aliases and tags** | | | | |
| A01 | Alias empty, duplicated, or equal to the word | Dropped | Warning | Error |
| T01 | Tag not lowercase kebab-case, or longer than 30 characters | Dropped | Warning | Error |

**Configuration compatibility** is computed live from the catalog and shown on the configuration screen:

| Code | Situation | Effect |
|---|---|---|
| C01 | An enabled category has no eligible words | Warning; the category is skipped |
| C02 | No enabled category has eligible words | Blocking for database rounds |
| C03 | An eligible pool has fewer than 10 words | Info: words will cycle often |

The CLI `stats` command prints the eligible-word matrix: per category, by mode (Classic, Classic with hints, Hidden) and by difficulty.

### 10.4 User data location and files

- **Location:** the per-user application data directory from `QStandardPaths.AppDataLocation`, named after the constant internal app ID `ImposterGame` (D-32). Renaming the display title later therefore never strands user data. Typical paths [ASM: verify on each OS]:
  - Windows: `%APPDATA%\ImposterGame\`
  - macOS: `~/Library/Application Support/ImposterGame/`
  - Linux: `~/.local/share/ImposterGame/`
- **Fallback (D-57):** if Qt reports an empty or relative location, the usual folder for the system is used: `%APPDATA%` (or `~/AppData/Roaming`), `~/Library/Application Support`, or `$XDG_DATA_HOME` (or `~/.local/share`), each with `ImposterGame`, and the system's temp folder if there is no home folder. A warning is logged. Before 1.6 the data went to a folder relative to the working directory.
- **Override:** `--data-dir PATH`, for development, tests and portable use.

```
<data dir>/
├── settings.json      app preferences + last game configuration
├── roster.json        players (array order = seating order)
├── history.json       imposter-selection window + word bags
├── instance.lock      single-instance lock
├── backups/           last-good copies (*.bak.json) and quarantined corrupt files
├── logs/              imposter.log (rotating)
└── packs/             user content packs (schema v1 category files)
```

- **Separation:**
  - Bundled content is read-only inside the application bundle.
  - User data lives only in the data directory.
  - User packs go in `packs/`; they load after bundled content, are tagged `source=user`, and can never replace a bundled category (F06). The MVP loads them; there is no in-app editor (D-37).
- **Why three files:** they change at different rates, a corrupt file has a smaller blast radius, and each domain can be reset independently (resetting history never touches the roster).

### 10.5 `settings.json` (v1)

```json
{
  "schema_version": 1,
  "app": {
    "theme": "system",
    "reduced_motion": false,
    "window": { "width": 1100, "height": 760, "maximized": false, "fullscreen": false }
  },
  "game": {
    "mode": "classic",
    "imposter_count": 1,
    "imposter_selection": {
      "strategy": "balanced",
      "advanced": { "penalty": 0.5, "decay": 0.6, "min_weight": 0.15 }
    },
    "categories": { "use_all": true, "selected": [] },
    "category_weighting": "equal_category",
    "difficulties": ["easy", "medium", "hard"],
    "show_category": true,
    "mode_options": {
      "classic": { "hints": false },
      "hidden": {}
    },
    "discussion_timer": { "enabled": false, "seconds": 180 }
  }
}
```

- **`categories`:** `use_all: true` means every loaded category, including ones added by future content updates. `use_all: false` means exactly `selected`, with unknown IDs ignored. This keeps a deliberate single-category setup from changing silently when content is added.
- **`imposter_selection.advanced`:** optional. Missing values use the preset. Out-of-range values revert to the preset with a notice. Ranges: `penalty` 0–0.9, `decay` 0–0.95, `min_weight` 0.05–1.0.
- **`mode_options`:** kept separately per mode, so switching modes never loses another mode's options. Options for unknown modes are dropped.
- Every field has a default. Missing fields are filled in, and invalid fields revert to their default with a notice.

### 10.6 `roster.json` (v1)

```json
{
  "schema_version": 1,
  "players": [
    { "id": "8f14e45fceea4c2aa1f3b6d2c0e9a7b1", "name": "Alex", "active": true, "color": 0 },
    { "id": "c9f0f895fb98443b9d1b2e3a4c5d6e7f", "name": "Sam", "active": false, "color": 5 }
  ]
}
```

- **Order and IDs:** array order is seating order. IDs are unique 32-character lowercase hex UUID4 values.
- **Repair on load:** names are cleaned and truncated, duplicates get a " (2)" suffix, and a notice is shown. Players are never dropped silently, because they carry history.
- **`color`:** index into the 12-color avatar palette. Optional; assigned if missing.

### 10.7 `history.json` (v1)

```json
{
  "schema_version": 1,
  "imposter_rounds": [
    {
      "round_id": "0b8e5c2f7a9d4e1f8c3b6a5d4e3f2a1b",
      "ended_at": "2026-12-15T21:04:11Z",
      "mode": "classic",
      "participants": ["8f14e45fceea4c2aa1f3b6d2c0e9a7b1", "c9f0f895fb98443b9d1b2e3a4c5d6e7f", "…"],
      "imposters": ["8f14e45fceea4c2aa1f3b6d2c0e9a7b1"]
    }
  ],
  "word_bags": {
    "animals": ["animals_dog", "animals_wolf", "animals_owl"],
    "marvel": ["marvel_thor"]
  }
}
```

- **`imposter_rounds`:** oldest first, at most 20. On load, malformed records are dropped with a warning: imposters not a subset of participants, k ≥ n, or a duplicate `round_id`.
- **`word_bags`:** per category, the used word IDs in exposure order, most recent last. Unknown categories and IDs are pruned on load.
- **Write timing:** only at round boundaries (§9.3).

### 10.8 Read and write protocol (`persistence/jsonstore.py`)

**Write**

1. Serialize with stable key order, 2-space indent, UTF-8 and a trailing newline.
2. Write `<name>.json.tmp` in the same directory, then flush and `os.fsync`.
3. If the current file is known good, copy it to `backups/<name>.bak.json`. Known good means it loaded cleanly at the current version (no repairs, recovery or migration) or this session wrote it (D-38).
4. `os.replace(tmp, <name>.json)`. This is atomic on the same volume.
5. On failure, log it, keep running on in-memory state, show a non-blocking notice, and try again at the next save.

**Read**

1. **Missing:** use defaults (first run).
2. **Unparseable or structurally invalid:**
   1. Move the file to `backups/<name>.corrupt-<UTC timestamp>.json`.
   2. Try `backups/<name>.bak.json`; if that also fails, use defaults.
   3. Show a notice either way, and save the result at once so the next start is normal.

   *Structurally invalid* means: not a JSON object, no valid `schema_version`, a failed migration, or, for the roster and history, a principal container of the wrong type (`players`, `imposter_rounds`, `word_bags`). Settings have a default for every field, so a wrong-typed settings section reverts field by field instead (D-40).
3. **Older `schema_version`:** migrate step by step in memory, keep the pre-migration file as `backups/<name>.v<old>.json`, then save the migrated version. If that copy can't be kept, the file is not written: it stays as it was for the whole session (read-only, like a newer file), the migrated data is used in memory, and U11 is shown. The next start tries again (D-59).
4. **Newer `schema_version`:** leave the file untouched for the whole session (read-only), use defaults in memory, and show a notice that it was created by a newer version.
5. **Valid:** repair individual fields, applying defaults for missing or invalid ones; each repair produces a warning issue.

### 10.9 How user data survives updates

- **Location:** app updates replace the bundle only; user data lives outside it.
- **Versioning:** every file is versioned and migrated forward, with a backup kept.
- **Stable IDs:** player UUIDs and word and category IDs are permanent contracts, while display text may change freely.
- **Removed content:** IDs that an update removed are pruned from histories and configuration at load. This is never an error. A user pack that fails to load is not removed content: its selection and history are kept until the file is fixed or deleted (D-56).
- **Downgrades:** a file written by a newer version is never modified (§10.8).
- **Folder name:** the data directory name is a constant, independent of the display title.

---

## 11. Adaptive imposter-selection algorithm

### 11.1 Goals and non-goals

**Goals:**

- Fewer back-to-back and clustered repeats.
- Equal long-run shares in a stable group.
- Hard to predict, even in small groups.
- No hard exclusions, no retry loops, and no dependence on list position or names.
- Robust to changing player and imposter counts, and to players joining, leaving and returning.

**Non-goals:** guaranteed turns (round-robin), or eliminating long droughts. Either would require predictability.

### 11.2 Definitions

- **E:** the eligible players for the new round (its participants). **N** = |E|.
- **k:** the number of imposters to select, 1 ≤ k ≤ ⌊(N−1)/2⌋.
- **H:** the committed rounds in the window, at most **L = 20**. Each round r has participants **P_r** and imposters **I_r**. Its age **a_r** is 0 for the most recent committed round, 1 for the one before, and so on.
- **Established player:** appears in P_r for at least one round in H. **New player:** appears in none.
- **Parameters:** base weight **B = 1** (fixed), penalty **P**, decay **d**, floor **w_min**.

### 11.3 Weights

```
share factor   s_r  = (1 − k_r / n_r) / (1 − 1 / n_r)      with n_r = |P_r|, k_r = |I_r|   (s_r = 1 when k_r = 1)

penalty        pen_i = Σ  P · d^(a_r) · s_r                 over rounds r in H where i ∈ I_r

established    w_i  = max(w_min, B − pen_i)

new player     w_i  = mean of w_j over the established players j in E   (B if E has none)

Random         w_i  = 1 for every player in E
```

Why this form:

- **Additive and recency-weighted [REQ].** Geometric decay gives a smooth half-life of about 1.36 rounds at d = 0.6.
- **Share factor [REC].** Under uniform selection a player is picked with probability k/N, so a pick represents an "excess" of 1 − k/N. The penalty is proportional to that excess, normalized so a solo pick (k = 1) costs exactly P. Without it, high imposter ratios produce alternation (Appendix C).
- **Newcomer mean [REC].** A new or long-absent player gets exactly an average established player's chance: precisely 1/N when k = 1. This removes the newcomer tell without any hard rule.
- **Floor [REQ].** Every player stays selectable, and the odds between any two players are capped at 1/w_min.
- **B fixed at 1.** Probabilities depend only on weight ratios, so B is redundant with P and w_min.

### 11.4 Sampling (weighted, without replacement)

```
candidates ← E sorted by player ID       # canonical order: independent of seating order and names
chosen ← empty list
repeat k times:
    total ← sum of w(c) over candidates
    u ← rng.random() × total
    walk candidates accumulating weight; pick the first c whose cumulative weight exceeds u
    (if floating-point rounding leaves none picked, pick the last candidate)
    move c from candidates to chosen
return chosen
```

**Properties:**

- It runs in O(N·k) and always terminates, because every weight is ≥ w_min > 0 and k < N. There are no retries.
- The result is independent of list order, and for a fixed seed also of seating order.
- For k > 1, inclusion probabilities follow standard successive sampling rather than being exactly proportional to weight. This is acceptable.

### 11.5 Parameters and presets

| Strategy (UI label) | P | d | w_min | Window L |
|---|---|---|---|---|
| **Balanced** (default) | 0.50 | 0.60 | 0.15 | 20 |
| **Random** | — | — | — | 20 (history is still recorded) |

Advanced values live only in `settings.json` (§10.5).

Appendix C also documents two presets that were evaluated and rejected:

- **Light** (0.40 / 0.50 / 0.20): weaker repeat reduction.
- **Strong** (0.70 / 0.70 / 0.10): too predictable for small groups. At N = 3 the top-weighted guess is right 1.8× more often than chance.

### 11.6 Intended behavior (Balanced)

- **Bounds:** weights lie in [0.15, 1], so the odds between two players never exceed 6.7 : 1.
- **Recovery:** after one solo imposter turn, a player's weight over the following rounds is 0.50 → 0.70 → 0.82 → 0.89 → 0.94 → 0.96 → 0.98.
- **Effective memory:** contributions older than 8 rounds are below 1 % of B, so the effective memory is about 8 rounds. The 20-round window bounds storage and defines "new player".
- **Stacking:** imposter in each of the last two rounds gives 0.20; in each of the last three, the floor of 0.15.
- **Repeat odds:** with N = 5, k = 1 and everyone else fresh, the last imposter is picked again with probability 0.5 / (0.5 + 4) = 11.1 %, against 20 % under uniform selection.
- **Share factor examples:** a 2-of-5 round gives 0.75, a 3-of-7 round about 0.67, and any 1-of-N round exactly 1.
- **Long-run fairness:** the rule is the same for every player and independent of order, so in a stable group every player's expected long-run share is exactly k/N.
- **Measured (Appendix C):** for k = 1, a repeat ratio of 0.48–0.55 (Random: 1.0) and top-k guessability of 1.17–1.41× chance. The 20-round spread is about 40 % lower than Random at 3 players, tapering to about 12 % lower at 10. In large groups a 20-round window is short compared with the rotation, so evenness over that window is mostly down to chance.

**Worked example** (Balanced; players A–E all participated; k = 1). The last three committed rounds had C as imposter at age 0, A at age 1, and C at age 2.

- A: 1 − 0.5·0.6 = 0.70. C: 1 − (0.5 + 0.5·0.36) = 0.32. B, D and E: 1.00. Total 4.02.
- Probabilities: A 17.4 %, C 8.0 %, and B, D and E 24.9 % each.
- If a new player F joins, w_F = mean(0.70, 0.32, 1, 1, 1) = 0.804, so P(F) = 0.804 / 4.824 = 16.7 % = 1/6 exactly.

### 11.7 Group changes

| Situation | Behavior |
|---|---|
| A player joins | They are new, so they get the mean weight (neutral). |
| A player sits out or is deleted | They are not in E. Their history entries remain and age normally; deleted IDs are ignored until they roll off. |
| A player returns within 20 rounds | They are established, and their penalties decayed during the absence (usually close to B). |
| A player returns after 20 or more rounds | They are new again and get the mean weight. |
| A player is renamed or reordered | No effect: weights are keyed by ID and sampling uses canonical order. |
| N or k changes between rounds | Each historical round uses its own n_r and k_r in s_r. No recalibration is needed. |
| Custom-word setter | Not a participant that round: no card, not selectable, not penalized. |
| The mode changes | History is shared across modes; being imposter counts the same in either. |
| The strategy changes | History is kept. Random still records it, so switching back to Balanced works immediately. |

### 11.8 History maintenance

Rounds are appended on commit (§9.3), and the list is trimmed to 20. Settings → Data → "Reset imposter history" clears it, with confirmation.

### 11.9 Statistical testing strategy

| Test | Method | Pass criterion |
|---|---|---|
| Exact weights | Hand-built histories: the worked example, share factors, the floor, newcomers, an all-new group | Exact values (tolerance 1e-12) |
| Order independence | Same seed, with permuted input lists and renamed players | Identical selection |
| Sampler correctness | Fixed weights, N ≤ 6, k ∈ {1, 2}: exact successive-sampling inclusion probabilities by enumeration, compared with 20,000 seeded draws | χ² goodness of fit, p > 0.001 |
| Random strategy | 20,000 seeded rounds over an (N, k) grid | χ² against uniform, p > 0.001 |
| Balanced behavior | 3,000 rounds × 3 seeds for N ∈ {3, 4, 5, 6, 8, 10} with k = 1, plus (5, 2), (8, 2) and (7, 3) | Repeat ratio ≤ 0.65 (k = 1) or ≤ 0.90 (k > 1); guessability ≤ 1.50; per-player totals consistent with equal shares (χ², p > 0.001); spread ≤ 0.90 × Random's for N ≤ 6, and never above Random's for any tested configuration |
| Newcomer neutrality | A steady-state group plus one newcomer, over many seeds | The newcomer's computed probability is exactly 1/N (k = 1) |
| Group churn | Scripted joins, leaves, returns and k changes | No errors; weights stay in [w_min, 1]; invariants hold |
| Input validation | k ≥ N, k < 1, an empty E | Rejected before sampling |

**Test hygiene:**

- Every statistical test uses fixed seeds, so results are deterministic and never flaky.
- Thresholds leave margin over Appendix C, so legitimate refactors (for example, a different order of RNG calls) still pass.
- Slow suites are marked `@pytest.mark.slow` and run in CI.

---

## 12. Word selection and repetition prevention

### 12.1 Pools

- **Enabled categories:** C, from the configuration. For each category c in C, the **eligible pool** E_c is the set of its words that pass the difficulty filter and the mode's eligibility rule (§10.1).
- **Active categories:** C* = the categories in C with |E_c| > 0. An enabled category with an empty pool is skipped, and the configuration screen shows this as a warning, so it is never silent.
- **No active categories:** database rounds cannot start, which is a blocking issue. Custom words still work.

### 12.2 State

`WordHistory` maps each category ID to an ordered list `used_c` of exposed word IDs, most recent last. It is persisted as `word_bags` (§10.7). Marking a word exposed moves it to the end of the list if it is already present, or appends it otherwise.

### 12.3 Draw procedure

```
choose category c from C*:
    equal_category → uniform over C*
    equal_word     → with probability |E_c| / (sum of |E_x| over C*)
A ← E_c minus used_c
if A is empty:                                   # cycle complete → pool-scoped reset
    K ← min(3, |E_c| − 1)
    keep ← the K most recent entries of used_c that are in E_c
    used_c ← (entries of used_c not in E_c, in order) followed by keep
    A ← E_c minus used_c
secret ← rng.choice(sorted(A))                   # sort first: set order varies with the hash seed
```

The words exposed by a round are marked when it closes or is canceled (§9.3).

### 12.4 Guarantees

- **Shuffle-bag property:** with fixed filters, no word repeats within its category until every eligible word in that category has been used.
- **Cycle boundary:** the up to 3 most recent exposures are never the first draws of the next cycle.
- **Filter changes:** history is kept, and availability is always E_c minus `used_c`. A reset touches only the current pool, so words outside the current filter keep their "used" status.
- **Category toggles:** a disabled category's bag is left untouched and resumes when the category is re-enabled.
- **Content changes:** new words are available immediately; removed IDs are pruned on load; a renamed word (same ID) keeps its history.
- **Long run:** with equal-word weighting every eligible word appears equally often; with equal-category weighting every active category appears equally often, whatever its size.
- **No retry loops:** every draw samples from a precomputed, non-empty set.

### 12.5 Alternate word (Hidden mode)

```
R ← valid related words of the secret (resolved, same category, ≠ secret, different match key)
unused ← R minus used_c
alternate ← rng.choice(sorted(unused if unused is non-empty else R))
```

- **No difficulty filter (D-20).** The difficulty filter applies to the secret word only. Filtering alternates too would silently shrink or empty R for some words, and related words are curated to be recognizable anyway.
- **Exposure:** the alternate is marked exposed together with the secret word.

### 12.6 Hint (Classic mode with hints)

`hint ← rng.choice(usable hints of the secret)`. Every imposter receives the same hint. It is stored in the round and shown in the results.

### 12.7 Custom words

Custom words are never drawn or recorded. One exception: if a custom word matches a database entry and its metadata is used, that entry is marked exposed.

### 12.8 Reset

Settings → Data → "Reset word history" clears every bag.

### 12.9 Tests

- **Permutation property:** across ≥ 500 seeds, with fixed filters, every run of |E_c| draws from one category is a permutation of E_c.
- **Mid-cycle changes:** with random filter and category toggles between draws, every draw is in the chosen category's E_c, and no word repeats before every word in the current pool has been used since its last use.
- **Cycle boundary:** the last exposure is never the first draw of the next cycle (|E_c| ≥ 2).
- **Frequencies:** long-run frequencies for equal-category and equal-word weighting pass χ² tests (fixed seeds).
- **Hidden mode:** the alternate is always a valid related word, prefers unused words, and never equals the secret.
- **Content changes:** unknown IDs are pruned, and new words can be drawn.
- **Determinism:** the same seed gives the same sequence. One test runs the draw sequence in two subprocesses with different `PYTHONHASHSEED` values and compares the results.

---

## 13. Game-mode specifications

### 13.1 Mode interface (conceptual)

| Member | Purpose |
|---|---|
| `id`, name and description keys | Registry key and translated UI text |
| `options` | Declarative descriptors (boolean, choice, integer range) with defaults. The configuration screen renders them generically |
| `max_imposters(N)` | Upper bound; both current modes use ⌊(N−1)/2⌋ |
| `is_eligible(entry, options)` | Word eligibility for this mode |
| `custom_word_fields(options)` | Which custom-word fields are required or optional |
| `validate(config, catalog)` | Mode-specific issues |
| `deal(context)` | Builds one `PlayerCard` per participant plus mode-specific result data, from the secret, imposters, participants, options, catalog and RNG |
| `Deal.details` | Extra data for the results screen (alternate word, hint), returned by `deal` and fixed with the cards (D-34) |

**Responsibilities:**

- **The engine owns** roster and configuration validation, word drawing, imposter selection, the starting player, the round lifecycle and history.
- **Modes own** word eligibility, card content, mode options and result details.

**Adding a mode:**

1. Write one module implementing the interface.
2. Add one line to the registry.
3. Add its UI strings and a How-to-play section.

No engine or UI change is needed as long as the mode uses the existing card slots and option types. Modes are listed explicitly in the registry; there is no dynamic plugin discovery.

**`PlayerCard`** is the only data the reveal screen receives. All of its fields are excluded from `repr`.

| Field | Meaning |
|---|---|
| `headline` | Enum: `YOUR_WORD` or `YOU_ARE_IMPOSTER` |
| `main_text` | The word to display. Empty for Classic imposters, where the UI shows the localized "Imposter" |
| `category_label` | Present when "show category" is on |
| `hint` | Present for Classic imposters when hints are on |

Hidden-mode cards always use `YOUR_WORD`.

### 13.2 Rules common to all modes

- **Participants:** 3–20, meaning the active players minus any custom-word setter.
- **Imposters:** 1 ≤ k ≤ ⌊(N−1)/2⌋, so imposters are always a strict minority. The UI also shows a recommendation, never enforced: 1 for 3–7 players, 2 for 8–12, 3 for 13–20.

| Players N | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 12 | 15 | 20 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Max imposters | 1 | 1 | 2 | 2 | 3 | 3 | 4 | 4 | 5 | 7 | 9 |
| Recommended | 1 | 1 | 1 | 1 | 1 | 2 | 2 | 2 | 2 | 3 | 3 |

- **Starting player:**
  - Chosen uniformly over all participants, independent of roles, from the same RNG at deal time, and revealed when discussion begins.
  - Turn order is seating order starting from that player.
  - There is no option to bias the choice: the starter is announced publicly, so any bias would leak role information.
- **Reveal order:** seating order, starting with the first active player.
- **Category display:** when "show category" is on, it applies to every card and to the discussion screen.
- **Presentation:** one neutral, fixed-slot card layout for every role (§14.6).
- **Imposter count:** public, shown in the lobby and during discussion.

### 13.3 Classic Imposter

| Card slot | Regular player | Imposter |
|---|---|---|
| Headline | Your word | You are the imposter |
| Main text | The secret word | "Imposter" |
| Detail | Category (if shown) | Category (if shown) · Hint (if enabled) |

- **Hints (default off):** when on, only words with at least one usable hint are drawn. One hint is chosen per round, and every imposter gets the same one. A hint is never silently dropped.
- **Multiple imposters** are not told who the others are. An "imposters know each other" option is Later.
- **Results:** the imposters, the secret word, and the hint that was shown (or "no hint").
- **House rule:** How to play may mention one (not enforced by the app): a caught imposter may guess the word to steal the win.

### 13.4 Hidden Imposter

- **Card:** every card reads "Your word", followed by the word and, if shown, the category. Regular players see the secret word; imposters see the alternate word.
- **Imposters are not told their role.** Role-free cards guarantee identical presentation: the same component, layout, animation, timing and sound. Only the word text differs.
- **Alternate word:** all imposters share one alternate word by default. A different alternate per imposter is Later.
- **Eligibility:** a word needs at least one valid related word in the same category, and alternates are chosen per §12.5. Because related words must share the category, the category shown is consistent for every player.
- **Hint option:** not applicable in this mode, so it is shown disabled with an explanation.
- **Imposter count:** the recommendation is 1. With 2 or more, the imposters form a small group sharing a word, and they may even suspect the majority; How to play explains this.
- **Results:** the imposters, the majority word and the imposter word.
- **Content risk:** related words that are near-synonyms, or that share a name token (Potato and Sweet Potato), make rounds very hard. Alias collisions are rejected (R05), and shared tokens are reported for content review (R07).

### 13.5 Custom-word rounds

**Flow:**

1. From the lobby or results screen, choose "Custom word…".
2. A privacy prompt asks that only the word setter can see the screen.
3. The setter fills in the fields below, optionally accepting a database match.
4. Start hands off to the first participant.

No screen shows the word again until the results.

| Field | Rule |
|---|---|
| Word setter | Required, explicit choice with no preselection: one active player (who sits out), or "Someone who isn't playing" |
| Secret word | Required; 1–40 characters after cleanup |
| Hint (Classic with hints on) | Either hint text (1–40 characters, not containing the word's match key) or the explicit "No hint" option. One of the two is required |
| Alternate word (Hidden) | Required; 1–40 characters; its match key must differ from the secret's |
| Category label | Optional, ≤ 30 characters, default "Custom". Shown when "show category" is on |

- **Why the setter sits out:** they know the word, and in Hidden mode the alternate too. As a selectable player they could become an imposter who already knows the word. As a guaranteed-innocent regular they would skew the deduction. Sitting out keeps the standard rules: "You picked the word, so you host this round."
- **Player limits:** without the setter, the round must still have N ≥ 3 and k ≤ the maximum. Otherwise it is a blocking issue.
- **Database match:** if the secret word's match key equals a word or alias in any loaded category, enabled or not, the dialog offers: "Found 'Dog' in Animals: use its hints, related words and category?" Accepting prefills fields that stay editable. With several matches, the setter picks one from a list.
- **Persistence:** custom words are never persisted and never added to content. Imposter history counts the round normally, without the setter. Word bags only mark a matched database entry as exposed.

### 13.6 Results and the next round

- **Results show** each imposter (avatar and name), the secret word, and the mode-specific details.
- **Actions:**
  - **Play again** (primary) starts a new database round with the same configuration.
  - **Custom word…**
  - **Back to lobby**
  - **Main menu**
- **Disabled Play again:** if the configuration has become invalid (for example, its content disappeared), Play again is disabled and the reason is shown.

---

## 14. UI/UX design direction and screen navigation

### 14.1 Principles

1. **Party-first:** big type, bold cards, and one obvious primary action per screen.
2. **Secrecy-first:** every screen that can show a secret sits behind a handoff, and nothing secret is pre-rendered or left behind.
3. **Calm chrome:** minimal text, details on demand, and no clutter during play.
4. **Consistency:** one token set, one component library, and the primary action always in the same place.
5. **Forgiving:** removals can be undone. Confirmations are reserved for destructive or round-ending actions.

### 14.2 Visual language

- **Design tokens** (single source: `ui/theme/tokens.py`):
  - color roles: `bg`, `surface`, `surface_alt`, `border`, `text`, `text_muted`, `primary`, `on_primary`, `accent`, `success`, `warning`, `danger`, `focus`;
  - spacing scale: 4 / 8 / 12 / 16 / 24 / 32 / 48;
  - radii: 12 (controls), 20 (cards); no shadows.

  QSS is generated from the tokens; screens never hard-code colors.
- **Themes:** light and dark palettes. By default the app follows the system color scheme and tracks live changes (Qt ≥ 6.5); the user can override it.
- **Direction [REC, D-64]: the ground tells the table who should look.** It follows the phase, never a role (RP9, RP10):
  - **plain** (pale green-white, or green-black in the dark theme): everyone may look (lobby, options, discussion);
  - **stage** (bottle green): one person should look (handoff, card, re-check, custom word). The main menu uses it too;
  - **finale** (pink, or deep raspberry in the dark theme): the results.

  Pink marks the one action on the stage, and the odd one out on the main menu. Cards on the stage are the same for every role.
- **Typography:** Gabarito, with Nunito for the scripts it lacks; both SIL OFL and bundled. Type scale: caption 14, body 17, subtitle 21, title 32, heading 44, display 56, wordmark 92. The reveal word is 56–96 and auto-fits the card width (minimum 32); player names auto-fit too.
- **Avatars:** a colored circle with initials, using a 12-color palette tuned for both themes. Color is never the only identifier; the name is always shown.
- **Icons:** SVG line icons with a single stroke weight, tinted from tokens. *MVP (D-44, D-64): the only icon buttons are Rename, Save and Remove in the player list, with tooltips and accessible names; the other glyphs are the drag handle, the checkbox tick and the drop-down chevron. All are generated as SVG from the palette.*
- **Contrast:** WCAG AA in both themes: 4.5:1 for body text, 3:1 for large text and UI components. A unit test computes the contrast ratio of every foreground/background token pair.

### 14.3 Motion

- **Screen transitions:** a 180 ms fade or slide.
- **Card reveal:** a 200–250 ms scale or fade that starts only after the player acts. **Hiding is instant:** the content is cleared first, so any exit animation shows an empty card.
- **Timer:** a smooth ring that pulses in the last 10 s. "Time's up" shows a flash and a message, with no auto-advance.
- **Results:** a short staggered reveal of the imposter names (≤ 600 ms in total), skippable by any input.
- **Reduced motion:** every animation becomes an instant change or a ≤ 100 ms fade.
- **Input:** animations never block input, except for the deliberate reveal lockout.

### 14.4 Layout

- **Window:** default 1100×760, minimum 720×540, resizable, with fullscreen on F11.
- **Content width:** the main menu, lobby, discussion and results use two panes, at most 1040 px together: content at the left, the next action at the right. Options and settings are ruled sections (title left, controls right) at most 880 px wide. Reveal, custom word and help keep one column of at most 760 px. The reveal card scales with the window (minimum 320 px wide).
- **Primary action:** one large button per screen, at the bottom: of the right pane (lobby, discussion), of the window (options, results), or centered (reveal). It stays in view while the content scrolls, except in the custom-word form.
- **Targets:** primary buttons are ≥ 48 px high, other controls ≥ 44 px, with ≥ 8 px between targets.

### 14.5 Screens

| # | Screen | Content and behavior |
|---|---|---|
| 1 | **Main menu** | Wordmark; **Play** (primary), How to play, Settings, Quit. A banner shows notices (data recovered, content issues). On first run, Play leads to an empty lobby with guidance. |
| 2 | **Lobby** (game setup) | **Player list:** avatar, name, "Playing" toggle, drag handle, edit, delete (with an undo toast). **Quick-add field:** "Add a player…"; Enter adds and keeps focus. **Count line** (beside the title): "5 playing · 1 sitting out". **Next round** panel at the right: the settings, one per line, with a **Change** button. **Custom word…** (secondary) and **Start round** (primary) below it. In a narrow window the "Playing" toggles drop their word so that names stay whole. Empty state: "Add at least 3 players to start". When Start is disabled, the reason is shown with a quick fix (e.g. "Use 1 imposter"). |
| 3 | **Game configuration** | **Mode:** two large selectable cards with one-line descriptions. **Imposters:** a stepper showing the maximum and "Recommended: N". **Categories:** an "All categories" switch and toggle chips showing eligible counts, with warnings for empty pools. **Word selection:** equal chance per category or per word; difficulty chips. **Mode options:** rendered from descriptors (Classic: hints; Hidden: a note that hints do not apply). **Cards:** show category. **Discussion timer:** toggle and duration. **Advanced:** imposter selection, Balanced or Random, each with a one-line explanation. Changes apply and save immediately; **Done** returns to the lobby. |
| 4 | **Custom word setup** | Opens with the privacy prompt. Fields depend on the mode (§13.5), along with the setter choice and the database-match banner. **Start round**. |
| 5 | **Private reveal** | Handoff and revealed states (§14.6); progress indicator "3 of 6"; pause button. |
| 6 | **Discussion** | Category (if shown) and "1 imposter among 6 players"; "**Alex starts**" with the turn order as avatar chips; timer (if enabled) with Start, Pause and Reset; **Re-check a card** (P1); **Reveal results** (primary, behind a confirmation: "Reveal the imposter?"). The pause menu offers How to play and End round. |
| 7 | **Results** | "The imposter was…"; the imposters' avatars and names; the secret word and the mode details (imposter word or hint). **Play again** (primary), Custom word…, Back to lobby, Main menu. |
| 8 | **Settings** | **Appearance:** theme, reduced motion. **Data:** reset imposter history, reset word history, reset players, reset everything (each confirmed), open data folder. **Content:** a report of categories, counts by difficulty and eligibility, and issues. **About:** version, Python and Qt versions, licenses, credits. |
| 9 | **How to play** | Markdown rendered in a `QTextBrowser`. Sections: Goal · Setup · Passing the device · Discussion · Results · Classic · Hidden · Custom words · Tips. Reachable from the main menu and the discussion pause menu. |
| — | **Pause overlay** | During the reveal: Resume, Cancel round (confirmed). During discussion: Resume, How to play, End round (confirmed). |

### 14.6 Private reveal: interaction design and exposure protections

- **Handoff state:**
  - a large avatar and "Pass the device to **Alex**", with "Only Alex should look at the screen" below;
  - a button reading "I'm Alex: show my card";
  - progress dots.
- **Revealed state:**
  - the card's three fixed slots: headline, main text, detail;
  - a **Hide & pass** button placed in a different position from the reveal button.

  After the last player hides, the screen reads "Everyone has seen their card", followed by **Start discussion**.

Each protection below is covered by a test.

| # | Protection (reveal) |
|---|---|
| RP1 | **Explicit identity step:** revealing requires activating the button that names the player. |
| RP2 | **Input lockout:** the reveal control ignores input for 600 ms after a handoff screen appears. The reveal and hide controls sit in different positions, so a double-click cannot carry over. |
| RP3 | **No default-button activation:** the reveal button is never a default or auto-default button. Holding Enter or Space cannot trigger it through key repeat; it needs a fresh press after the lockout. |
| RP4 | **Just-in-time content:** the card receives text only when revealed. Hiding clears it (labels emptied, widget hidden) before any transition starts. The screen never holds data for anyone but the current player. |
| RP5 | **Auto-conceal:** if the window deactivates, minimizes or loses focus while a card is shown, the card is cleared and the same player's handoff returns. |
| RP6 | **No back navigation** inside the sequence. Esc opens the pause overlay, which hides the card first. |
| RP7 | **Results unreachable early:** an engine phase guard and a navigator guard both block it, and "Reveal results" needs confirmation. |
| RP8 | **Cleanup on leave:** every screen holding secret data clears it in `on_leave`. |
| RP9 | **Hidden mode:** one code path for every player, with no role-dependent styling, sound or timing. |
| RP10 | **Classic mode:** neutral styling. The imposter card uses the same colors and layout as a regular card; only its text differs. |

### 14.7 Keyboard and accessibility

| Key | Action |
|---|---|
| Tab / Shift+Tab | Move focus (with a visible focus ring) |
| Enter / Space | Activate the focused control (subject to the lockout on reveal screens) |
| Esc | Back (menus and forms), or the pause overlay (during a round) |
| F11 | Toggle fullscreen |
| Alt+↑ / Alt+↓ | Move the focused player up or down |
| Delete, Ctrl+Z | Remove the focused player; undo the last removal |

- No global shortcut can reveal a card or show results.
- Every control has an accessible name. Card text exists only while the card is revealed.
- The OS font scaling setting is respected, and no text is embedded in images.

### 14.8 Copy, tone and notices

- **Tone:** short, friendly, imperative, second person ("Pass to Sam", "Only you should see this", "Hide & pass").
- **Errors** say what to do ("Add 1 more player to start").
- **Translation:** every string goes through `tr()`. Issue codes are mapped to messages in one module.
- **Interruptions:** banners and toasts are non-blocking, for recoveries, content issues and failed saves. Blocking dialogs are reserved for destructive confirmations and fatal startup errors.

---

## 15. Edge cases, validation rules and failure behavior

### 15.1 Player names and limits

- **Cleanup:** NFC, trim, and collapse internal whitespace. The result must be 1–20 characters (code points) with at least one visible character and no control characters.
- **Uniqueness:** names must be unique by `name_key` across the whole roster, including players sitting out. A player may rename themselves to a case variant of their own name.
- **Limits:** 3–20 active players and at most 50 in the roster.
  - Start is blocked outside the active range.
  - Activating a 21st player is refused with a message.
  - Adding is disabled once the roster holds 50 players.
  - A player added while 20 are active joins as sitting out, with a notice (P08, D-35).
- **Undo of a removal:** the last 10 removals can be undone. Undo is refused once expired (P09) or if another player has taken the name meanwhile (P04). A restored player who was playing sits out if 20 are already active (P08). (D-36)

### 15.2 Configuration validation

**Blocking errors** disable Start, show the reason, and offer a quick fix where one exists:

- fewer than 3 or more than 20 participants;
- an imposter count outside 1 to the maximum, for example after players leave. The quick fix is "Use N imposters"; the count is **never clamped silently**;
- no difficulty level selected (quick fix: "Use every difficulty", D-46);
- no enabled category with eligible words (database rounds only; when no category is enabled at all, the quick fix is "Use all categories", D-46);
- a custom word with a missing required field, an alternate equal to the secret, no setter chosen, or too few participants once the setter sits out.

**Warnings** still allow Start:

- an enabled category with no eligible words, which is skipped;
- an imposter count above the recommendation;
- Hidden mode with 2 or more imposters, who will share one word.

An eligible pool of fewer than 10 words is an informational note (C03, §10.3) and also allows Start. Every condition has an issue code (§15.9).

### 15.3 Round edge cases

| Situation | Behavior |
|---|---|
| Double-click or key repeat on Hide | The lockout and separate button positions stop the next card from being revealed. |
| Window loses focus while a card is shown | Auto-conceal back to the same player's handoff. |
| The wrong person activates reveal | Mitigated by the button naming the player. Otherwise the group can cancel the round: the word is marked used and nothing enters imposter history. |
| Someone saw another player's card | Cancel the round and start a new one with a new word; the seen word is marked used. |
| A player forgot their word | Re-check flow during discussion (P1). |
| App closed during the reveal | After confirmation, the round is canceled and the word marked used. |
| App closed during discussion | After confirmation, the round is closed and committed. |
| Crash mid-round | The round is lost and nothing is committed; the next launch is normal. |
| Configuration edited mid-round | Impossible: the lobby and settings are locked during rounds, and the round uses a snapshot. |
| Every word in a pool has been used | Pool-scoped reset (§12.3). |
| A pool has a single eligible word | It works, but the word repeats every round (note C03). |
| Hidden mode: every related word of the secret is already used | Falls back to any valid related word (§12.5). |

### 15.4 Content failures

| Situation | Behavior |
|---|---|
| Content folder missing or empty | The app still starts. Database rounds are blocked (C02), custom words remain playable, and a notice is shown (K01). Stored configuration and history are left as they are (D-39). |
| Invalid file | Skipped, recorded in the content report, and a notice is shown. |
| Invalid entries | Skipped or repaired per §10.3. |
| Duplicate category ID (e.g. a future user pack vs bundled content) | The later file is skipped. |
| A history word was removed from content | Pruned (debug log only). |
| A configured category no longer exists | Dropped from the configuration, with a notice. |

### 15.5 Persistence failures

| Situation | Behavior |
|---|---|
| Data directory not writable | The app runs from memory with a persistent "Changes can't be saved" notice. |
| Write error or full disk | In-memory state is kept, a notice is shown, and the next save retries. The previous file is intact because writes are atomic. |
| Corrupt file | Quarantined, then restored from the backup or from defaults, with a notice. |
| File written by a newer version | Read-only for the session; defaults are used, with a notice. |
| A second app instance starts | Refused with a message. |

### 15.6 Unexpected errors

- **Global hooks:** `sys.excepthook`, `threading.excepthook` and a Qt message handler log the traceback, without local variables.
- **User-facing dialog:** "Something went wrong. Your players and settings are safe." It offers a *Copy details* button. The details contain no secrets, because exception messages never include them (S4).
- **Recovery:** an active round is canceled (before discussion) or closed (from discussion on), and the app returns to the lobby. **Recovery never shows a card or a result.**

### 15.7 Secrecy rules (consolidated; each one is tested)

| # | Rule |
|---|---|
| S1 | The engine returns a card only on `reveal` from `HANDOFF` or `PEEK_HANDOFF`, and results only in `RESULTS`. Any other attempt raises `PhaseError`. |
| S2 | Hidden-mode cards contain no role information. |
| S3 | Secret-bearing fields are excluded from `repr`. The reprs of `Round`, `Deal`, `PlayerCard` and `RoundResult` show only IDs and phase. |
| S4 | Exception messages never interpolate words, hints, alternate words or role assignments. |
| S5 | At every level, logs never contain words, word IDs, hints, alternate words, the active round's category, player names or role assignments. |
| S6 | Nothing about an active round is written to disk; history is written only after the round closes or is canceled. |
| S7 | The reveal UI uses just-in-time content; clears on hide, leave and focus loss; enforces the lockout; and has no shortcuts (§14.6). |
| S8 | The RNG seed is never logged, because seed plus algorithm would let someone replay a round. `--seed` is a development-only flag. |

### 15.8 Logging policy

- Standard `logging` with a logger per module, configured once in `app/logging_setup.py` and called from the composition root.
- **Handlers:** a rotating file at `<data>/logs/imposter.log` (1 MB × 3), plus the console with `--debug`.
- **Level:** INFO by default, DEBUG with `--debug`.
- **Logged:**
  - app start (app, Python, Qt and OS versions) and the data directory;
  - the content load summary (files, categories, word counts, issue counts by severity);
  - persistence events (load, save, migrate, recover);
  - the round lifecycle (`round_id`, mode, N, k, phase changes, durations);
  - warnings and errors.
- **Never logged:** everything listed in S5 and S8.
- Qt's own warnings are routed into `logging` through a message handler.

### 15.9 Issue codes (core, user data, notices)

The core reports problems as codes with numeric or ID parameters; the UI maps each code to a translatable message (D-30). Content codes are in §10.3. Parameters never carry secret words (S4) or player names (S5).

| Code | Severity | Condition |
|---|---|---|
| **Players (§15.1)** | | |
| P01 | Error | Name empty or without a visible character |
| P02 | Error | Name longer than 20 characters |
| P03 | Error | Name contains control characters |
| P04 | Error | Name already taken (by `name_key`), also when undoing a removal |
| P05 | Error | Roster already holds 50 players |
| P06 | Error | Activating would exceed 20 active players |
| P07 | Error | Unknown player ID |
| P08 | Warning | Added or restored as sitting out because 20 players are active |
| P09 | Error | The removal can no longer be undone |
| **Configuration (§15.2)** | | |
| G01 | Error | Fewer than 3 participants (a parameter says whether the custom-word setter was excluded) |
| G02 | Error | More than 20 participants |
| G03 | Error | Imposter count outside 1 to the maximum; carries the quick-fix count |
| G04 | Error | No difficulty level selected |
| G05 | Warning | Imposter count above the recommendation |
| G06 | Warning | Hidden mode with 2 or more imposters (they share one word) |
| G07 | Error | Unknown mode (defensive: settings are reconciled at load) |
| G08 | Error | No category enabled (database rounds) |
| C01–C03 | | Content compatibility, see §10.3 |
| **Custom words (§13.5)** | | |
| W01 | Error | No word setter chosen |
| W02 | Error | The setter is not an active player |
| W03 | Error | Secret word missing or without letters or digits |
| W04 | Error | Secret word longer than 40 characters |
| W05 | Error | Classic with hints: neither a hint nor "No hint" chosen |
| W06 | Error | Hint longer than 40 characters |
| W07 | Error | Hint contains the secret word's match key |
| W08 | Error | Hidden: alternate word missing or without letters or digits |
| W09 | Error | Alternate word longer than 40 characters |
| W10 | Error | Alternate word equal to the secret word (by match key) |
| W11 | Error | Category label longer than 30 characters |
| W12 | Warning | Classic with hints: the hint shares a word stem with the secret word, by the H04 rule (§10.3), e.g. "Grass" for *Grasshopper* (D-52) |
| **User data (§10.8, §15.5)** | | |
| U01 | Warning | A damaged file was quarantined and its last good copy restored |
| U02 | Warning | A damaged file was quarantined and no backup was usable; defaults are used |
| U03 | Warning | A file from a newer version is left untouched and not saved this session |
| U04 | Info | A file was upgraded to the current format; the old one is kept in `backups/` |
| U05 | Warning | An invalid value reverted to its default (parameters: file and field path) |
| U06 | Warning | Malformed entries were dropped (history rounds, bag entries, non-object roster entries) |
| U07 | Warning | Player entries were repaired (name, duplicate name, ID or color) |
| U08 | Warning | More than 20 players were marked as playing; the rest now sit out |
| U09 | Warning | A save failed; the next save retries |
| U10 | Error | The data directory cannot be written; changes are not saved (replaces U09) |
| U11 | Warning | A file was upgraded in memory, but its old version couldn't be kept in `backups/`, so the file is left untouched and not saved this session (D-59) |
| **Content notices (§15.4)** | | |
| K01 | Error | No content could be loaded: database rounds are unavailable, custom words still work |
| K02 | Warning | Invalid content files were skipped |
| K03 | Warning | Selected categories no longer exist and were removed from the configuration. A category whose file failed to load (K02) still exists: it stays selected (D-56) |
| K04 | Info | Problems were found in user content packs (see Settings → Content) |

---

## 16. Testing strategy

### 16.1 Layers and targets

| Layer | Tooling | Focus | Target |
|---|---|---|---|
| `shared`, `content`, `core` | pytest | Rules, algorithms, state machine, parsing | ≥ 90 % line and branch coverage |
| `persistence` | pytest + `tmp_path` | Round trips, atomic writes, recovery, migrations | ≥ 85 % |
| `app` | pytest | Headless end-to-end flows, restarts, secrecy | ≥ 80 % |
| `ui` | pytest-qt, offscreen | Screen smoke tests and the critical secrecy flows | Key flows only (no coverage target) |
| Statistics | pytest `-m slow` | Selection and word-bag distributions | All suites, in CI |
| Content | pytest + CLI | Bundled content passes strict validation | 100 % of files |
| Architecture | pytest (AST scan) | Import rules and randomness usage (§6.1) | Always on |

### 16.2 Determinism and fixtures

- **Injected dependencies:**
  - an RNG (`rng(seed)` fixture);
  - a fake monotonic clock for timer tests;
  - a sequential ID factory;
  - a temporary data directory.
- **No ordering dependence:** never rely on set iteration order; sort before any random choice.
- **Assertions:** check properties and distributions, not exact random sequences. The exception is a small set of **RNG-free golden vectors**, pinned on purpose as a cross-implementation reference for future ports:
  - weights for given histories;
  - eligibility results;
  - pool-reset results for given exposure lists.

### 16.3 Key suites

- **Content:**
  - one fixture file per validation code in §10.3, each producing exactly its expected issue;
  - strict validation of the real bundled content;
  - discovery: dropping a new valid file into a content root makes the category appear;
  - size limit, unknown keys, duplicate category IDs across roots, the eligibility matrix.
- **Core:**
  - tables for name validation and roster operations;
  - the configuration validation matrix (§15.2);
  - tables for maximum and recommended imposters;
  - selection (§11.9) and the word bag (§12.9).
- **Modes:**
  - Classic cards with every combination of hints and category display;
  - Hidden cards are structurally identical across roles, checked over 1,000 seeds (only the word text differs);
  - alternate-word constraints.
- **Round state machine:**
  - every valid transition in §9.2;
  - every invalid phase–event pair raises `PhaseError` and changes nothing;
  - commit idempotency;
  - cancel semantics;
  - custom words: setter exclusion, validation, database match.
- **Persistence:**
  - simulated crash between the temp write and the replace: the original file stays intact;
  - corrupt-file quarantine and restore;
  - missing files fall back to defaults;
  - newer-version files stay read-only;
  - one migration-chain fixture per schema version;
  - pruning of unknown IDs.
- **App:**
  - scripted full sessions in both modes;
  - a simulated restart (a new `AppServices` on the same directory) restores roster, configuration and history;
  - the **secrecy log test**: capture logs at DEBUG over a full scripted session and assert that no secret string appears (words, word IDs, hints, alternates, player names);
  - the **disk secrecy test**: assert that no file in the data directory changes between dealing and closing a round.
- **Scenarios (M5, `tests/scenarios/`):** whole sessions through `AppServices`:
  - group limits: 3 players; 20 active players plus a 21st who sits out; a full roster of 50; the AC-02 sizes (3, 6, 10, 20) in both modes;
  - several imposters in both modes (one shared hint, one shared alternate);
  - roster churn between rounds (join, sit out, rename, remove, undo, reorder);
  - canceling, ending without results, and closing the app in every phase (a round is never resumed);
  - every mode and option, with database words and with custom words (setter in the group or outside);
  - missing hints and related words; empty and unknown category selections;
  - pools of 1 to 7 words cycling, also across restarts;
  - many restarts and data resets;
  - malformed content: every file-level failure, dropped entries, a duplicate category in a user pack;
  - malformed or newer user data;
  - what each view reveals in each phase.
- **Long sessions (M5):** a seeded random session over the bundled content, run for three seeds. Each seed plays about 300 rounds with about 50 restarts, some mid-round. After every step it checks:
  - the round rules, against an independent statement of eligibility;
  - persistence across restarts and the history window;
  - log secrecy.
- **End-to-end statistics (M5, `tests/stats/`):**
  - Balanced against Random in nine group configurations (3 × 3,000 rounds each);
  - full games through `AppServices`: role rotation, word-bag cycles, equal-word weighting, Hidden alternates and determinism.

### 16.4 GUI tests (pytest-qt, `QT_QPA_PLATFORM=offscreen`)

- **Smoke:** every screen builds and renders in both themes.
- **After hide:** no widget in the reveal screen's tree contains the previous word. The test walks `findChildren` for labels and other text holders.
- **Lockout:** a click during the 600 ms window does nothing.
- **Focus loss:** a simulated window deactivation conceals the card.
- **Results guard:** results cannot be reached during the reveal sequence, by button or by navigator call.
- **Hidden mode:** the revealed widget trees for an imposter and a regular player match property for property, except the word text.
- **Contrast:** token pairs meet WCAG AA (§14.2).
- **Keyboard and random walk (M5):**
  - A whole game is played with the keyboard alone (AC-14).
  - A seeded random walk uses any visible control in any order, answers confirmations either way, loses focus, and closes and reopens the window. After every step:
    - the window must agree with the engine phase;
    - no error dialog may appear;
    - no word, hint or alias may be visible outside a shown card, the results or the custom-word form.

  The walk found the defect recorded as D-51.
- **Native display (1.6):** `--gui-smoke-test` (§9.5) is itself tested offscreen, covering a full pass, a wrong platform, another instance, a timeout, a failed step and unsaved data. CI runs it on each OS's own display (§16.5).
- **Beyond the minimum (M4):** lobby operations (add, rename, remove and undo, keyboard reordering, drag and drop, sitting out, quick fixes), immediate saving of options, the custom-word form (no preselected setter, database matches, setter excluded, nothing kept on leave), the discussion timer on a fake clock, full games with replay and restart, closing during a round, notices, error recovery, settings resets and the content report, accessible names on every visible control, and the entry point (`--self-test`, single-instance lock). Test helpers let the event loop run after every simulated input, because Qt shows widgets added to a visible layout through a queued call.

### 16.5 Continuous integration

- **`ci.yml`** (every push and pull request):
  - **checks** (Ubuntu, Python 3.13):
    1. `ruff check` and `ruff format --check`
    2. mypy
    3. pytest, including the slow suites, offscreen
    4. `python -m imposter.content validate --strict`
    5. `python -m imposter --self-test`, from source (the packaged self-test stays in `build.yml`)
  - **tests** (D-62): the full suite on Ubuntu with Python 3.12, the declared minimum, and the suite without the slow tests, plus the self-test, on Windows and macOS with Python 3.13.

  Headless Qt needs extra system packages on the runner. Confirmed during M0: on Ubuntu 24.04 the `offscreen` platform needs `libegl1` (xkbcommon, fontconfig and libGL were already present).
- **`build.yml`** (tags and manual runs, and also pushes and pull requests that change `packaging/`, the workflow, the dependencies, the entry point or the build tools; D-54):
  1. Build with PyInstaller on Windows, macOS (arm64 and x86-64) and Linux.
  2. Check the oldest system the binaries need (§8.3) and record the bundle size.
  3. Archive the build, extract it into a fresh folder and compare the two.
  4. On the extracted copy, run `--self-test` and `--gui-smoke-test` on the native display.
  5. Upload the archives.
  6. Run the macOS arm64 build on macOS 26, and the Linux build on other distributions.
  7. For a release only, create the draft release (§8.3, D-58).

### 16.6 Manual QA and playtesting (before each release)

- Play three rounds in each mode with 3, 6 and 10 players.
- Play custom-word rounds, including a database match.
- Cancel mid-reveal; close the app mid-discussion.
- Resize, go fullscreen and switch themes during play.
- Play a full round using only the keyboard.
- Spot-check with a screen reader.
- Do a fresh install, then upgrade over a previous version that has data.
- Download each archive from the draft release, check it against `SHA256SUMS.txt`, and open it the way a player would: from Finder on macOS 14 and 15, Apple silicon and Intel, through the Gatekeeper steps in the README; from Explorer on Windows 10 and 11, through SmartScreen; and from a Linux desktop on both X11 and Wayland. CI starts the executables directly, so it never meets these first-launch checks.
- Have at least one group playtest with people who did not build the app.

---

## 17. Development milestones

Milestones are listed in dependency order. M7 can run in parallel with M2–M6 once M0 is done.

| # | Milestone | Deliverables | Exit criteria | Depends on |
|---|---|---|---|---|
| M0 | **Foundations** | `pyproject.toml` (hatchling backend, dependency groups), `uv.lock`, `src/` layout, ruff/mypy/pytest configuration, CI skeleton, README developer setup, `.gitignore` fix, architecture-test skeleton | CI is green on an empty package | — |
| M1 | **Content system** | `shared` (text, issues, errors, ids); content model, parser, validator, catalog, loader and CLI; the converter; bundled content migrated (`git mv` + convert); content fixes (dodo reference; hint-leak review); `CONTENT_GUIDE.md` | Strict validation passes on bundled content; every validation code has a fixture test | M0 |
| M2 | **Core domain** | Rules, players and roster, game configuration and its validation, RNG/clock/ID injection | Unit suites pass (§16.3 core) | M1 |
| M3 | **Imposter selection** | Weights, sampler, selection history, `tools/simulate_selection.py`, statistical suites | §11.9 suites pass; the simulation reproduces Appendix C within noise | M2 |
| M4 | **Word selection** | Word history, category policies, draws, alternates and hints | §12.9 suites pass | M1, M2 |
| M5 | **Modes and rounds** | Mode interface, Classic, Hidden, the round state machine, `GameSession`, custom words, results | A full game can be played headlessly in tests; secrecy tests S1–S4 pass | M3, M4 |
| M6 | **Persistence and app services** | JSON store, codecs, repositories, migration framework, `AppServices`, timer, logging | Headless end-to-end, restart, corruption and secrecy (S5, S6) suites pass | M5 |
| M7 | **UI foundation** | Theme tokens and QSS, fonts, navigator, widget library, main menu, settings (appearance), how to play | Visual review in both themes; pytest-qt smoke tests pass | M0 |
| M8 | **Gameplay UI** | Lobby, configuration, custom-word dialog, reveal flow with RP1–RP10, discussion (timer, re-check), results, play again, pause overlay, data resets, content report | A complete game is playable; the UI secrecy tests (§16.4) pass | M6, M7 |
| M9 | **Polish and hardening** | Animations and reduced motion, keyboard and accessibility pass, responsive checks, error dialogs and notices, performance check (NFR-4), playtest fixes | Manual QA checklist (§16.6) passes | M8 |
| M10 | **Packaging and release** | PyInstaller spec, icons, version stamping, per-OS CI builds, `--self-test`, bundled licenses, CHANGELOG, v0.1.0 tag | Release definition of done (§18.3) met | M9 |

**Critical path:** M0 → M1 → M2 → (M3 ∥ M4) → M5 → M6 → M8 → M9 → M10.

---

## 18. MVP acceptance criteria and definition of done

### 18.1 Acceptance criteria

| ID | Criterion | Verified by |
|---|---|---|
| AC-01 | The app launches and plays with networking disabled, and no code path opens a network connection. | Manual check on each OS + code review (§2.6) |
| AC-02 | A Classic round and a Hidden round each play from start to results with 3, 6, 10 and 20 participants. | App and GUI tests, manual QA |
| AC-03 | In Hidden mode, imposter and regular cards differ only in word text, over 1,000 seeded rounds and in the rendered widget tree. | Mode and GUI tests |
| AC-04 | After a card is hidden, no widget holds its text. Results are unreachable before discussion. Focus loss conceals the card. | GUI tests |
| AC-05 | A canceled round leaves imposter history unchanged. A round that reached discussion is recorded exactly once. | Core and app tests |
| AC-06 | No secret appears in logs at any level, and nothing is written to disk during an active round. | Secrecy tests (§16.3) |
| AC-07 | Bundled content passes strict validation, and every validation rule is demonstrated by a fixture. | Content tests, CI |
| AC-08 | Dropping a new valid category file into the content folder adds the category with no code change. | Loader test + manual check |
| AC-09 | Roster, configuration and histories survive a restart. A corrupt file is recovered with a notice. A crash during a write never corrupts the stored file. | Persistence and app tests |
| AC-10 | Balanced selection meets the §11.9 thresholds, and Random passes its uniformity tests. | Statistical suites |
| AC-11 | No word repeats within a category until its eligible pool is exhausted, including when filters change mid-cycle. | Word-bag property tests |
| AC-12 | Custom words work in both modes: the setter sits out, required fields are enforced, nothing is persisted, and database matches are offered. | Core, app and GUI tests |
| AC-13 | Packaged builds run on clean Windows and macOS machines without Python installed, and pass `--self-test`. | CI build job + manual check |
| AC-14 | A full game can be played with the keyboard alone, and both themes meet the contrast requirement. | Manual QA + token contrast test |
| AC-15 | A new group can start its first game within 2 minutes of first launch, without help. | Playtest observation |

### 18.2 Definition of done (every change)

- **Code quality:** typed; ruff and mypy clean; tests added or updated; coverage targets still met.
- **Documentation:** this spec is updated whenever behavior or architecture changes, and CHANGELOG gets an entry for user-visible changes.
- **Content:** content changes pass strict validation, and new quality warnings have been reviewed.
- **Secrecy:** no new logging, persistence or repr of secret-bearing data. Reviewers check this against §15.7.
- **UI changes:** work in both themes at the minimum window size, keyboard accessible, with reduced motion respected.

### 18.3 Release definition of done (v0.1.0)

- All P0 requirements are complete. Each P1 requirement is complete or explicitly deferred in CHANGELOG.
- CI builds every target OS, and each build passes `--self-test` and the GUI smoke test after being archived and extracted (§8.3). A manual first launch on a clean machine passes (§16.6).
- The tag matches the app version, and the draft release holds every archive and `SHA256SUMS.txt`.
- License texts are bundled, and About lists the versions and third-party notices.
- The fresh-install and upgrade paths have been tested.
- Content quality warnings have been reviewed: each is fixed or consciously accepted.

---

## 19. Architectural risks and trade-offs

| Risk | Likelihood / impact | Mitigation |
|---|---|---|
| Qt Widgets limits the party-game polish | Medium / medium | Token-driven styling, a few custom-painted components (card, timer ring), a time-boxed polish milestone. The thin UI keeps a QML or other frontend possible later. |
| Large PySide6 bundles, slow startup | Medium / medium | `PySide6-Essentials` only, excluded Qt modules, one-folder builds, a size budget tracked in CI, `pyside6-deploy` as fallback. |
| Mobile needs a rewrite | High (if mobile is pursued) / high | Accepted (§2.4). Mitigated by a pure core, a precise spec, portable JSON content and RNG-free golden vectors. |
| Adaptive selection is predictable in tiny groups (N = 3–4) | Medium / low | Measured and bounded (guessability ≤ 1.41 at N = 3); the Random strategy is one click away; parameters are tunable. |
| Content quality, not code, decides the fun | High / high | Validator, quality lint, `CONTENT_GUIDE.md`, playtests; a later "report this word" feature. |
| Secrecy is ultimately social | Certain / medium | The UI prevents accidents, not determined cheating. State this plainly in How to play. |
| Persisted data corrupted or concurrently written | Low / high | Atomic writes, backups, quarantine, single-instance lock. |
| Schema evolution breaks user data | Low / high | Integer schema versions, migration chains with fixtures, backups of pre-migration files, read-only handling of newer files. |
| Overengineering (plugin systems, frameworks) | Medium / medium | The "deliberately not used" list (§2.6), an explicit mode registry, and a requirement to justify every new dependency. |
| Unsigned builds alarm users (SmartScreen, Gatekeeper) | High / low–medium | Document the first-run steps; add code signing and notarization when distributing publicly (Later). |
| LGPL obligations when distributing | Low / medium | One-folder builds, bundled licenses, About notice; review before public release [ASM]. |
| Trademarks in content (the "Marvel Characters" category) | Low / medium (public release only) | Use names descriptively, with no logos or imagery. The README, the release notes and About state that the game is independent and not affiliated with or endorsed by Marvel, Disney or their rights holders. Review the category before any public distribution. |
| Python, PySide6 and PyInstaller version drift | Medium / medium | Exact pins, a lockfile, deliberate upgrades with full test and smoke runs. A Qt upgrade can raise the oldest supported system (Qt 6.12 needs macOS 14.4 and glibc 2.34): `inspect_bundle.py` fails the build until the documented minimums are updated (D-55, D-60). |

**Trade-offs this spec accepts deliberately:**

- **In-progress rounds are not resumable.** A crash loses the round, in exchange for simplicity and no secrets on disk.
- **Hand-written validators instead of a schema library.** Slightly more code, but no dependency and better messages.
- **Directional related-word lists.** Curation stays explicit, at the cost of fewer alternates for some words.
- **Rounds that reach discussion always count,** even if ended early. The rule is simple and predictable.
- **One RNG stream per session.** Reproducible by seed, but a refactor that changes the order of random calls changes the outcomes for a given seed, which is why tests assert properties rather than sequences.

---

## 20. Recommended future enhancements

Listed in rough priority order. **Groundwork** is what the MVP already does to make each item cheap.

| # | Enhancement | Size | Groundwork already in place |
|---|---|---|---|
| 1 | Voting and elimination: an in-app vote, a tally, and a last-chance word guess for a caught Classic imposter | M | Centralized state machine; insert a `VOTING` phase |
| 2 | Saved configuration presets | S | Serializable, self-contained `GameConfig` |
| 3 | Player statistics: imposter rate, wins, streaks | M | Stable IDs and round records. Needs an append-only round log separate from the 20-round window, and voting for outcomes |
| 4 | User word packs with import and export, including validation previews | M | Multiple content roots, source tags, validator usable as a library, `packs/` folder |
| 5 | In-app category and word editor | L | Parse/validate API, normalization, catalog lookups |
| 6 | Configurable hint difficulty | S–M | Schema versioning (hints become objects in v2) |
| 7 | Localization: UI translations, then language packs | M | `tr()` everywhere, issue codes, content `language` field |
| 8 | Custom themes | S | Design tokens; theme files that override tokens |
| 9 | Sounds and haptics | S | Event points in the round lifecycle; adds QtMultimedia |
| 10 | Rule variants: imposters know each other, a different alternate per imposter, surprise rounds with no imposter, press-and-hold reveal, tag filters | S each | Declarative mode options, per-player cards, tags already loaded |
| 11 | TV / presenter mode: a large public discussion screen | S | Discussion view is already separate from private views |
| 12 | Mobile version | L | Pure core, spec, portable JSON, golden vectors (§2.4) |

---

## Appendix A — Decision log

| ID | Decision | Main alternative(s) | Rationale | § |
|---|---|---|---|---|
| D-01 | Python + PySide6 for the desktop MVP | Kivy, Flet, web stack | Matches team preference; mature; best balance of speed and polish on desktop | 2 |
| D-02 | Depend on `PySide6-Essentials` only | `PySide6` meta-package | Much smaller builds | 2.1 |
| D-03 | Qt Widgets, not QML | Qt Quick / QML | One language and simpler tests; QML's mobile advantage is moot for PySide6 | 2.3 |
| D-04 | Mobile via a future port, not shared runtime code | Choosing a mobile-capable stack now | Mobile is not an MVP goal; portability comes from the spec, data and golden vectors | 2.4 |
| D-05 | Standard library only outside `ui` | pydantic, jsonschema, platformdirs | Small schemas; fewer dependencies; better error messages | 2.6 |
| D-06 | Four layers with enforced import rules | Unstructured modules; MVVM framework | Testable core, swappable UI, no framework weight | 6 |
| D-07 | Content schema v1 envelope; `related` replaces `similarWords`; per-entry `category` dropped; converter tool | Keep v0 and infer metadata | Required metadata and versioning; a single source of truth for category | 10.1–10.2 |
| D-08 | Move bundled content to `src/imposter/data/categories/` | Keep `/categories` | `importlib.resources` works the same in development, tests and frozen builds | 8 |
| D-09 | Related words are same-category, forward-only references | Cross-category or symmetric relations | Keeps the displayed category consistent in Hidden mode; explicit curation | 10.1 |
| D-10 | Validator distinguishes integrity from quality; strict mode in CI | One severity level | Catches real defects (e.g. the dodo reference) without false-positive build failures | 10.3 |
| D-11 | Unknown keys warn at runtime and fail in strict mode; optional fields need no schema bump | Rejecting unknown keys at runtime | Forward compatibility without hiding typos in CI | 10.1 |
| D-12 | Three versioned user-data files; atomic writes; migrations; backups | One file; SQLite | Smaller blast radius; independent resets; readability | 10.4–10.8 |
| D-13 | "Sitting out" toggle instead of delete and re-add | Deleting players | Keeps identity and history for players who leave and return | 3.1 |
| D-14 | 3–20 active players, 50 in the roster, names ≤ 20 characters | User-configurable limits | Structural minimum; practical maximum for pass-and-play | 15.1 |
| D-15 | Imposters a strict minority, k ≤ ⌊(N−1)/2⌋, plus a non-binding recommendation | Fixed caps | Preserves the "majority word" logic without needless restrictions | 13.2 |
| D-16 | Share-scaled additive recency penalty with a floor; newcomers get the mean weight; Balanced 0.5 / 0.6 / 0.15 | Unscaled penalty; expected-share ("excess") model; Strong preset | Best measured balance of repeat reduction and unpredictability | 11, C |
| D-17 | Commit imposter history at closure if discussion was reached; word exposure at close or cancel; no disk writes during rounds | Commit at deal time or only at results | Fair handling of canceled rounds; no secrets on disk | 9.3 |
| D-18 | Per-category used lists with pool-scoped resets and a 3-word carry-over | A literal shuffled list | Robust to filter and content changes; no immediate repeats across cycles | 12 |
| D-19 | Default weighting equal-category; equal-word is proportional to eligible size | Equal-word by default | Matches "random category each round" intuition; both weightings are well-defined | 12.3 |
| D-20 | Alternates not difficulty-filtered; unused alternates preferred; alternates consumed | Filtering alternates by difficulty | Avoids silently shrinking or emptying alternate sets | 12.5 |
| D-21 | One hint per round, shared by all imposters; hints off by default | Different hints per imposter; hints on by default | Simplicity and fairness; matches the classic rules (open decision E-4) | 12.6, 13.3 |
| D-22 | Starting player uniform and independent of roles; no option | "Imposter never starts" | Any bias leaks role information | 13.2 |
| D-23 | Role-free cards in Hidden mode; neutral fixed-slot cards everywhere | Styled imposter cards | Identical presentation by construction; no across-the-table tells | 13.1, 14.6 |
| D-24 | The custom-word setter sits out, chosen explicitly | Setter plays but can't be imposter | Keeps deduction standard; avoids broken rounds | 13.5 |
| D-25 | A single "show category" option for all cards | Per-role category visibility | Simple and consistent across modes | 13.2 |
| D-26 | In-progress rounds are neither persisted nor resumable | Persisting round state | Secrecy and simplicity | 9.3 |
| D-27 | Guarded card re-check during discussion (P1) | No re-check | A common need; reuses the reveal component | 9.2 |
| D-28 | No secrets and no player names in logs; the seed is never logged | Redaction filters | Simpler and testable | 15.7–15.8 |
| D-29 | PyInstaller one-folder builds per OS in CI, smoke-tested with `--self-test` | One-file builds; Nuitka | Mature tooling, LGPL-friendly, faster startup | 8.3 |
| D-30 | `tr()` for UI strings; core returns issue codes | Hard-coded English | Localization later without refactoring the core | 6.2, 14.8 |
| D-31 | Data directory resolved via `QStandardPaths` in the composition root; `--data-dir` override | platformdirs | No extra dependency; the core stays Qt-free | 10.4 |
| D-32 | Constant internal app ID (`ImposterGame`) for data paths, independent of the display title | Deriving paths from the title | Renaming the game never strands user data | 10.4 |
| D-33 | Configuration validation in `core/validation.py` and custom words in `core/custom.py` (`round.py` re-exports `CustomWordSpec`) | Validation inside `config.py`; `CustomWordSpec` defined in `round.py` | Validation needs the mode registry, which imports `config.py`; the split avoids an import cycle and keeps `round.py` a pure state machine | 6 |
| D-34 | Mode result details are returned by `deal` (`Deal.details`) | A `result_details(round)` method | Everything about a round is fixed at deal time (§9.4); modes never see a `Round` | 13.1 |
| D-35 | Adding a player while 20 are active adds them sitting out (P08) | Refusing the add | The typed name is never lost; mirrors the sitting-out model (D-13) | 15.1 |
| D-36 | Undo the last 10 removals; refuse if the name was retaken | Unlimited undo; renaming on undo | Bounded memory; names stay unique without silent renames | 15.1 |
| D-37 | Load user packs from `<data>/packs` in the MVP (loading only, no editor) | Defer packs to Later | The loader already takes several roots (FR-K5) and the implementation brief asks for user-created category content; no new UI is needed | 10.4 |
| D-38 | Refresh `.bak` only from a known-good file | Back up whatever is on disk | A repaired or migrated file never overwrites the last good copy | 10.8 |
| D-39 | Skip reconciliation when no content loaded | Always prune | A broken installation must not wipe the configuration or the word history | 9.5 |
| D-40 | Settings repair field by field; a wrong-typed roster or history container marks the file damaged | Always repair, or always quarantine | Settings have defaults for everything; players and histories are better restored from the backup than emptied | 10.8 |
| D-41 | Preferences changed during a round are saved when it closes | Save immediately | Keeps the rule "no file changes during a round" (S6) absolute and testable | 9.3 |
| D-42 | Confirmation and error dialogs go through handlers injected into the main window | Patching `QMessageBox` in tests | Deterministic GUI tests with no modal event loops; production uses ordinary message boxes | 16.4 |
| D-43 | The pause overlay is a translucent child widget of the window, not a dialog | A modal dialog | Stays inside the window, covers the card area, and needs no window-manager focus changes (which would count as focus loss, RP5) | 13 |
| D-44 | Text labels on every control; the tick and chevron glyphs are generated SVG in palette colors; no icon set in the MVP | Bundling a licensed SVG icon set now | Labels are clearer for a party game and already meet the accessibility rules; generated glyphs always match the theme. Resolution: add a small line-icon set in M9/M10 (deviation from §14.2) | 14.2 |
| D-45 | Integer settings use a −/value/+ stepper | `QSpinBox` | Large targets, explicit disabled bounds, and no tiny arrow sub-controls (their QSS styling is unreliable across platform styles) | 13.4 |
| D-46 | One-click fixes also for G04 (no difficulty) and G08 (no category) | Only G03 | The two other blocked setups that are one click from valid; nothing changes without the click | 15.2 |
| D-47 | The reveal lockout uses a precise timer | A default (coarse) timer | Coarse timers may fire up to 5 % early, which would shorten the 600 ms guarantee (RP2) | 14.6 |
| D-48 | Buttons act on Enter or Return on key release and ignore auto-repeat | Default-button behavior | Plain buttons in a main window ignore Enter; acting on release with no repeat keeps RP3 for every button | 14.6 |
| D-49 | Shutting the window down is final: afterwards it ignores focus loss and Esc | Letting screens react | Found by the GUI tests: a closing window deactivates after the round is closed, and phase-checked services would reject the late call | 9.5 |
| D-50 | The single-instance lock never goes stale while its process lives | Qt's default 30 s stale time | With the default, a second instance could start after half a minute | 9.5 |
| D-51 | Action toasts (Undo) are withdrawn when the screen changes. Undo works only between rounds, and a refused undo says why | Keeping the toast on every screen | Found by the GUI random walk: Undo clicked during a round raised a phase error (roster changes need an idle session, §9.6), and the reason for a refused undo was hidden at once. An action belongs to the screen that offered it | 14.1 |
| D-52 | Custom hints that share a word stem with the secret word get warning W12; only a hint containing the whole word is an error (W07) | Blocking such hints; no check | Same rule as the content lint H04, which found eight such leaks in the bundled content. The setter may know better (a pun, a deliberate giveaway for beginners), so it warns rather than blocks | 13.5, 15.9 |
| D-53 | Atomic renames are retried after `PermissionError` up to 4 times (50–200 ms apart, ≤ 0.5 s), on Windows only | No retry (the save waits for the next one, U09); retrying on every OS | Virus scanners, indexers and sync tools briefly hold files on Windows. Elsewhere the error lasts (e.g. a read-only folder), and retrying would only delay the notice | 10.8 |
| D-54 | Builds leave out Qt's translations and strip Linux binaries; `build.yml` also runs when the packaging or dependencies change | Shipping translations; building only on tags | No translator is installed, and both changes bring the Linux build from 165 MB to 145 MB (budget 150 MB). Path-filtered runs catch a broken build before the release tag | 8.3, 16.5 |
| D-55 | macOS: separate arm64 and x86-64 builds, each declaring `LSMinimumSystemVersion` 14.4, the deployment target of Qt 6.12's frameworks. `inspect_bundle.py` checks every binary against it. The PySide6 binding modules declare macOS 26.0 but are allowed. They import nothing that macOS 14.4 lacks (`docs/AUDIT.md`, R-2), and CI runs them on macOS 15 | One universal2 build; Apple silicon only (spec 1.5); a minimum below 14.4; Qt 6.11, whose frameworks need macOS 13; a minimum of 15.0, the oldest macOS GitHub can test | 1.5 listed only arm64, for scope, not for a technical reason. Qt sets the true minimum: the frameworks say 14.4 (measured in the PyPI wheels; 6.11.3 says 13.0), and the PySide6 wheels are tagged for macOS 14. The binding modules' 26.0 is the build machine's SDK default, not a real need: dyld doesn't enforce it, and their imports exist on far older systems. GitHub retired its macOS 14 runners, so 14.x gets a manual check before each release (§16.6) rather than a higher minimum that would turn away supported Macs. Downgrading Qt would need an API review and a full test run for one older macOS | 8.3 |
| D-56 | A content file that fails to load keeps its category selected and its word history ("unavailable"). Only a category with no file left, or a file that loads without it, is pruned (K03) | Pruning on any load failure, as before | A typo in a pack must not erase the group's selection and history. Fixing the file brings everything back. The configuration editor already keeps IDs it doesn't know | 9.5, 10.9, 15.9 |
| D-57 | If Qt reports an empty or relative data location, use the system's usual folder (`%APPDATA%`, `~/Library/Application Support`, `$XDG_DATA_HOME` or `~/.local/share`), or the temp folder if there is no home folder | The working folder, as before (by accident); refusing to start | Data must not depend on where the app was started from. The fallback matches what Qt returns normally | 10.4 |
| D-58 | A release is a draft GitHub Release made by CI after every build and test passes, with `SHA256SUMS.txt` and notes generated from the README and the changelog; a person publishes it | Publishing automatically; hand-written notes; a separate release workflow | Every asset is tested before anyone can download it, and nothing ships without approval. Generated notes repeat no text by hand | 8.3 |
| D-59 | If a migration's pre-migration copy can't be kept, the file is not written. The session uses the migrated data read-only (U11), and the next start tries again | Migrating without the copy, as before | The copy is the only way back from a faulty migration. Waiting costs one session's changes to that file | 10.8 |
| D-60 | Linux: x64 only, with glibc 2.35 (Ubuntu 22.04) as the baseline. Builds run on Ubuntu 22.04 and are checked against it; ARM64 is deferred | Building on an older glibc; an ARM64 build now | PySide6 6.12's wheels need glibc 2.34 on x64 and 2.39 on ARM64, so older distributions (Ubuntu 20.04, Debian 11) can't be supported. The libraries PyInstaller copies from the build machine (such as `libgcc_s`) need its glibc, so the floor is 2.35, not 2.34. 22.04 is the oldest tested system, and the build checks for drift | 8.3 |
| D-61 | `--gui-smoke-test`: the app plays a scripted round in its real window, on the system's own display | External UI automation (AppleScript, UI Automation, xdotool); offscreen checks only | The offscreen platform never loads the Cocoa, Windows, xcb or Wayland plugin, so it can't show that a build starts on a real display. One script in the app runs the same way on every OS and needs no extra tools | 9.5, 16.5 |
| D-62 | Test the declared minimum Python (3.12) in CI, and keep `requires-python >= 3.12` | Raising the minimum to 3.13 | A declared minimum must be tested. Supporting 3.12 costs one CI job | 16.5 |
| D-63 | Linux builds leave out Qt's GTK 3 platform theme and the embedded-device platform plugins. The spec file wraps PyInstaller's plugin collector, so their libraries are never collected | Bundling every plugin (PyInstaller's default) | The GTK theme brought the build machine's GTK, Pango and Cairo, which can clash with a newer desktop's GTK modules. The app draws its own theme, and Qt's built-in GNOME theme still follows the system's dark mode through the desktop portal. EGLFS, LinuxFB and VNC serve devices without a desktop. Leaving them out took the CI build from 197 native libraries and 143 MB to 136 and 118 MB | 8.3 |
| D-64 | Redesign: a ground color per phase, two-pane setup and discussion screens, Gabarito, bottle green and pink instead of violet | Polishing the centered single column; keeping Nunito and violet | Private and public moments looked alike, and half of a desktop window was empty. A ground color can be read from across the table | 14.2, 14.4 |

---

## Appendix B — Content audit (2026-12-15)

Method: a read-only audit script run over `categories/*.json`. It is not part of the repository.

| File | Entries | Easy / Medium / Hard | Hints per entry | Related per entry | Hidden-eligible |
|---|---|---|---|---|---|
| `animals.json` | 152 | 91 / 41 / 20 | 3 | 2–3 | 152 |
| `food.json` | 150 | 98 / 37 / 15 | 3 | 2–3 | 150 |
| `objects.json` | 150 | 98 / 37 / 15 | 3 | 2–3 | 150 |
| `marvel.json` | 150 | 90 / 40 / 20 | 3 | 2–3 | 150 |

**Clean:**

- No duplicate IDs, and no duplicate words after normalization.
- No self-references, cross-category references or whitespace problems.
- All IDs follow `<category>_<snake_case>`.
- All text is ASCII. 10 words contain punctuation (*Spider-Man*, *Ms. Marvel*, *X-23*, …), which `match_key` handles.
- The longest word is 18 characters (*Kang the Conqueror*); the longest hint is 19.

**Integrity error (blocks strict validation):**

- `animals_dodo_bird` references `animals_pigeon`, which does not exist. It was introduced by the most recent hand edit. Fix per §10.2.

**Hint leaks (H04, warnings; recommended fixes):**

| Entry | Hint |
|---|---|
| `food_sweet_potato` | "Sweet" |
| `food_ice_cream` | "Creamy" |
| `objects_bed` | "Bedroom" |
| `objects_magnifying_glass` | "Glass" |
| `objects_paper_shredder` | "Paper" |
| `animals_grasshopper` | "Grass" |
| `animals_sea_urchin` | "Seafloor" |
| `animals_sea_cucumber` | "Seafloor" |

The audit script found the first five (it only compared word tokens of 4+ characters). The
validator's precise H04 rule (§10.3: 3+ character tokens, prefix in either direction) also
reports the last three, which are genuine leaks. Status after M1: the dodo reference is fixed
(E-1); the eight leaks and the other quality findings are listed for review in
`docs/CONTENT_GUIDE.md`. Status after the post-MVP audit: the eight leaks are fixed (strict
validation reports no warnings); the quality info below is still open for review.

**Quality info, for review (does not block):**

- **Identical hint sets (H07):** octopus/cuttlefish, watermelon/cantaloupe, cherry/apricot, steak/salmon, calamari/escargot, rhino/juggernaut (Marvel), microwave/oven, shovel/rake, stapler/hole punch, thermometer/barometer.
- **Related pairs sharing a name token (R07; 28 directed edges):** e.g. Potato ↔ Sweet Potato, Butter ↔ Peanut Butter, Hulk ↔ She-Hulk / Red Hulk, Grizzly Bear ↔ Polar Bear, Computer Keyboard ↔ Computer Mouse, Black Bolt → Black Panther. These may be too revealing, or too confusing, in Hidden mode.
- **Non-reciprocal relations (R08):** 385 of 1,668 edges. Acceptable, since relations are directional by design.
- **Never-referenced entries:** 16 (e.g. `animals_turtle`, `food_banana`, `marvel_okoye`). Fine.
- **Hints equal to another entry's word:** 3 (cereal → "Bowl", computer mouse → "Desk", scythe → "Blade"). Harmless.
- **`animals_dodo_bird`:** its hints ("Old", "Movie", "Dumb") are weak compared with the rest of the set and deserve a content pass.

---

## Appendix C — Selection simulation: methodology and results

**Method:**

- A throwaway simulation, not part of the repository; M3 adds `tools/simulate_selection.py` to reproduce it.
- A stable group of N players and k imposters per round.
- 1,500 rounds × 4 seeds per configuration, a 20-round window, and canonical-order successive sampling.
- Sampling noise is about ±0.03.

**Metrics:**

| Metric | Definition | Reference |
|---|---|---|
| Repeat ratio | P(imposter again in round t+1, given imposter in round t) ÷ (k/N) | Random = 1.0; lower means fewer repeats |
| Guessability | Fraction of imposters correctly named by guessing the k highest-weight players (ties broken randomly) ÷ (k/N) | Random = 1.0; lower is less predictable |
| Spread | Mean, over 20-round windows, of the standard deviation of per-player imposter counts | Lower means more even |

**Balanced** (share-scaled; P = 0.50, d = 0.60, w_min = 0.15) against **Random**:

| N | k | Repeat ratio | Guessability | Spread: Balanced / Random |
|---|---|---|---|---|
| 3 | 1 | 0.55 | 1.41 | 1.15 / 1.87 |
| 4 | 1 | 0.52 | 1.32 | 1.26 / 1.81 |
| 5 | 1 | 0.50 | 1.30 | 1.30 / 1.71 |
| 6 | 1 | 0.54 | 1.18 | 1.32 / 1.65 |
| 8 | 1 | 0.48 | 1.24 | 1.21 / 1.42 |
| 10 | 1 | 0.48 | 1.17 | 1.15 / 1.30 |
| 20 | 1 | 0.48 | 0.92* | 0.92 / 0.97 |
| 5 | 2 | 0.74 | 1.26 | 1.44 / 2.05 |
| 8 | 2 | 0.62 | 1.27 | 1.44 / 1.89 |
| 10 | 2 | 0.59 | 1.24 | 1.39 / 1.73 |
| 7 | 3 | 0.79 | 1.20 | 1.51 / 2.08 |
| 20 | 3 | 0.59 | 1.21 | 1.33 / 1.56 |

\* At N = 20 most players share the maximum weight, so the top-weight guess is effectively random.

**Variants compared** at a typical case (N = 5, k = 1) and a high-density case (N = 7, k = 3):

| Variant | Repeat (5,1) | Guess (5,1) | Repeat (7,3) | Guess (7,3) |
|---|---|---|---|---|
| Random | 0.99 | 1.01 | 1.00 | 1.00 |
| Unscaled penalty (0.6 / 0.6 / 0.10) | 0.38 | 1.40 | 0.48 | **1.49** (alternation) |
| Light, scaled (0.4 / 0.5 / 0.20) | 0.61 | 1.19 | 0.84 | 1.14 |
| **Balanced, scaled (0.5 / 0.6 / 0.15)** | **0.50** | **1.30** | **0.79** | **1.20** |
| Strong, scaled (0.7 / 0.7 / 0.10) | 0.27 | 1.57 | 0.59 | 1.42 |
| Expected-share "excess" model (0.6 / 0.7, weights clamped to 0.1–2) | 0.55 | 1.30 | 0.77 | 1.23 |

The excess model performs about the same as Balanced but adds a parameter and is harder to explain, so it was rejected. At N = 3 the Strong preset has a guessability of 1.80.

**Newcomer odds** of being picked in their first round (k = 1), relative to uniform, *without* the newcomer rule:

| Preset | N = 4 | N = 6 | N = 10 |
|---|---|---|---|
| Balanced | 1.45× | 1.26× | 1.14× |
| Strong | 2.13× | 1.61× | 1.30× |

*With* the newcomer rule (§11.3), the ratio is exactly 1.00× by construction.

**Droughts:** no tested variant materially shortens long gaps between a player's imposter turns at large N. For example, the 95th-percentile gap at N = 10 is about 2.6× the mean gap, against 2.9× under Random. Eliminating droughts would require predictability, which is why it is a non-goal (§11.1).

---

## Appendix D — Glossary

| Term | Meaning |
|---|---|
| **Roster** | All saved players, in seating order |
| **Active / sitting out** | Whether a roster player takes part in upcoming rounds |
| **Participant** | An active player dealt a card in a round (excludes the custom-word setter) |
| **Seating order** | Roster order; used for the reveal sequence and the discussion order |
| **Round** | One deal → reveal → discussion → results cycle |
| **Handoff** | The screen naming who should take the device next |
| **Card** | What a player privately sees (`PlayerCard`) |
| **Secret word** | The word regular players receive |
| **Alternate word** | The related word Hidden-mode imposters receive |
| **Hint** | An indirect clue for Classic imposters (optional) |
| **Setter** | The person who entered a custom word; sits out the round |
| **Eligible pool (E_c)** | Words in category c that pass the filters and the mode's rule |
| **Bag / used list** | Per-category record of exposed words for repetition prevention |
| **Cycle** | A pass through a pool, ending in a pool-scoped reset |
| **Exposure** | A word some player may have seen (secret, alternate, or matched custom word) |
| **Selection window** | The last 20 committed rounds used for imposter weights |
| **Commit** | Recording a finished round into the histories (§9.3) |
| **Issue** | A validation finding with a code, severity, parameters and location |
| **Strict mode** | Validator mode in which integrity warnings become errors (CI) |

---

## Appendix E — Open decisions (with defaults)

Implementation can proceed on these defaults. Confirm or override them before the milestone named in each row.

| # | Decision | Default in this spec | Needed by |
|---|---|---|---|
| E-1 | How to fix the dodo reference | **Resolved (M1):** replaced `animals_pigeon` with `animals_ostrich` | M1 |
| E-2 | Move content into the package, or keep `/categories` | **Resolved (M1):** moved into the package (D-08) | M1 |
| E-3 | Primary target operating systems | **Resolved (1.6):** Windows x64, macOS 14.4+ on Apple silicon and Intel, and Linux x64 with glibc 2.35+. Each is built and tested in CI (§8.3, D-55, D-60) | M10 |
| E-4 | Default for Classic hints | Off | M8 |
| E-5 | Visual identity: typeface and accent color | **Resolved (1.7, replaces M4's choice):** Gabarito with Nunito as the fallback (both bundled, OFL), bottle green and pink, and a ground color per phase (§14.2, D-64) | M7 |
| E-6 | Final product name | "Imposter Game" (display only; the data directory uses a constant ID, D-32) | M10 |
| E-7 | Exact Python and PySide6 versions | **Resolved (M0):** Python 3.13 (`.python-version`; `requires-python >= 3.12`, tested in CI, D-62), `PySide6-Essentials==6.12.1`, PyInstaller ≥ 6.22 | M0 |
| E-8 | Category descriptions for the v1 envelope | Written by the content owner (optional field) | M1 |

---

## Appendix F — Document change log

| Version | Date | Change |
|---|---|---|
| 1.0 | 2026-12-15 | Initial planning baseline. |
| 1.1 | 2026-12-15 | Implementation of M1–M2. Content: F11 and F12, precise E04, H04 and R05 rules (§10.3), hint-leak table (Appendix B); E-1, E-2 and E-7 resolved; `libegl1` noted for headless Linux (§16.5). Core: module split and result details (D-33, D-34), roster rules (D-35, D-36), core issue codes (§15.9). §15.2 now lists C03 as informational, as §10.3 already did. |
| 1.2 | 2026-12-15 | Implementation of M3: persistence and app modules (§6), user packs (§10.4, D-37), backup and damage rules (§10.8, D-38, D-40), reconciliation guard (D-39), deferred preference saves (D-41), additional `AppServices` operations (§9.6), U and K codes (§15.9). An empty catalog reports C02 (§15.4). |
| 1.3 | 2026-12-15 | Implementation of M4 (GUI): UI module layout (§8.1), decisions D-42 to D-50, icon deviation (§14.2, D-44), quick fixes for G04 and G08 (§15.2, D-46), extended GUI test scope (§16.4), E-5 resolved. |
| 1.4 | 2026-12-15 | Implementation of M5 (integration and verification): scenario, long-session, statistics, keyboard and random-walk suites (§16.3, §16.4); `ci.yml` also runs the self-test (§16.5); D-51. |
| 1.5 | 2026-12-15 | Post-MVP audit (`docs/AUDIT.md`). Packaging (§8.3): translations excluded, Linux binaries stripped, license folder. Lobby layout (§13.2). W12 (§15.9). The hint-leak status in Appendix B. `build.yml` triggers (§16.5). D-52 to D-54. |
| 1.6 | 2026-12-16 | Release hardening (`docs/AUDIT.md`, Follow-up). Platforms and oldest systems, build checks, archive verification and draft releases (§8.3). `--gui-smoke-test` (§9.5, §16.4–16.5). The data-folder fallback (§10.4). Migration without a kept copy (§10.8, U11). Unavailable content keeps its selection and history (§9.5, §10.9, K03). CI tests Python 3.12, Windows and macOS (§16.5). Release QA (§16.6, §18.3). Trademark notice (§19). E-3 resolved (NFR-6, §5.1). D-55 to D-63. |
| 1.7 | 2026-12-16 | UI redesign (§14.2, §14.4, §14.5): D-64, E-5 revised. |
