from datetime import UTC, datetime

from smart_bookstore.transactions.order_history import OrderHistory

from . import (
    REVIEW_FILE,
    conduct_enforcer,
    json_store,
    moderation_filter,
    order_list_policy,
)

# More than this many taboo words blocks the review and warns the writer (UC-10).
BLOCK_LIMIT = 3
# A verified buyer's rating counts this many times in the book's average.
BUYER_WEIGHT = 2
# A book needs more than this many published reviews before it goes on an order list.
ORDER_LIST_MIN_REVIEWS = 3


class ReviewService:
    """Submit, list and average reviews. Every call reads the files again."""

    def __init__(self):
        self.moderation_filter = moderation_filter.ModerationFilter()
        self.conduct_enforcer = conduct_enforcer.ConductEnforcer()
        self.order_list_policy = order_list_policy.OrderListPolicy()

    @property
    def reviews(self):
        return json_store.read(REVIEW_FILE, [])

    def submit_review(self, user, book, star, text):
        """Publish the review, masked if needed. Return False if it was blocked.

        A blocked review is kept with `comment` set to None and `blocked` True, so the
        Super-User can see it. It is never shown to customers or counted in the average.
        """
        taboo_count = self.moderation_filter.count_taboo(text)
        blocked = taboo_count > BLOCK_LIMIT
        if blocked:
            comment = None
        elif taboo_count > 0:
            comment = self.moderation_filter.mask_words(text)
        else:
            comment = text

        reviews = self.reviews
        reviews.append(
            {
                "review_id": max((r["review_id"] for r in reviews), default=0) + 1,
                "user_id": user,
                "book_id": book,
                "rating": star,
                "comment": comment,
                "is_verified_purchase": OrderHistory(json_store).has_purchased(user, book),
                "taboo_word_count": taboo_count,
                "blocked": blocked,
                "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            }
        )
        json_store.write(REVIEW_FILE, reviews)

        if blocked:
            self.conduct_enforcer.on_blocked(user)
            return False
        self.weighted_average(book)
        return True

    def get_reviews(self, book_id):
        """Return the book's published reviews, newest first."""
        published = [
            r for r in self.reviews if r["book_id"] == book_id and not r.get("blocked", False)
        ]
        return list(reversed(published))

    def weighted_average(self, book_id):
        """Save and return the book's average rating, with verified buyers counted twice."""
        reviews = self.get_reviews(book_id)
        if not reviews:
            return 0
        weights = [BUYER_WEIGHT if r.get("is_verified_purchase") else 1 for r in reviews]
        average = round(sum(w * r["rating"] for w, r in zip(weights, reviews)) / sum(weights), 2)

        books = json_store.read("books", [])
        for item in books:
            if item["book_id"] == book_id:
                item["avg_rating"] = average
                break
        json_store.write("books", books)

        if len(reviews) > ORDER_LIST_MIN_REVIEWS:
            self.order_list_policy.evaluate_book(book_id)
        return average
