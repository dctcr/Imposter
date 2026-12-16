# Content Guide

How to write and check word categories for Imposter Game. The normative schema and the full
validation table are in the specification: [§10.1](SPECIFICATION.md#101-content-schema-v1)
(schema), [§10.3](SPECIFICATION.md#103-content-validation-rules) (validation codes). This
guide covers authoring practice.

## Where content lives

| Kind | Location | Notes |
|---|---|---|
| Bundled | `src/imposter/data/categories/*.json` | Read-only at runtime; must pass strict validation (CI). |
| User packs | `<data dir>/packs/*.json` | Loaded after bundled content and tagged `source=user`. A pack can never replace a bundled category: an ID clash skips the pack file (F06). |

Each file holds exactly one category. Only `*.json` files directly inside a folder are read,
each at most 5 MB. Adding a category means adding a file; no code changes.

## File format (schema v1)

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
    }
  ]
}
```

- **IDs** (`id` of the category and of each word) are lowercase `snake_case`, at most 64
  characters, globally unique and **permanent**. Word IDs start with `<category id>_`.
  Never reuse an ID for a different thing; history is keyed by ID. Fixing a word's spelling
  keeps its ID.
- **File name** = category ID (`animals.json` for `"id": "animals"`).
- **`word`**: what players see; aim for at most 40 characters (hard limit 100).
- **`difficulty`**: `easy`, `medium` or `hard`. Leave it out only on purpose: unrated words
  are drawn only when every difficulty level is selected.
- **`hints`**: indirect clues shown to Classic imposters when hints are on. One is chosen
  per round. A word needs at least one usable hint to be drawn with hints on.
- **`related`**: IDs of words *in the same category* that Hidden-mode imposters may receive
  instead of the secret word. Relations are one-way; list them on each side if you want
  both. A word needs at least one valid related word to be drawn in Hidden mode.
- **`aliases`**: other names for the same thing (never shown). Used to catch duplicates and
  leaking hints, and to match custom words.
- **`tags`**: lowercase `kebab-case`, reserved for future filters.
- `null` for an optional field means "absent". Unknown keys are ignored at runtime but fail
  strict validation, so typos are caught in CI.

## Checking content

```bash
uv run python -m imposter.content validate --strict            # bundled content (CI gate)
uv run python -m imposter.content validate --strict path/to/pack # a folder or single file
uv run python -m imposter.content validate --verbose           # also list one-way relations
uv run python -m imposter.content stats                        # eligible words per mode/difficulty
```

`validate` exits with status 1 when errors remain. **Strict mode** turns every integrity
warning into an error; quality findings (H04, H05, E05 warnings and all info) never fail it.

Converting a legacy (v0) file — a bare array whose entries repeat `category` and use
`similarWords`:

```bash
python tools/convert_legacy_content.py old.json --name "Display Name" --output new.json
```

## Writing good content

**Words**

- Pick things most players can describe in a few words. Mix difficulties; keep `hard` for
  words a casual group may not know.
- Avoid near-duplicates within a category (*Couch* and *Sofa*): add an alias instead.

**Hints** (Classic imposters see one)

- Indirect but fair: a hint should let an imposter bluff, not name the word. Prefer one or
  two words.
- Never include the word, an alias, or a stem of either: "Bedroom" for *Bed* or "Grass" for
  *Grasshopper* gives the word away (H04). The checker compares word tokens of 3+ letters
  where either one is a prefix of the other.
- Give each entry its own hint set. Identical sets across entries (H07) make them
  indistinguishable for imposters.

**Related words** (Hidden imposters receive one)

- Choose words a player could plausibly describe the same way: same kind of thing, similar
  setting. Too different and the imposter stands out at once; synonyms make the round
  unwinnable.
- Avoid pairs that share a name token (*Potato* / *Sweet Potato*, *Hulk* / *She-Hulk*, R07):
  they are either too revealing or too confusing.
- Two or three related words per entry works well. Reciprocal links are not required.

## Findings in the bundled content

Strict validation passes. These quality findings are known and still need a content
decision before release (spec §18.3):

| Code | Entries | Suggested action |
|---|---|---|
| H04 | None left. The post-MVP audit replaced the eight leaking hints: Sweet Potato "Sweet" → "Orange", Ice Cream "Creamy" → "Scoop", Bed "Bedroom" → "Night", Magnifying Glass "Glass" → "Lens", Paper Shredder "Paper" → "Privacy", Grasshopper "Grass" → "Meadow", Sea Urchin "Seafloor" → "Tide pool", Sea Cucumber "Seafloor" → "Ocean floor" | Done; `tests/content/test_bundled.py` keeps it at zero. |
| H07 | 10 pairs with identical hint sets (e.g. octopus/cuttlefish, microwave/oven) | Vary one side. |
| R07 | 28 related pairs sharing a name token (e.g. Potato ↔ Sweet Potato) | Review for Hidden mode. |
| E07 | Same word in two categories (e.g. *Scorpion* the animal and the Marvel character) | Fine; informational. |
| — | `animals_dodo_bird` hints ("Old", "Movie", "Dumb") are weak | Content pass. |
