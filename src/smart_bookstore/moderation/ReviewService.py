import json
from . import DATA_ROOT
from . import ModerationFilter, ConductEnforcer
from smart_bookstore.transactions import OrderHistory


class ReviewService:
    def __init__(self):
        self.DB_FILE =DATA_ROOT/"reviews.json"

    def submit_review(self, user, book, star, text):
        with open(self.DB_FILE, "r", encoding="utf-8") as f:
            reviews = json.load(f)

        #check if user purchased the book
        is_purchased = OrderHistory.has_purchased(user, book)

        #check taboo_word to decide the status of comment
        taboo_count = ModerationFilter.count(text)
        if taboo_count > 3:
            status = "not approved"
            ConductEnforcer.on_block(user)
            return False
        elif taboo_count > 0:
            text = ModerationFilter.mask_words(text)
        status = "approved"

        #decide next id of review
        next_review_id = max(
            (review["review_id"] for review in reviews),
            default=0
        ) + 1

        #save to json
        data = {
            "review_id": next_review_id,
            "user_id": user,
            "book_id": book,
            "rating": star,
            "comment": text,
            "status": status,
            "is_verified_purchase": is_purchased,
            "taboo_word_count": taboo_count,
        }
        reviews.append(data)
        with open(self.DB_FILE, "w", encoding="utf-8") as f:
            json.dump(reviews, f, ensure_ascii=False, indent=2)
        return True
