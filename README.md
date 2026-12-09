# ders-motoru

`ders` turns a pile of source material (PDFs, spreadsheets, notes, code) into a local, offline,
gamified learning app for one topic. "Ders motoru" is Turkish for "lesson engine".

The first version was a single course app built by hand, and almost all of the effort went into things
that had nothing to do with the topic: the app itself, the asset pipeline and the checks. This project
separates the two. The engine is written once. Only the content is produced per topic, as typed JSON
that a script can reject before a person ever sees it.

| | |
|---|---|
| ![A lesson module](docs/img/course.png) | ![A source page with clickable highlights](docs/img/paper.png) |
| ![A Python exercise that runs in the browser](docs/img/code.png) | ![The dashboard](docs/img/dashboard.png) |

The screenshots show the synthetic course that the tests use. The interface, the command line messages
and the generated lessons are in Turkish. Code comments are in English.

## How it works

Three layers that stay separate:

- **Engine** (`engine/`). Runs in the browser as plain ES modules, with no build step and no
  framework. It renders 19 block types: headings, text, callouts, tables, step lists, KaTeX formulas,
  charts, source pages with clickable highlights, "find it on the page" hunts, five kinds of graded
  question (single choice, multiple choice, fill-in, matching, ordering), flashcards, sentences to say
  out loud, Python exercises that run in the browser through Pyodide, a checkpoint that unlocks the
  next module, and a final exam. Around the blocks there are XP, levels and streaks, FSRS spaced
  repetition, time tracking and a dashboard with a live study plan.
- **Pipeline** (`pipeline/`). Six stages, of which only two call a language model. The rest is
  ordinary code.

  | Stage | What it does |
  |---|---|
  | ingest | Renders PDF pages to images and extracts their text, turns spreadsheets into table JSON, copies notes and code. Sources that did not change are not processed again. |
  | outline | Proposes a course outline. Generation only starts after the outline is approved. |
  | generate | Writes each module in three passes on three model tiers. Output is validated before it is written, a failed section is retried with the errors fed back, and a hard token budget holds back requests that would exceed it. |
  | resolve | Finds where each highlight is on the page. The model never gives coordinates, only a sentence copied from the page text. Charts are drawn from the real data. |
  | verify | Checks every block against its schema, including answer keys and regex checks, runs every code solution in the same Pyodide the browser uses and stores the real output, and flags Turkish text that was typed without its letters. |
  | build | Writes the finished course in one step. If anything failed, the previous version stays. |

- **Content** (`courses/<slug>/`). One JSON file per module. Because it is data, it can be validated,
  diffed, edited by hand and regenerated in parts. Courses are never committed.

The server and the progress store (`server/`, `store/`) use only the Python standard library, and a
test enforces that. The server binds to 127.0.0.1 and refuses any other address. Progress, study time
and review state go to a local SQLite file. Nothing touches the network while studying.

## Try it

The repository ships a small synthetic course about an imaginary widget factory. You need Python 3.12,
Node.js, curl and tar.

```sh
npm ci                                       # esbuild, ts-fsrs and playwright-core, development only
scripts/fetch_vendor.sh                      # KaTeX, Pyodide and ts-fsrs into engine/vendor, checksums pinned
./ders serve --courses-dir tests/fixtures    # http://127.0.0.1:8642
```

## Make a course

```sh
./ders new mytopic --title "My topic"
uv run ./ders add mytopic paper.pdf data.xlsx notes.md
uv run ./ders gen mytopic                    # writes an outline to review
uv run ./ders gen mytopic --approve-outline  # generates the modules
uv run ./ders doctor mytopic                 # audits the course, writes nothing
uv run ./ders build mytopic
./ders serve
```

`ders gen` talks to any OpenAI-compatible endpoint set through `DERS_LLM_API_KEY` and
`DERS_LLM_BASE_URL`, with `DERS_MODEL_CHEAP`, `DERS_MODEL_BALANCED` and `DERS_MODEL_MAX` naming the
three tiers. Without them it writes a deterministic outline and stub modules. The other way is to let a
coding agent write `courses/<slug>/modules/*.json` directly. [CLAUDE.md](CLAUDE.md) has the rules for
that, and `doctor` and `build` check the result in the same way.

`ders stats` shows real study time in the terminal, and `ders review` goes through the due flashcards
in the terminal with the same scheduler as the browser. `docker compose -f docker/compose.yml up -d`
runs everything from one image, after `scripts/fetch_vendor.sh`.

## Tests

```sh
uv run pytest       # 49 tests: store, server, pipeline, generation with a mock client, review
npm test            # 28 engine unit tests
npm run test:e2e    # drives the whole learning flow in the system Chromium, 44 steps
```

`tests/fixtures/course_broken` holds ten seeded defects, and `ders doctor` has to catch all ten.

## Keeping courses out of the repository

Course content can come from material that must not be published. `courses/` and `data/` are ignored,
and `python3 scripts/check_domain_residue.py` fails if anything that would be committed contains a term
from a local denylist (`.residue-denylist`, one term per line, also ignored).

## Licence

MIT, see [LICENSE](LICENSE). KaTeX, Pyodide and ts-fsrs are downloaded by `scripts/fetch_vendor.sh` and
are not part of this repository.
