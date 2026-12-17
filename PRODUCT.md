# Product

<!-- impeccable:product-schema 1 -->

Written from the repository (`README.md`, `docs/SPECIFICATION.md`), without an interview.
Statements marked *(inferred)* have not been confirmed by the project owner.

## Platform

web

The real target is a desktop application built with Python and PySide6 (Qt Widgets and QSS) for
Windows, macOS and Linux. The schema has no desktop value, so `web` is only the nearest one:
nothing here renders in a browser, and no HTML, CSS or JavaScript applies.

## Users

A group of 3 to 20 people in one room who share one computer. One person sets the game up; the
device then goes around the table and everyone reads the screen for a few seconds at a time.
Friends and families at a casual get-together *(inferred)*.

## Product Purpose

An offline, pass-and-play social deduction party game. Each round most players see a secret word
and the imposters don't (Classic), or see a similar word without knowing it (Hidden). The group
talks, then tries to find the imposters. Success: a first game is playable within two minutes
without reading help, and the next round takes one action.

## Positioning

- Secrecy by construction: a named identity step before every card, cards that hide when the window
  loses focus, and the same card layout and styling for every role.
- Imposter rotation that is fair without being predictable, and words that don't repeat until a
  category is used up.
- Fully offline: no accounts, telemetry or network code.

## Operating Context

Played on a laptop or desktop that is handed around or stands on a table, so people read it at arm's
length and from across the table. Light varies: living rooms by day and dim rooms in the evening.
Loop: lobby, private reveal per player, discussion, results, play again.

## Capabilities and Constraints

- Python 3.12 or newer, `PySide6-Essentials` only, Qt Widgets over the Fusion style, QSS generated
  from design tokens. Screens never hard-code colors.
- Window: 1100 × 760 by default, 720 × 540 minimum, fullscreen with F11.
- Nothing about a role may show through styling, timing or layout on a private card (RP1–RP10).
- The installed app stays at or below 150 MB.
- Open: the final product name, the app icon, the content review.

## Brand Commitments

- Working name: Imposter Game; the wordmark reads "Imposter".
- Line on the main menu: "One word. One device. Someone is bluffing."
- Copy is plain, short and friendly.
- Typeface and colors are not binding: the owner asked for a redesign.

## Evidence on Hand

602 bundled words in four categories, the rules in `how_to_play.md`, and the SIL OFL typeface
Nunito. There are no testimonials, player counts, reviews or press, and none may be invented.

## Product Principles

1. One obvious next action per screen.
2. Secrecy beats decoration.
3. Readable from across the table.
4. Forgiving: removals can be undone, and only round-ending actions ask for confirmation.

## Accessibility & Inclusion

WCAG 2.1 AA contrast in both themes, full keyboard operation with a visible focus ring, primary
targets at least 48 px high and others at least 44 px, never color alone, and a reduced-motion
setting.
