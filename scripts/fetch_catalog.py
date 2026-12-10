"""Developer tool: build seed/books_seed.json from Open Library. The app never runs this.

    uv run python scripts/fetch_catalog.py    # rebuild the snapshot (uses the network)

Book ids are positions in the snapshot, and covers are saved by book id. After a rebuild,
delete data/covers/ and run the seed again.
"""

import json
import random
import sys
import time
from collections import Counter
from datetime import date
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

REPO = Path(__file__).resolve().parents[1]
SNAPSHOT = REPO / "seed" / "books_seed.json"
USER_AGENT = "SmartBookstoreStudentProject/0.1"
DELAY_SECONDS = 1.1
FIELDS = (
    "key,title,author_name,first_publish_year,subject,number_of_pages_median,"
    "ratings_average,ratings_count,cover_i"
)
CATEGORIES = (
    "Fantasy",
    "Science Fiction",
    "Mystery",
    "Thriller",
    "Horror",
    "Romance",
    "Historical Fiction",
    "Adventure",
    "Biography",
    "History",
    "Poetry",
    "Children's Fiction",
)
PER_CATEGORY = 25
MIN_RATINGS = 3  # unrated results include spam entries
SKIP_TITLES = {"Mein Kampf", "The Devotional Bible for Dads"}
# Open Library gives some works their original-language title or a wrong first year.
TITLES = {
    "O Alquimista": "The Alchemist",
    "Le petit prince": "The Little Prince",
    "Die Verwandlung": "The Metamorphosis",
    "Cadáver exquisito": "Tender Is the Flesh",
    "Le fantôme de l'opéra": "The Phantom of the Opera",
    "Voyage au Centre de la Terre": "Journey to the Center of the Earth",
    "Vingt mille lieues sous les mers": "Twenty Thousand Leagues Under the Seas",
    "L’étranger": "The Stranger",
    "A Torre Negra": "The Dark Tower",
    "Het Achterhuis": "The Diary of a Young Girl",
    "... Trotzdem Ja zum Leben sagen": "Man's Search for Meaning",
    "Gorin no sho": "The Book of Five Rings",
    "Manifest der Kommunistischen Partei": "The Communist Manifesto",
    "Bumi Manusia": "This Earth of Mankind",
    "Sofies verden": "Sophie's World",
    "Don Quijote de la Mancha": "Don Quixote",
    "Il mio nome è Stilton, Geronimo Stilton": "My Name Is Stilton, Geronimo Stilton",
    "Le avventure di Pinocchio": "The Adventures of Pinocchio",
}
YEARS = {
    "11/22/63": 2011,
    "A Tale of Two Cities": 1859,
    "Don Quixote": 1605,
    "Faust": 1808,
    "Inferno": 1320,
    "Interview With the Vampire": 1976,
    "Lolita": 1955,
    "Macbeth": 1623,
    "Night Shift": 1978,
    "Number the Stars": 1989,
    "Oliver Twist": 1837,
    "The Adventures of Tom Sawyer": 1876,
    "The Rise and Fall of the Third Reich": 1960,
}


def fetch(url: str) -> bytes:
    time.sleep(DELAY_SECONDS)
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as response:
        return response.read()


def search(category: str, extra: str = "", limit: int = 200) -> list[dict]:
    """Return usable books for one category, most popular first."""
    query = f'subject:"{category.lower()}" language:eng {extra}'.strip()
    params = {"q": query, "fields": FIELDS, "sort": "readinglog", "limit": limit}
    docs = json.loads(fetch(f"https://openlibrary.org/search.json?{urlencode(params)}"))["docs"]
    books = []
    for doc in docs:
        title = (doc.get("title") or "").strip()
        author = ((doc.get("author_name") or [""])[0]).strip()
        title = TITLES.get(title, title)
        year = YEARS.get(title, doc.get("first_publish_year"))
        if not (title and author and year and year <= date.today().year):
            continue
        if not (_is_latin(title) and _is_latin(author)) or title in SKIP_TITLES:
            continue
        if not doc.get("cover_i") or (doc.get("ratings_count") or 0) < MIN_RATINGS:
            continue
        rating = doc.get("ratings_average")
        books.append(
            {
                "openlibrary_key": doc["key"],
                "title": title,
                "author": author,
                "category": category,
                "year": year,
                "page_count": doc.get("number_of_pages_median") or None,
                "external_rating": None if rating is None else round(float(rating), 2),
                "external_ratings_count": doc["ratings_count"],
                "cover_i": doc["cover_i"],
            }
        )
    return books


def _is_latin(text: str) -> bool:
    # Placeholder covers are drawn with a Latin font.
    return all(ord(c) < 0x250 or 0x2010 <= ord(c) <= 0x2027 for c in text)


def pick(pool: list[dict]) -> list[dict]:
    """Choose one category's books, reserving places for the badge rules first."""
    chosen: list[dict] = []

    def take(rule, count: int) -> None:
        found = [b for b in pool if b not in chosen and rule(b)]
        chosen.extend(found[: min(count, PER_CATEGORY - len(chosen))])

    take(lambda b: (b["page_count"] or 0) >= 800, 2)
    take(lambda b: 0 < (b["page_count"] or 0) < 200, 2)
    take(lambda b: b["year"] >= date.today().year - 2, 3)
    take(
        lambda b: (b["external_rating"] or 0) >= 4.3 and 3 <= b["external_ratings_count"] < 50,
        2,
    )
    take(lambda b: b["year"] < 1900, 2)
    take(lambda b: True, PER_CATEGORY)
    return sorted(chosen, key=pool.index)


def add_prices(books: list[dict]) -> None:
    """Open Library has no prices, so make them up the same way every time."""
    rng = random.Random(2026)
    for book in books:
        book["price_cents"] = rng.randint(8, 29) * 100 + 99
        book["stock"] = rng.randint(3, 20)
    for book in rng.sample(books, 15):
        book["price_cents"] = rng.choice((499, 699, 799, 999))
    expensive, sold_out = rng.sample([b for b in books if (b["page_count"] or 0) >= 500], 2)
    expensive["price_cents"] = 6499
    sold_out["stock"] = 0


def check_quotas(books: list[dict]) -> None:
    pages = [b["page_count"] or 0 for b in books]
    gems = [
        b
        for b in books
        if (b["external_rating"] or 0) >= 4.3 and 0 < b["external_ratings_count"] < 50
    ]
    prolific = [a for a, n in Counter(b["author"] for b in books).items() if n >= 3]
    quotas = {
        "books of 800+ pages": (sum(p >= 800 for p in pages), 5),
        "books under 200 pages": (sum(0 < p < 200 for p in pages), 5),
        "centuries from 1800 on": (len({b["year"] // 100 for b in books} & {18, 19, 20}), 3),
        "books from 2024 or later": (sum(b["year"] >= 2024 for b in books), 10),
        "authors with 3+ books": (len(prolific), 3),
        "hidden gems": (len(gems), 10),
    }
    missed = [f"{name}: {got} of {need}" for name, (got, need) in quotas.items() if got < need]
    if missed:
        sys.exit("Catalog quotas not met: " + "; ".join(missed))


def build_snapshot() -> None:
    books: list[dict] = []
    seen: set = set()
    for category in CATEGORIES:
        pool = []
        recent = f"first_publish_year:[2024 TO {date.today().year}]"
        for book in search(category) + search(category, recent, limit=40):
            keys = {book["openlibrary_key"], (book["title"].casefold(), book["author"].casefold())}
            if not keys & seen:
                seen |= keys
                pool.append(book)
        chosen = pick(pool)
        print(f"{category}: {len(chosen)} of {len(pool)}")
        books += chosen
    add_prices(books)
    check_quotas(books)
    SNAPSHOT.parent.mkdir(exist_ok=True)
    lines = ",\n".join(json.dumps(book, ensure_ascii=False) for book in books)
    SNAPSHOT.write_text(f"[\n{lines}\n]\n", encoding="utf-8")
    print(f"Wrote {len(books)} books to {SNAPSHOT}")


if __name__ == "__main__":
    build_snapshot()
