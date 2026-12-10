"""pywebview API controller for the moderation frontend."""

from importlib import import_module


class ModerationController:
    def __init__(self):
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

    def submit_review(self, user, book, rating, comment):
        """Submit a review and return a JS-friendly result dictionary."""
        if not user or not str(user).strip():
            return {"ok": False, "error": "Please enter a User ID."}

        if not book or not str(book).strip():
            return {"ok": False, "error": "Please enter a Book ID."}

        if not isinstance(rating, (int, float)) or not 1 <= rating <= 5:
            return {"ok": False, "error": "Rating must be between 1 and 5."}

        if not isinstance(comment, str) or not comment.strip():
            return {"ok": False, "error": "Please enter a comment."}

        try:
            result = self._get_review_service().submit_review(
                int(str(user).strip()),
                int(str(book).strip()),
                int(rating),
                comment.strip(),
            )

            if not result:
                return {
                    "ok": False,
                    "error": "Your comment was blocked because it contains more than 3 taboo words.",
                }

            return {"ok": True}

        except (ValueError, TypeError, KeyError, ImportError, AttributeError, RuntimeError) as err:
            return {"ok": False, "error": str(err)}

    def get_reviews(self, book_id):
        """Return all reviews belonging to the requested book."""
        if not book_id or not str(book_id).strip():
            return {"ok": False, "error": "Please enter a Book ID."}

        try:
            reviews = self._get_review_service().get_reviews(
                int(str(book_id).strip())
            )
            return {"ok": True, "reviews": reviews}
        except (ValueError, TypeError, KeyError, ImportError, AttributeError, RuntimeError) as err:
            return {"ok": False, "error": str(err)}

    def get_taboo_words(self):
        """Return the current taboo-word list."""
        try:
            words = self._get_tabooword_service().get_taboo_word()
            return {"ok": True, "words": words}
        except (ValueError, TypeError, KeyError, ImportError, AttributeError, RuntimeError) as err:
            return {"ok": False, "error": str(err)}

    def add_taboo_word(self, word):
        """Add one taboo word."""
        if not isinstance(word, str) or not word.strip():
            return {"ok": False, "error": "Please enter a taboo word."}

        try:
            result = self._get_tabooword_service().add_word(word.strip())

            if result:
                return {
                    "ok": True,
                    "message": "Taboo word added successfully."
                }

            return {"ok": False, "error": "Unable to add taboo word."}


        except (ValueError, TypeError, KeyError, ImportError, AttributeError, RuntimeError) as err:
            return {"ok": False, "error": str(err)}

    def remove_taboo_word(self, word):
        """Remove a taboo word by its exact stored value."""
        if not isinstance(word, str) or not word.strip():
            return {"ok": False, "error": "Please select a taboo word."}

        try:
            result = self._get_tabooword_service().remove_word(word.strip())

            if result:
                return {
                    "ok": True,
                    "message": "Taboo word removed successfully."
                }

            return {"ok": False, "error": "Taboo word was not found."}


        except (ValueError, TypeError, KeyError, ImportError, AttributeError, RuntimeError) as err:
            return {"ok": False, "error": str(err)}
