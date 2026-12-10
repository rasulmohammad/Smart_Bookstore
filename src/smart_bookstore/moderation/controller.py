"""pywebview API controller for the moderation frontend (`pywebview.api.moderation.*`).

`AppApi` passes `current_user_id`, which asks S1's session. The reviewer and the Super-User
check then come from the session, never from the page. Without it (unit tests), the user id
the caller passes is used and the role checks are skipped.
"""

from collections.abc import Callable
from importlib import import_module

_ERRORS = (ValueError, TypeError, KeyError, ImportError, AttributeError, RuntimeError)
_NOT_SU = {"ok": False, "error": "Only the Super-User can manage moderation."}
RECENT_LIMIT = 15


def _store():
    return import_module("smart_bookstore.moderation").json_store


def _to_int(value):
    """Return the id as an int. The webview may send it as text."""
    return int(str(value).strip())


class ModerationController:
    def __init__(self, current_user_id: Callable[[], int | None] | None = None):
        self._current_user_id = current_user_id
        self._review_service = None
        self._tabooword_service = None

    def _get_review_service(self):
        if self._review_service is None:
            module = import_module(".review_service", package=__package__)
            self._review_service = module.ReviewService()
        return self._review_service

    def _get_tabooword_service(self):
        if self._tabooword_service is None:
            module = import_module(".taboo_word_manager", package=__package__)
            self._tabooword_service = module.TabooWordManager()
        return self._tabooword_service

    # ---- session helpers ----

    def _session_user(self) -> dict | None:
        """The signed-in, active user record, or None."""
        user_id = self._current_user_id() if self._current_user_id is not None else None
        if user_id is None:
            return None
        users = _store().read("users", default=[])
        return next(
            (u for u in users if u["user_id"] == user_id and u.get("status") == "Active"), None
        )

    def _is_su(self) -> bool:
        if self._current_user_id is None:
            return True
        user = self._session_user()
        return user is not None and user["role"] == "SU"

    # ---- reviews (UC-09, UC-10) ----

    def submit_review(self, user, book, rating, comment):
        """Submit a review and return a JS-friendly result dictionary."""
        if self._current_user_id is not None:
            session_user = self._session_user()
            if session_user is None or session_user["role"] not in ("RC", "VC"):
                return {"ok": False, "error": "Sign in as a customer to write a review."}
            user = session_user["user_id"]
        elif not user or not str(user).strip():
            return {"ok": False, "error": "Please enter a User ID."}

        if not book or not str(book).strip():
            return {"ok": False, "error": "Please enter a Book ID."}

        if not isinstance(rating, (int, float)) or not 1 <= rating <= 5:
            return {"ok": False, "error": "Rating must be between 1 and 5."}

        if not isinstance(comment, str) or not comment.strip():
            return {"ok": False, "error": "Please enter a comment."}

        try:
            user_id, book_id = _to_int(user), _to_int(book)
            service = self._get_review_service()
            if not service.submit_review(user_id, book_id, int(rating), comment.strip()):
                return self._blocked_result(user_id)
            saved = service.get_reviews(book_id)[0]
            return {
                "ok": True,
                "masked": saved["taboo_word_count"] > 0,
                "avg_rating": self._avg_rating(book_id),
            }
        except _ERRORS as err:
            return {"ok": False, "error": str(err)}

    def _blocked_result(self, user_id):
        users = _store().read("users", default=[])
        user = next((u for u in users if u["user_id"] == user_id), {})
        warnings = user.get("warnings", 0)
        message = (
            "Your review was blocked because it has more than 3 taboo words. "
            f"A warning was added to your account ({warnings} so far)."
        )
        if user.get("status") == "Suspended":
            message += " Your account is now suspended."
        elif user.get("demoted"):
            message += " Your VIP status was removed."
        return {"ok": False, "blocked": True, "warnings": warnings, "error": message}

    def get_reviews(self, book_id):
        """Return the book's published reviews, newest first, with each reviewer's name."""
        if not book_id or not str(book_id).strip():
            return {"ok": False, "error": "Please enter a Book ID."}

        try:
            book_number = _to_int(book_id)
            reviews = self._get_review_service().get_reviews(book_number)
            names = {u["user_id"]: u["name"] for u in _store().read("users", default=[])}
            return {
                "ok": True,
                "reviews": [{**r, "reviewer": names.get(r["user_id"], "Reader")} for r in reviews],
                "avg_rating": self._avg_rating(book_number),
            }
        except _ERRORS as err:
            return {"ok": False, "error": str(err)}

    def _avg_rating(self, book_id):
        books = _store().read("books", default=[])
        return next((b.get("avg_rating") for b in books if b["book_id"] == book_id), None)

    # ---- taboo words (UC-11, Super-User only) ----

    def get_taboo_words(self):
        """Return the current taboo-word list."""
        if not self._is_su():
            return dict(_NOT_SU)
        try:
            return {"ok": True, "words": self._get_tabooword_service().get_taboo_words()}
        except _ERRORS as err:
            return {"ok": False, "error": str(err)}

    def add_taboo_word(self, word):
        """Add one taboo word. A word already listed, in any letter case, is refused."""
        if not self._is_su():
            return dict(_NOT_SU)
        if not isinstance(word, str) or not word.strip():
            return {"ok": False, "error": "Please enter a taboo word."}
        try:
            if self._get_tabooword_service().add_word(word.strip()):
                return {"ok": True, "message": "Taboo word added successfully."}
            return {"ok": False, "error": "That word is already on the list."}
        except _ERRORS as err:
            return {"ok": False, "error": str(err)}

    def remove_taboo_word(self, word):
        """Remove a taboo word (any letter case)."""
        if not self._is_su():
            return dict(_NOT_SU)
        if not isinstance(word, str) or not word.strip():
            return {"ok": False, "error": "Please select a taboo word."}
        try:
            if self._get_tabooword_service().remove_word(word.strip()):
                return {"ok": True, "message": "Taboo word removed successfully."}
            return {"ok": False, "error": "Taboo word was not found."}
        except _ERRORS as err:
            return {"ok": False, "error": str(err)}

    # ---- Super-User moderation overview ----

    def overview(self):
        """Taboo words, order lists, and recent published and blocked reviews. SU only."""
        if not self._is_su():
            return dict(_NOT_SU)
        try:
            store = _store()
            books = {b["book_id"]: b for b in store.read("books", default=[])}
            names = {u["user_id"]: u["name"] for u in store.read("users", default=[])}
            order_list = store.read("order_list", default=[])

            def book_row(book_id):
                book = books.get(book_id, {})
                return {
                    "book_id": book_id,
                    "title": book.get("title", f"Book {book_id}"),
                    "avg_rating": book.get("avg_rating"),
                }

            def review_row(review):
                return {
                    **review,
                    "reviewer": names.get(review["user_id"], "Reader"),
                    "title": books.get(review["book_id"], {}).get("title", "Unknown book"),
                }

            reviews = list(reversed(store.read("reviews", default=[])))
            return {
                "ok": True,
                "words": self._get_tabooword_service().get_taboo_words(),
                "to_order": [book_row(i["book_id"]) for i in order_list if i["to_order"]],
                "no_order": [book_row(i["book_id"]) for i in order_list if i["no_order"]],
                "recent": [review_row(r) for r in reviews if not r.get("blocked")][:RECENT_LIMIT],
                "blocked": [review_row(r) for r in reviews if r.get("blocked")][:RECENT_LIMIT],
            }
        except _ERRORS as err:
            return {"ok": False, "error": str(err)}
