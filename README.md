<img src="assets/icon.svg" width="64" height="64" alt="">

# Smart Bookstore

An AI-enabled bookstore that runs as one desktop window on your own computer. Customers sign
in with their face and voice, search 300 books by text or by picture, buy with a store
balance, write reviews, earn badges and ask a chat assistant. The Super-User manages
accounts, taboo words and inventory. Everything, including the AI models, runs offline;
data is kept in local JSON files.

Built with Python 3.12+, pywebview, OpenCV, facenet-pytorch, Resemblyzer, OpenCLIP and
Ollama. The commands below are for macOS with [Homebrew](https://brew.sh).

## One-time setup

This installs the tools, downloads the two Ollama models (about 2.3 GB) and the image
search model (about 600 MB), installs the Python packages, and loads the demo data (300
books with covers; the cover download takes several minutes). The last command asks macOS
for camera access for your terminal. Click **OK** when asked, and also allow the microphone
the first time you record your voice.

```sh
brew install uv ollama
brew services start ollama
ollama pull nomic-embed-text
ollama pull llama3.2:3b
git clone https://github.com/rasulmohammad/Smart_Bookstore.git ~/Smart_Bookstore
cd ~/Smart_Bookstore
uv sync --extra face --extra voice --extra image
mkdir -p data/models
curl -L -o data/models/open_clip_model.safetensors https://huggingface.co/laion/CLIP-ViT-B-32-laion2B-s34B-b79K/resolve/1a25a44/open_clip_model.safetensors
uv run python -m smart_bookstore.seed
uv run python -c "import cv2; c=cv2.VideoCapture(0); print(c.isOpened()); c.release()"
```

## Every time you start the app

```sh
cd ~/Smart_Bookstore
brew services start ollama
uv run python -m smart_bookstore
```

## Signing in

| Who | How |
|---|---|
| Visitor | On the login screen, choose **Browse as a visitor** or **Ask the assistant as a visitor**. |
| New customer | **Register with face and voice**: pick a username, take a photo, record about 6 seconds of speech. Then **Sign In with face & voice**. A camera and a microphone are both required. |
| Super-User | **Sign in as Admin**, password `GMI`. No face or voice needed. |

The demo data adds customers named `demo_*` so the lists and reports have content. They
have no face or voice, so nobody can sign in as them.

## What to try

- **Customer:** Home shows three picks and a balance. **Browse** searches by keywords,
  category, author, year or an uploaded picture of a cover. Open a book to buy it, read
  its reviews and write one. **Balance** holds deposits and history. **Badges** shows the
  14 achievement badges. **Assistant** answers store questions.
- **Store rules:** more than 3 purchases or more than $200 spent makes you a VIP (10% off).
  A purchase above your balance adds a $1 fine and suspends the account; a suspended
  account can only deposit. In a review, 1 to 3 taboo words are masked; more than 3 block
  the review and add a warning (a VIP loses VIP; a member is suspended after 3 warnings).
- **Super-User:** **Notifications** lists suspended accounts that deposited back above $0,
  ready to reinstate. **Accounts** lists every suspended account. **Moderation** edits the
  taboo words and shows the order lists and the latest and blocked reviews. **Inventory**
  adds, removes and prunes books. **Balance** shows revenue and fines for any period.

## Useful commands

| Command | What it does |
|---|---|
| `uv run python -m smart_bookstore.seed --reset` | Writes the demo data again. Real accounts and face and voice files are kept. |
| `uv run python -m smart_bookstore.auth.admin <username>` | Deletes an account and its records. |
| `uv run python -m smart_bookstore.auth.admin <username> --make-su` | Makes a face-and-voice account a Super-User. |
| `uv run python -m smart_bookstore.badges.admin <username> <badge>` | Removes one badge, for a demo. |
| `SMART_BOOKSTORE_DEV=1 uv run python -m smart_bookstore` | Adds a "Test as" role switch to the Assistant and Inventory pages. |
| `uv run pytest` | Runs the tests. They need no camera, microphone or models. |
| `uv run ruff check .` and `uv run ruff format .` | Lint and format. |

## Who built what

| Part | Owner | Folder |
|---|---|---|
| S1 Biometric sign-in and user management | Rasul Mohammad | `src/smart_bookstore/auth` |
| S2 Catalog search and recommendations | Thierno Diallo | `src/smart_bookstore/catalog` |
| S3 Purchases, deposits and finance | Dair | `src/smart_bookstore/transactions` |
| S4 Moderation and reviews | Bryant Chen | `src/smart_bookstore/moderation` |
| S5 Chat assistant and inventory | Rosina Zhou | `src/smart_bookstore/rag_inventory` |
| Achievement badges (creative feature) | Rasul Mohammad | `src/smart_bookstore/badges` |

## Project layout

| Path | Contents |
|---|---|
| `src/smart_bookstore/` | The app: one package per part above, plus `app_api.py` (the bridge between the window and Python), `__main__.py` (the window), `seed.py` (demo data) and `storage/` (the shared JSON store) |
| `tests/` | Tests, one folder per package |
| `documents/` | Documents the assistant answers from, one folder per access level |
| `seed/books_seed.json` | The 300-book catalog the seed script loads |
| `public/badges/` | Badge art |
| `data/` | Local data, models and covers. Not committed |
| `docs/data-schemas.md` | The fields of every data file |
| `docs/design/` | Report diagrams (PlantUML sources) and screen mockups |
| `AGENTS.md` | Design rules and decisions for anyone changing the code |
