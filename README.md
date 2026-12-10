<img src="assets/icon.svg" width="64" height="64" alt="">

# Smart Bookstore

AI-enabled multimodal smart bookstore. A local Python desktop app (MVC) with
face and voice login, image search, a local RAG chat assistant, and JSON file
storage. No cloud services.

## Setup

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```sh
uv sync              # create .venv and install dev tools (pytest, ruff)
uv run pytest        # run tests
uv run ruff check .  # lint
uv run ruff format . # format
```

Without uv: `python -m venv .venv && source .venv/bin/activate && pip install -e . pytest ruff`.

### Load demo data

`data/` is not committed, so a new checkout has no books. This loads 300 books, demo
accounts, orders, reviews and views:

```sh
uv sync --extra image                  # Pillow, for the placeholder covers
uv run python -m smart_bookstore.seed  # add --reset to write the demo data again
```

The first run also downloads the book covers, which takes several minutes. Offline, it
draws placeholder covers instead, and a later run downloads the real ones. The app itself
needs no network.

A second run changes nothing, and real accounts and biometric files are never changed.
The demo accounts have no face or voice, so nobody can sign in as them. Use `--data-dir PATH`
to seed another folder and `--no-covers` to skip the images.

Covers come from Open Library's
[bulk cover files](https://openlibrary.org/dev/docs/api/covers) on archive.org. They are
under copyright, so keep them in `data/` and never commit them.

## Run the app

```sh
uv run python -m smart_bookstore            # desktop window: login + home
uv run python -m smart_bookstore.auth.app   # standalone auth-only demo window
```

Face and voice login need the model and device extras:

```sh
uv sync --extra face --extra voice          # face recognition + voice (mic capture)
```

The window opens without the extras, but the biometric capture steps block until
they are installed. On macOS the `sounddevice` wheel bundles PortAudio; Linux may
need `libportaudio2` from the system package manager. Camera access is a one-time
grant to the terminal running the app (see `src/smart_bookstore/auth/controller.py`).

## Badges

Members and VIP customers earn badges from the **Badges** tab. To take one away for a test
or a demo (the app awards it again if the rule is still met):

```sh
uv run python -m smart_bookstore.badges.admin <username> <badge>   # for example: ada fresh-ink
```

## Set up local image search

Install the image extra with `uv sync --extra image`. Include `--extra face --extra
voice` in the same command if you also use biometric login.

Save the official [ViT-B-32 OpenCLIP checkpoint](https://huggingface.co/laion/CLIP-ViT-B-32-laion2B-s34B-b79K/blob/1a25a44/open_clip_model.safetensors)
to `data/models/open_clip_model.safetensors`. The app loads this file on demand and
can run image search offline.

Use `cover_path` in `data/books.json` to index a cover. To index an internal figure,
add its record to the `data/image_index.json` array. Paths are relative to `data/`.

```json
[
  {"image_id": 1, "book_id": 101, "image_path": "figures/101-1.png", "kind": "figure"}
]
```

Choose a picture in Browse and select **Search**. Image search ranks up to ten
books by their closest cover or figure and applies any keywords and filters.

## Layout

| Path | Contents | Owner |
|---|---|---|
| `src/smart_bookstore/auth` | S1 Biometric auth and user management | Rasul |
| `src/smart_bookstore/catalog` | S2 Catalog search and recommendation | Thierno |
| `src/smart_bookstore/transactions` | S3 Transactions, deposits, finance | Dair |
| `src/smart_bookstore/moderation` | S4 Moderation and reviews | Bryant |
| `src/smart_bookstore/rag_inventory` | S5 RAG assistant and inventory | Rosina |
| `src/smart_bookstore/storage` | Shared JsonStore | all |
| `tests/` | Tests, one folder per package | all |
| `data/` | Local JSON data (not committed) | |
| `docs/design/` | Design diagrams and report notes | |

Each subsystem talks to another only through that subsystem's controller or
repository. See `AGENTS.md` for the class and method contract.

## Before you start coding

Check the open issues labeled
[`decision`](https://github.com/rasulmohammad/Smart_Bookstore/issues?q=is%3Aopen+label%3Adecision).
They block implementation: conflicting requirements (#4), stack choices (#5),
data file schemas (#6), and the creative feature (#7).

Add runtime libraries to `pyproject.toml` only when your subsystem needs them,
after #5 is settled.
