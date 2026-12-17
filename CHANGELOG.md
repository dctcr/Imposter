# Changelog

User-visible changes, newest first (spec §18.2). The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-16

The first release (MVP).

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
- **Appearance and access:** light and dark themes that can follow the system, reduced motion, fullscreen (F11), full keyboard operation, and the bundled Gabarito and Nunito fonts. The background tells the table who should look: green while one player sees a card, pink for the results.
- **About:** the licenses, and a note that the game is independent and not affiliated with or endorsed by Marvel, Disney or their rights holders.
- **Command line:** `--data-dir`, `--debug`, `--seed`, `--self-test`, `--gui-smoke-test` and `--version`. A second instance is refused.
- **Builds:** one-folder app builds for Windows (x64), macOS (Apple silicon and Intel, macOS 14.4 or later) and Linux (x64, glibc 2.35 or later), each with the license texts in `licenses/`. Install, update and uninstall steps are in the README, with system requirements, checksums and Linux troubleshooting.
- **Release checks:** each archive is unpacked and tested on its system's own display, on macOS 26 and on other Linux distributions. A draft GitHub Release collects the archives with their SHA-256 checksums.
- **Custom words:** a warning (W12) when the hint shares part of the secret word, e.g. "Grass" for *Grasshopper*. The round can still start.

### Changed

- **Lobby:** the player count sits beside the title, and Start round and Custom word… share one row. At the smallest window size four players are now visible instead of two.
- **Settings:** "Open data folder" comes first in the Data section, and the red "Reset everything" comes last.

### Fixed

- **Hints:** eight bundled hints no longer give the word away. For example, *Grasshopper* had "Grass", *Magnifying Glass* had "Glass", and *Bed* had "Bedroom".
- **Saving on Windows:** a save no longer fails when a virus scanner or indexer briefly holds the file. The save is retried for up to half a second.
- **Saving:** data that can't be written as JSON now gives the "not saved" notice, and the file on disk is kept as it was. Before, the error escaped the save.
- **Content packs:** while a pack fails to load, its category stays selected and its word history is kept, so both come back once the pack is fixed. Before, both were dropped at the next start. A pack that is deleted is still removed from the selection.
- **Data folder:** if the system reports no per-user data folder, the app uses the usual one for the system instead of a folder relative to where it was started.
- **Upgrades:** a second upgrade from the same data version keeps the earlier backup copy instead of overwriting it. If no copy can be kept at all, the upgrade now waits: the file stays as it was, and changes aren't saved that session (notice U11). Before, the file was upgraded without a copy.
- **Lobby:** in an empty lobby the summary card no longer stretches to fill the window. A long player name is cut short with "…", and the full name shows on hover, so the player list never scrolls sideways. Before, a long name could make the list scroll sideways, and at the smallest window size the scroll bar left fewer than four players fully visible.
- **Windows and macOS:** the app now draws its theme over Qt's Fusion style on every system, as designed, so sizes and spacing match the reviewed layout. Before, Windows and macOS used their own styles underneath.

### Not yet in this version

- An app icon, and a line-icon set: controls use text labels for now (D-44).
- Code signing and notarization: first-run warnings are expected (see the README).
- Linux on ARM64: there is no build yet.
- Manual QA and group playtesting (spec §16.6), and a content review of the remaining quality findings.

Every P1 requirement of spec §3 is implemented; none is deferred.
