from datetime import date, timedelta, timezone

import pytest

from smart_bookstore.badges import BADGES, BadgeController, BadgeService
from smart_bookstore.badges.admin import main
from smart_bookstore.storage import JsonStore

UTC_MINUS_5 = timezone(timedelta(hours=-5))


def book(book_id, **fields):
    return {
        "book_id": book_id,
        "title": f"Book {book_id}",
        "author": f"Author {book_id}",
        "category": "Fantasy",
        "year": 1990,
        "price_cents": 1500,
        "stock": 3,
        "cover_path": None,
        "avg_rating": None,
        **fields,
    }


def order(order_id, book_id, paid=1500, at="2026-12-01T17:00:00Z", user_id=1):
    return {
        "order_id": order_id,
        "user_id": user_id,
        "book_id": book_id,
        "price_paid_cents": paid,
        "ordered_at": at,
    }


@pytest.fixture
def store(tmp_path):
    store = JsonStore(tmp_path)
    store.write(
        "users",
        [
            {"user_id": 1, "name": "Ada", "role": "RC"},
            {"user_id": 2, "name": "Root", "role": "SU"},
        ],
    )
    return store


def earned(store, user_id=1):
    service = BadgeService(store, today=date(2026, 12, 9), local_zone=UTC_MINUS_5)
    return {b["slug"] for b in service.get_badges(user_id) if b["earned_at"]}


def test_fourteen_badges_with_art():
    from smart_bookstore.badges.controller import IMAGE_DIR

    assert len(BADGES) == 14
    assert all((IMAGE_DIR / f"{b.slug}.png").is_file() for b in BADGES)


def test_new_user_has_no_badges(store):
    assert earned(store) == set()


@pytest.mark.parametrize(
    ("slug", "enough", "short"),
    [
        ("first-chapter", [book(1)], []),
        (
            "genre-hopper",
            [book(1, category="A"), book(2, category="B"), book(3, category="C")],
            [book(1, category="A"), book(2, category="B"), book(3, category="B")],
        ),
        ("doorstopper", [book(1, page_count=800)], [book(1, page_count=799)]),
        (
            "quick-read",
            [book(i, page_count=199) for i in (1, 2, 3)],
            [book(1, page_count=199), book(2, page_count=199), book(3, page_count=200)],
        ),
        (
            "time-traveler",
            [book(1, year=1899), book(2, year=1900), book(3, year=2000)],
            [book(1, year=1900), book(2, year=1999), book(3, year=2000)],
        ),
        ("fresh-ink", [book(1, year=2024)], [book(1, year=2023)]),
        (
            "author-loyalist",
            [book(i, author="Le Guin") for i in (1, 2, 3)],
            [book(1, author="Le Guin"), book(2, author="Le Guin"), book(3)],
        ),
        (
            "hidden-gem-hunter",
            [book(1, external_rating=4.3, external_ratings_count=49)],
            [book(1, external_rating=4.3, external_ratings_count=50)],
        ),
    ],
)
def test_purchase_badges(store, slug, enough, short):
    for books, expected in ((short, False), (enough, True)):
        store.write("badge_awards", [])
        store.write("books", books)
        store.write("orders", [order(b["book_id"], b["book_id"]) for b in books])
        assert (slug in earned(store)) is expected


def test_books_without_the_new_fields_earn_nothing_extra(store):
    store.write("books", [book(1)])
    store.write("orders", [order(1, 1)])
    assert earned(store) == {"first-chapter"}


def test_bargain_hunter_counts_purchases_of_ten_dollars_or_less(store):
    store.write("books", [book(1)])
    store.write("orders", [order(1, 1, paid=1000), order(2, 1, paid=900), order(3, 1, paid=1001)])
    assert "bargain-hunter" not in earned(store)
    store.write("orders", [order(i, 1, paid=1000) for i in (1, 2, 3)])
    assert "bargain-hunter" in earned(store)


@pytest.mark.parametrize(
    ("ordered_at", "expected"),
    [("2026-12-01T09:59:00Z", True), ("2026-12-01T10:00:00Z", False)],
)
def test_night_owl_uses_local_time(store, ordered_at, expected):
    store.write("books", [book(1)])
    store.write("orders", [order(1, 1, at=ordered_at)])
    assert ("night-owl" in earned(store)) is expected


def test_window_shopper_needs_fifteen_different_books(store):
    def view(i, book_id):
        return {"view_id": i, "user_id": 1, "book_id": book_id, "viewed_at": "2026-12-01T00:00:00Z"}

    store.write("browse_log", [view(i, min(i, 14)) for i in range(1, 30)])
    assert "window-shopper" not in earned(store)
    store.write("browse_log", [view(i, i) for i in range(1, 16)])
    assert "window-shopper" in earned(store)


def test_review_badges(store):
    review = {"user_id": 1, "book_id": 1, "is_verified_purchase": False}
    store.write("reviews", [review, review])
    assert earned(store) == set()
    store.write("reviews", [review, review, {**review, "is_verified_purchase": True}])
    assert earned(store) == {"critic", "verified-voice"}


def test_badge_is_permanent_and_new_only_once(store):
    store.write("users", [{"user_id": 1, "name": "Ada", "role": "VC"}])
    service = BadgeService(store)
    first = next(b for b in service.get_badges(1) if b["slug"] == "inner-circle")
    assert first["new"] is True

    store.write("users", [{"user_id": 1, "name": "Ada", "role": "RC"}])
    again = next(b for b in service.get_badges(1) if b["slug"] == "inner-circle")
    assert again["new"] is False
    assert again["earned_at"] == first["earned_at"]
    assert again["current"] == again["target"]


def test_controller_serves_customers_only(store):
    for user_id in (None, 2, 99):
        assert BadgeController(current_user_id=lambda u=user_id: u, store=store).list_badges() == {
            "ok": False,
            "error": "Badges are for members and VIP customers.",
        }
    result = BadgeController(current_user_id=lambda: 1, store=store).list_badges()
    assert result["ok"] and len(result["badges"]) == 14 and result["new"] == []


def test_controller_images_are_data_uris(store):
    images = BadgeController(current_user_id=lambda: 1, store=store).images()["images"]
    assert len(images) == 14
    assert images["critic"].startswith("data:image/png;base64,")


def test_remove_command(store, capsys):
    store.write("badge_awards", [{"user_id": 1, "badge_id": "fresh-ink", "earned_at": "x"}])
    assert main(["ada", "Fresh Ink"], store=store) == 0
    assert store.read("badge_awards") == []
    assert main(["ada", "fresh-ink"], store=store) == 1  # not held
    assert main(["nobody", "fresh-ink"], store=store) == 1
    assert main(["ada", "no-such-badge"], store=store) == 1


def test_remove_command_warns_when_the_rule_is_still_met(store, capsys):
    store.write("books", [book(1)])
    store.write("orders", [order(1, 1)])
    BadgeService(store).get_badges(1)
    assert main(["Ada", "first-chapter"], store=store) == 0
    assert "awarded again" in capsys.readouterr().out
