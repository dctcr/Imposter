# Changelog

User-visible changes, newest first (spec §18.2). The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]: 0.1.0 (MVP)

### Added

- **Rounds:** pass-and-play rounds for 3–20 players on one device, in two modes, with one or more imposters:
  - **Classic:** imposters get no word, with an optional hint they share.
  - **Hidden:** imposters get a related word.
- **Fair selection:**
  - Balanced imposter selection over the last 20 rounds; Random is also available.
  - No word repeats in a category until its eligible words are used up.
  - Categories, difficulty filters, and equal-category or equal-word weighting can be chosen.
- **Custom words:** set by a player, who then sits out, or by someone outside the game. They can use a category label and the database's hint and alternate when the word matches.
- **Private reveal:**
  - each player confirms who they are before their card shows;
  - a 600 ms lockout stops double taps;
  - the card hides when the window loses focus;
  - a pause overlay (Esc);
  - players can re-check their card during the discussion.
- **Discussion:** an optional timer (30 s to 15 min) and a random starting player.
- **Results:** shown after a confirmation, with Play again.
- **Players:** a roster of up to 50 players (20 playing) with rename, reorder, sit out, avatar colors, and undo for the last 10 removals.
- **Saved data:** settings, players and history are saved automatically. Saves are atomic and backed up. Damaged, invalid or newer files are recovered or left untouched, with a notice.
- **Content:**
  - 602 bundled words in 4 categories;
  - user content packs in the data folder's `packs/`;
  - a content report in Settings;
  - the `imposter-content validate|stats` command.
- **Appearance and access:** light and dark themes that can follow the system, reduced motion, fullscreen (F11), full keyboard operation, and the bundled Nunito font.
- **Command line:** `--data-dir`, `--debug`, `--seed`, `--self-test` and `--version`. A second instance is refused.
- **Builds:** one-folder app builds for Windows (x64), macOS (Apple silicon) and Linux (x64), each with the license texts in `licenses/`. Install, update and uninstall steps are in the README.
- **Custom words:** a warning (W12) when the hint shares part of the secret word, e.g. "Grass" for *Grasshopper*. The round can still start.

### Changed

- **Lobby:** the player count sits beside the title, and Start round and Custom word… share one row. At the smallest window size four players are now visible instead of two.
- **Settings:** "Open data folder" comes first in the Data section, and the red "Reset everything" comes last.

### Fixed

- **Hints:** eight bundled hints no longer give the word away. For example, *Grasshopper* had "Grass", *Magnifying Glass* had "Glass", and *Bed* had "Bedroom".
- **Saving on Windows:** a save no longer fails when a virus scanner or indexer briefly holds the file. The save is retried for up to half a second.
- **Upgrades:** a second upgrade from the same data version keeps the earlier backup copy instead of overwriting it.
- **Lobby:** in an empty lobby the summary card no longer stretches to fill the window.

### Not yet in this version

- An app icon, and a line-icon set: controls use text labels for now (D-44).
- Code signing and notarization: first-run warnings are expected (see the README).
- Manual QA and group playtesting (spec §16.6), and a content review of the remaining quality findings.

Every P1 requirement of spec §3 is implemented; none is deferred.
