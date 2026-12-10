"""Load the book catalog and demo history into the data folder.

    uv run python -m smart_bookstore.seed [--data-dir PATH] [--reset] [--no-covers]

The first run downloads the book covers into data/covers/, which takes several minutes.
Offline, or for a cover that cannot be downloaded, it draws a placeholder instead. Real
accounts, their history and the biometric files are never changed. The demo users have no
face or voice, so nobody can sign in as them.
"""

import argparse
import json
import textwrap
import time
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from smart_bookstore.storage import JsonStore
from smart_bookstore.transactions.transaction_service import FINE_CENTS, TransactionService

_REPO = Path(__file__).resolve().parents[2]
SNAPSHOT_PATH = _REPO / "seed" / "books_seed.json"

_RC, _VC = "RC", "VC"
# user_id, name, role, status, demoted, warnings, balance_cents
_USERS = (
    (1001, "demo_maya", _RC, "Active", False, 0, 4500),
    (1002, "demo_liam", _RC, "Active", False, 0, 1200),
    (1003, "demo_noor", _RC, "Active", False, 0, 8000),
    (1004, "demo_omar", _RC, "Active", False, 0, 300),
    (1005, "demo_vip", _VC, "Active", False, 0, 6000),
    (1006, "demo_demoted", _RC, "Active", True, 2, 2500),
    (1007, "demo_overdraft", _RC, "Suspended", False, 0, -400),
    (1008, "demo_warned", _RC, "Suspended", False, 3, 1500),
)
_DEMO_IDS = {user[0] for user in _USERS}
_OVERDRAFT, _WARNED = 1007, 1008
_LATE_DEPOSIT_CENTS = 1000  # paid by demo_warned after the suspension

# Orders and reviews name a "slot": a position in `_picks`, not a book id.
_ORDERS = {
    1001: (0, 1, 4),
    1002: (0, 3),
    1003: (0, 2),
    1004: (0, 3, 5),
    1005: (1, 2, 6, 7, 8, 9),
    1006: (0, 1, 2, 10, 11),
    1007: (1, 12),
    1008: (3, 13),
}
# user_id, slot, rating, comment
_REVIEWS = (
    (1001, 0, 5, "Could not put it down."),
    (1002, 0, 5, "Even better the second time."),
    (1003, 0, 4, "Strong characters and a good pace."),
    (1004, 0, 5, "My favorite read this year."),
    (1005, 0, 4, "A friend lent it to me. Worth it."),
    (1001, 1, 5, "Smart, funny and warm."),
    (1005, 1, 5, "I bought a second copy as a gift."),
    (1006, 1, 4, "Slow start, great finish."),
    (1007, 1, 4, "Held my attention all weekend."),
    (1002, 3, 1, "I gave up halfway."),
    (1004, 3, 2, "Not for me."),
    (1006, 3, 1, "Dull and far too long."),
    (1008, 3, 2, "The ending did not work."),
    (1003, 2, 3, "Fine, but I expected more."),
    (1005, 2, 4, "Good, with a few flat chapters."),
    (1006, 2, 3, "Average overall."),
    (1008, 2, 3, "Some good ideas."),
    (1001, 4, 4, "A solid pick."),
    (1003, 5, 5, "Beautifully written."),
    (1005, 6, 4, "Recommended."),
    (1005, 7, 5, "Loved every page."),
    (1006, 10, 2, "Hard to follow."),
    (1007, 12, 4, "Nice surprise."),
    (1008, 13, 3, "It was okay."),
    (1002, 14, 4, "Borrowed it and liked it."),
)
# slot: number of views. The first three are the clear global favorites.
_POPULAR_VIEWS = {0: 25, 1: 20, 2: 16}
_VIEW_COUNT = 150
_VIEW_IDS = range(100_001, 100_001 + _VIEW_COUNT)  # app views are numbered outside this
_TABOO_WORDS = ("stupid", "idiot", "crap", "jerk", "dumb", "lame")

_COVER_COLORS = {
    "Fantasy": (76, 29, 149),
    "Science Fiction": (12, 74, 110),
    "Mystery": (30, 41, 59),
    "Thriller": (127, 29, 29),
    "Horror": (24, 24, 27),
    "Romance": (157, 23, 77),
    "Historical Fiction": (120, 53, 15),
    "Adventure": (20, 83, 45),
    "Biography": (19, 78, 74),
    "History": (113, 63, 18),
    "Poetry": (107, 33, 168),
    "Children's Fiction": (29, 78, 216),
}


def seed(
    data_dir: Path, *, reset: bool = False, covers: bool = True, now: datetime | None = None
) -> list[dict]:
    """Write the catalog and demo history, and return the books.

    Existing records are kept. With `reset`, the catalog, ratings, order list, taboo words
    and every demo record are written again from scratch.
    """
    store = JsonStore(data_dir)
    now = now or datetime.now(UTC)
    if reset:
        _remove_demo_records(store)
    books = _seed_books(store, reset, covers)
    picks = _picks(books)
    _seed_users(store, now)
    _seed_orders(store, picks, now)
    _seed_ledger(store, now)
    _seed_views(store, picks, now)
    _seed_reviews(store, picks)
    _rate_books(store)
    _seed_taboo_words(store)
    return store.read("books")


def download_covers(data_dir: Path) -> None:
    """Save each missing cover as data/covers/<book_id>.jpg.

    Covers have copyright, so they stay in data/ and are never committed.
    """
    folder = data_dir / "covers"
    folder.mkdir(parents=True, exist_ok=True)
    snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    missing = [
        (book_id, book["cover_i"])
        for book_id, book in enumerate(snapshot, start=1)
        if not (folder / f"{book_id}.jpg").exists()
    ]
    if not missing:
        return
    print(f"Downloading {len(missing)} covers. This can take several minutes.")
    failed_in_a_row = 0
    for count, (book_id, cover_id) in enumerate(missing, start=1):
        picture = _download_cover(cover_id)
        if picture is None:
            failed_in_a_row += 1
            if failed_in_a_row == 5:
                print("Stopped downloading covers. Check the network, then run the seed again.")
                return
        else:
            failed_in_a_row = 0
            part = folder / f"{book_id}.part"
            part.write_bytes(picture)
            part.replace(folder / f"{book_id}.jpg")
        if count % 50 == 0:
            print(f"  {count} of {len(missing)}")


def _archive_url(cover_id: int) -> str:
    """Where Open Library's bulk cover files keep one medium cover."""
    item = f"m_covers_{cover_id // 1_000_000:04d}"
    batch = f"{item}_{cover_id // 10_000 % 100:02d}"
    kind = "zip" if cover_id >= 8_000_000 else "tar"
    return f"https://archive.org/download/{item}/{batch}.{kind}/{cover_id:010d}-M.jpg"


def _download_cover(cover_id: int) -> bytes | None:
    """Return the picture, or None if it cannot be had now.

    Open Library asks bulk users to use the files on archive.org, not its covers API
    (https://openlibrary.org/dev/docs/api/covers). The API is asked only for the few
    covers that archive.org does not have.
    """
    url = _archive_url(cover_id)
    for _ in range(2):
        try:
            picture = _fetch(url)
        except HTTPError as error:
            if error.code == 404 and urlsplit(url).hostname == "archive.org":
                url = f"https://covers.openlibrary.org/b/id/{cover_id}-M.jpg?default=false"
        except OSError:
            pass
        else:
            return picture if picture.startswith(b"\xff\xd8") else None
    return None


def _fetch(url: str) -> bytes:
    time.sleep(1)
    request = Request(url, headers={"User-Agent": "SmartBookstoreStudentProject/0.1"})
    with urlopen(request, timeout=30) as response:
        return response.read()


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _picks(books: list[dict]) -> list[dict]:
    """Choose affordable, in-stock books for the history, one category after another."""
    seen: Counter[str] = Counter()
    ranked = []
    for book in books:
        if book["stock"] > 0 and book["price_cents"] <= 3000:
            ranked.append((seen[book["category"]], book["book_id"], book))
            seen[book["category"]] += 1
    return [book for _, _, book in sorted(ranked, key=lambda row: row[:2])][:40]


def _remove_demo_records(store: JsonStore) -> None:
    for name in ("users", "suspensions", "orders", "ledger", "reviews"):
        rows = store.read(name, default=[])
        store.write(name, [r for r in rows if r["user_id"] not in _DEMO_IDS])
    views = store.read("browse_log", default=[])
    store.write("browse_log", [v for v in views if v["view_id"] not in _VIEW_IDS])
    store.write("order_list", [])
    for book in store.read("books", default=[]):
        placeholder = store.data_dir / "covers" / f"{book['book_id']}.png"
        placeholder.unlink(missing_ok=True)
    store.write("books", [])
    store.write("taboo_words", [])


def _seed_books(store: JsonStore, reset: bool, covers: bool) -> list[dict]:
    books = store.read("books", default=[])
    by_id = {b["book_id"]: b for b in books}
    snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    for book_id, source in enumerate(snapshot, start=1):
        book = by_id.get(book_id)
        if book is None:
            book = {key: value for key, value in source.items() if key != "cover_i"}
            book = {"book_id": book_id, **book}
            book.update(cover_path=None, avg_rating=None, is_active=True)
            books.append(book)
        elif book.get("openlibrary_key") != source["openlibrary_key"]:
            continue  # another book already uses this id
        if book["cover_path"] in (None, f"covers/{book_id}.png"):
            book["cover_path"] = _cover_path(store.data_dir, book, covers)
    books.sort(key=lambda b: b["book_id"])
    store.write("books", books)
    return books


def _cover_path(data_dir: Path, book: dict, draw: bool) -> str | None:
    """Prefer a downloaded cover. Otherwise draw a placeholder, if asked to."""
    name = f"covers/{book['book_id']}"
    if (data_dir / f"{name}.jpg").is_file():
        return f"{name}.jpg"
    if (data_dir / f"{name}.png").is_file():
        return f"{name}.png"
    if not draw:
        return None
    _draw_cover(book, data_dir / f"{name}.png")
    return f"{name}.png"


def _draw_cover(book: dict, path: Path) -> None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as error:
        raise SystemExit(
            "Covers need Pillow. Run `uv sync --extra image`, or seed with --no-covers."
        ) from error

    image = Image.new("RGB", (200, 300), _COVER_COLORS.get(book["category"], (51, 65, 85)))
    draw = ImageDraw.Draw(image)
    # The circle's place and size follow the id, so no two covers look the same.
    x, y = 30 + book["book_id"] * 37 % 140, 205 + book["book_id"] * 53 % 40
    radius = 18 + book["book_id"] % 23
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline=(255, 255, 255), width=4)
    title = "\n".join(textwrap.wrap(book["title"], 15)[:6])
    draw.multiline_text((14, 16), title, font=ImageFont.load_default(21), fill=(255, 255, 255))
    author = "\n".join(textwrap.wrap(book["author"], 22)[:2])
    draw.multiline_text((14, 262), author, font=ImageFont.load_default(14), fill=(226, 232, 240))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)


def _seed_users(store: JsonStore, now: datetime) -> None:
    users = store.read("users", default=[])
    existing = {u["user_id"] for u in users}
    for user_id, name, role, status, demoted, warnings, balance in _USERS:
        if user_id not in existing:
            users.append(
                {
                    "user_id": user_id,
                    "name": name,
                    "role": role,
                    "status": status,
                    "balance": balance,
                    "warnings": warnings,
                    "demoted": demoted,
                    "created_at": _stamp(now - timedelta(days=90)),
                }
            )
    store.write("users", users)

    records = store.read("suspensions", default=[])
    # (reason, days since the suspension). demo_overdraft matches the last order's date.
    for user_id, reason, days in (
        (_OVERDRAFT, "negative balance", _order_ages()[_OVERDRAFT][-1]),
        (_WARNED, "More than 2 warnings", 5),
    ):
        if not any(r["user_id"] == user_id for r in records):
            records.append(
                {
                    "suspension_id": max((r["suspension_id"] for r in records), default=0) + 1,
                    "user_id": user_id,
                    "reason": reason,
                    "suspended_at": _stamp(now - timedelta(days=days)),
                    "reinstated_at": None,
                    "reinstated_by": None,
                }
            )
    store.write("suspensions", records)


def _order_ages() -> dict[int, list[int]]:
    """How many days ago each demo order was placed, spread over the last 60 days."""
    queue = [user_id for turn in range(6) for user_id in _ORDERS if turn < len(_ORDERS[user_id])]
    ages: dict[int, list[int]] = {user_id: [] for user_id in _ORDERS}
    for position, user_id in enumerate(queue):
        ages[user_id].append(58 - position * 2)
    return ages


def _seed_orders(store: JsonStore, picks: list[dict], now: datetime) -> None:
    orders = store.read("orders", default=[])
    if any(o["user_id"] in _DEMO_IDS for o in orders):
        return
    roles = {user[0]: user[2] for user in _USERS}
    planned = sorted(
        (
            (age, user_id, picks[slot])
            for user_id, ages in _order_ages().items()
            for age, slot in zip(ages, _ORDERS[user_id], strict=True)
        ),
        key=lambda row: -row[0],
    )
    next_id = max((o["order_id"] for o in orders), default=0) + 1
    for order_id, (age, user_id, book) in enumerate(planned, start=next_id):
        price = TransactionService.apply_discount({"role": roles[user_id]}, book["price_cents"])
        orders.append(
            {
                "order_id": order_id,
                "user_id": user_id,
                "book_id": book["book_id"],
                "price_paid_cents": price,
                "ordered_at": _stamp(now - timedelta(days=age)),
            }
        )
    store.write("orders", orders)


def _seed_ledger(store: JsonStore, now: datetime) -> None:
    """Write the entries that add up to each demo user's balance."""
    entries = store.read("ledger", default=[])
    if any(e["user_id"] in _DEMO_IDS for e in entries):
        return
    orders = store.read("orders", default=[])
    rows: list[tuple[str, int, int | None, str, int]] = []  # when, user, order, type, amount
    for user_id, *_, balance in _USERS:
        mine = [o for o in orders if o["user_id"] == user_id]
        spent = sum(o["price_paid_cents"] for o in mine)
        deposit = spent + balance
        if user_id == _OVERDRAFT:
            deposit += FINE_CENTS
        if user_id == _WARNED:
            deposit -= _LATE_DEPOSIT_CENTS
            late = _stamp(now - timedelta(days=2))
            rows.append((late, user_id, None, "deposit", _LATE_DEPOSIT_CENTS))
        rows.append((_stamp(now - timedelta(days=59)), user_id, None, "deposit", deposit))
        for order in mine:
            amount = -order["price_paid_cents"]
            rows.append((order["ordered_at"], user_id, order["order_id"], "purchase", amount))
        if user_id == _OVERDRAFT:
            last = mine[-1]
            rows.append((last["ordered_at"], user_id, last["order_id"], "fine", -FINE_CENTS))

    next_id = max((e["entry_id"] for e in entries), default=0) + 1
    for entry_id, row in enumerate(sorted(rows, key=lambda r: r[0]), start=next_id):
        when, user_id, order_id, kind, amount = row
        entries.append(
            {
                "entry_id": entry_id,
                "user_id": user_id,
                "order_id": order_id,
                "type": kind,
                "amount_cents": amount,
                "created_at": when,
            }
        )
    store.write("ledger", entries)


def _seed_views(store: JsonStore, picks: list[dict], now: datetime) -> None:
    views = store.read("browse_log", default=[])
    if any(v["view_id"] in _VIEW_IDS for v in views):
        return
    slots = [slot for slot, count in _POPULAR_VIEWS.items() for _ in range(count)]
    # The rest go to 30 other books, at most 3 each.
    slots += [3 + i % 30 for i in range(_VIEW_COUNT - len(slots))]
    viewers = (None, *sorted(_DEMO_IDS))
    for i, (view_id, slot) in enumerate(zip(_VIEW_IDS, slots, strict=True)):
        views.append(
            {
                "view_id": view_id,
                "book_id": picks[slot]["book_id"],
                "user_id": viewers[i % len(viewers)],
                "viewed_at": _stamp(now - timedelta(days=i % 60, hours=i % 24)),
            }
        )
    store.write("browse_log", views)


def _seed_reviews(store: JsonStore, picks: list[dict]) -> None:
    reviews = store.read("reviews", default=[])
    if any(r["user_id"] in _DEMO_IDS for r in reviews):
        return
    bought = {(o["user_id"], o["book_id"]) for o in store.read("orders", default=[])}
    next_id = max((r["review_id"] for r in reviews), default=0) + 1
    for review_id, (user_id, slot, rating, comment) in enumerate(_REVIEWS, start=next_id):
        book_id = picks[slot]["book_id"]
        reviews.append(
            {
                "review_id": review_id,
                "user_id": user_id,
                "book_id": book_id,
                "rating": rating,
                "comment": comment,
                "is_verified_purchase": (user_id, book_id) in bought,
                "taboo_word_count": 0,
            }
        )
    store.write("reviews", reviews)


def _rate_books(store: JsonStore) -> None:
    """Set each reviewed book's average and the order-list rows that follow from it."""
    ratings: dict[int, list[int]] = {}
    for review in store.read("reviews", default=[]):
        ratings.setdefault(review["book_id"], []).append(review["rating"])
    books = store.read("books", default=[])
    averages = {}
    for book in books:
        mine = ratings.get(book["book_id"])
        if mine:
            book["avg_rating"] = averages[book["book_id"]] = round(sum(mine) / len(mine), 1)
    store.write("books", books)

    rows = store.read("order_list", default=[])
    listed = {row["book_id"] for row in rows}
    for book_id, average in averages.items():
        if len(ratings[book_id]) > 3 and book_id not in listed:
            rows.append({"book_id": book_id, "to_order": average > 4, "no_order": average < 2})
    store.write("order_list", rows)


def _seed_taboo_words(store: JsonStore) -> None:
    if store.read("taboo_words", default=[]):
        return
    store.write("taboo_words", [{"word_id": i, "word": w} for i, w in enumerate(_TABOO_WORDS, 1)])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=_REPO / "data")
    parser.add_argument("--reset", action="store_true", help="write the demo data again")
    parser.add_argument("--no-covers", action="store_true", help="do not make cover images")
    args = parser.parse_args(argv)

    if not args.no_covers:
        download_covers(args.data_dir)
    books = seed(args.data_dir, reset=args.reset, covers=not args.no_covers)
    print(f"{len(books)} books and 8 demo users are in {args.data_dir.resolve()}")
    for label, found in (
        ("Out of stock", [b for b in books if b["stock"] == 0]),
        ("Over $60", [b for b in books if b["price_cents"] > 6000]),
        ("Top picks", _picks(books)[:3]),
    ):
        print(f"{label}: " + ", ".join(b["title"] for b in found))


if __name__ == "__main__":
    main()
