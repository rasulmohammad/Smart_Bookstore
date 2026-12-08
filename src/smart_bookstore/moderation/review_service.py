
from smart_bookstore.transactions.order_history import OrderHistory

from . import (
    REVIEW_FILE,
    conduct_enforcer,
    json_store,
    moderation_filter,
    order_list_policy,
)


class ReviewService:
    def __init__(self):
        self.reviews = json_store.read(REVIEW_FILE, [])
        self.moderation_filter = moderation_filter.ModerationFilter()
        self.conduct_enforcer = conduct_enforcer.ConductEnforcer()
        self.order_list_policy = order_list_policy.OrderListPolicy()
        self.order_history = OrderHistory(json_store)

    def submit_review(self, user, book, star, text):
        is_purchased = self.order_history.has_purchased(user, book)

        taboo_count = self.moderation_filter.count_taboo(text)

        if taboo_count > 3:
            self.conduct_enforcer.on_blocked(user)
            return False
        elif taboo_count > 0:
            text = self.moderation_filter.mask_words(text)

        # Decide next ID of review
        next_review_id = max(
            (review["review_id"] for review in self.reviews),
            default=0,
        ) + 1

        data = {
            "review_id": next_review_id,
            "user_id": user,
            "book_id": book,
            "rating": star,
            "comment": text,
            "is_verified_purchase": is_purchased,
            "taboo_word_count": taboo_count,
        }

        self.reviews.append(data)
        json_store.write(REVIEW_FILE, self.reviews)

        self.weighted_average(book)

        return True

    def get_reviews(self, book_id):
        res = []

        for review in self.reviews:
            if review["book_id"] == book_id:
                res.append(review)

        return res

    def weighted_average(self, book_id):
        res = 0
        count = 0

        for review in self.reviews:
            if review["book_id"] == book_id:
                res += review["rating"]
                count += 1

        if count == 0:
            return 0

        res /= count

        books = json_store.read("books", [])

        for item in books:
            if item["book_id"] == book_id:
                item["avg_rating"] = res
                break

        json_store.write("books", books)

        if count > 3:
            self.order_list_policy.evaluate_book(book_id)

        return res