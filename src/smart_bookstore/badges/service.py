"""Work out which badges a customer has earned (UC-14).

Progress is computed from the data other subsystems already save. Only the award itself
is stored, in badge_awards.json, so a badge stays earned even if the rule stops being met.
"""

from collections import Counter
from datetime import UTC, date, datetime, tzinfo
from threading import Lock
from typing import Any, NamedTuple

from smart_bookstore.catalog.browse_tracker import BrowseTracker
from smart_bookstore.storage import JsonStore
from smart_bookstore.transactions.order_history import OrderHistory

_awards_lock = Lock()


class Badge(NamedTuple):
    slug: str  # also the image name: public/badges/<slug>.png
    name: str
    description: str
    target: int


BADGES = (
    Badge("first-chapter", "First Chapter", "Make your first purchase", 1),
    Badge("genre-hopper", "Genre Hopper", "Buy from 3 categories", 3),
    Badge("doorstopper", "Doorstopper", "Buy a book of 800 pages or more", 1),
    Badge("quick-read", "Quick Read", "Buy 3 books under 200 pages", 3),
    Badge("time-traveler", "Time Traveler", "Buy books from 3 different centuries", 3),
    Badge("fresh-ink", "Fresh Ink", "Buy a book from the last 2 years", 1),
    Badge("author-loyalist", "Author Loyalist", "Buy 3 books by one author", 3),
    Badge("hidden-gem-hunter", "Hidden Gem Hunter", "Buy a book rated 4.3+ by under 50 people", 1),
    Badge("bargain-hunter", "Bargain Hunter", "Make 3 purchases of $10 or less", 3),
    Badge("night-owl", "Night Owl", "Buy a book between midnight and 5 AM", 1),
    Badge("window-shopper", "Window Shopper", "View 15 different books", 15),
    Badge("critic", "Critic", "Write 3 reviews", 3),
    Badge("verified-voice", "Verified Voice", "Review a book you bought", 1),
    Badge("inner-circle", "Inner Circle", "Become a VIP customer", 1),
)


class BadgeService:
    """Read progress, award badges and remove them."""

    def __init__(
        self, store: JsonStore, *, today: date | None = None, local_zone: tzinfo | None = None
    ) -> None:
        """`today` and `local_zone` default to this computer's date and time zone."""
        self._store = store
        self._today = today
        self._local_zone = local_zone

    def get_badges(self, user_id: int) -> list[dict[str, Any]]:
        """Return every badge with its progress, saving any that were just earned.

        `new` is True only on the call that first awards a badge.
        """
        progress = self.progress(user_id)
        with _awards_lock:
            awards = self._store.read("badge_awards", default=[])
            earned = {a["badge_id"]: a["earned_at"] for a in awards if a["user_id"] == user_id}
            new = [b.slug for b in BADGES if b.slug not in earned and progress[b.slug] >= b.target]
            if new:
                now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
                earned.update(dict.fromkeys(new, now))
                awards += [{"user_id": user_id, "badge_id": s, "earned_at": now} for s in new]
                self._store.write("badge_awards", awards)
        return [
            {
                "slug": b.slug,
                "name": b.name,
                "description": b.description,
                "target": b.target,
                "current": b.target if b.slug in earned else min(progress[b.slug], b.target),
                "earned_at": earned.get(b.slug),
                "new": b.slug in new,
            }
            for b in BADGES
        ]

    def remove_badge(self, user_id: int, slug: str) -> bool:
        """Delete one award. Return False if the user did not hold it.

        The badge is awarded again at the next check if its rule is still met.
        """
        with _awards_lock:
            awards = self._store.read("badge_awards", default=[])
            kept = [a for a in awards if (a["user_id"], a["badge_id"]) != (user_id, slug)]
            if len(kept) == len(awards):
                return False
            self._store.write("badge_awards", kept)
        return True

    def progress(self, user_id: int) -> dict[str, int]:
        """Return each badge's current count, ignoring what has already been awarded."""
        orders = OrderHistory(self._store).get_orders(user_id)
        # Read the file directly: removed books must still count for past purchases.
        books = {b["book_id"]: b for b in self._store.read("books", default=[])}
        bought = [books[i] for i in {o["book_id"] for o in orders} if i in books]
        views = BrowseTracker(self._store).get_history(user_id)
        reviews = [r for r in self._store.read("reviews", default=[]) if r["user_id"] == user_id]
        users = self._store.read("users", default=[])
        role = next((u["role"] for u in users if u["user_id"] == user_id), None)

        this_year = (self._today or date.today()).year
        authors = Counter(b["author"].strip().casefold() for b in bought)
        return {
            "first-chapter": len(orders),
            "genre-hopper": len({b["category"].strip().casefold() for b in bought}),
            "doorstopper": sum((b.get("page_count") or 0) >= 800 for b in bought),
            "quick-read": sum(0 < (b.get("page_count") or 0) < 200 for b in bought),
            "time-traveler": len({b["year"] // 100 for b in bought}),
            "fresh-ink": sum(b["year"] >= this_year - 2 for b in bought),
            "author-loyalist": max(authors.values(), default=0),
            "hidden-gem-hunter": sum(
                (b.get("external_rating") or 0) >= 4.3
                and 0 < (b.get("external_ratings_count") or 0) < 50
                for b in bought
            ),
            "bargain-hunter": sum(o["price_paid_cents"] <= 1000 for o in orders),
            "night-owl": sum(self._local_hour(o["ordered_at"]) < 5 for o in orders),
            "window-shopper": len({v["book_id"] for v in views}),
            "critic": len(reviews),
            "verified-voice": sum(bool(r.get("is_verified_purchase")) for r in reviews),
            "inner-circle": int(role == "VC"),
        }

    def _local_hour(self, timestamp: str) -> int:
        return datetime.fromisoformat(timestamp).astimezone(self._local_zone).hour
