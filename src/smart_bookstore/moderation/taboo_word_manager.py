from . import TABOO_FILE, json_store


class TabooWordManager:
    """Read and change the taboo word list. Every call reads the file again."""

    @property
    def taboo_words(self):
        return json_store.read(TABOO_FILE, [])

    def get_taboo_words(self):
        """Return the words, in the order they were added."""
        return [item["word"] for item in self.taboo_words]

    def add_word(self, word):
        """Add a word. Return False if it is blank or already listed (any letter case)."""
        word = (word or "").strip()
        words = self.taboo_words
        if not word or any(item["word"].casefold() == word.casefold() for item in words):
            return False
        next_id = max((item["word_id"] for item in words), default=0) + 1
        words.append({"word_id": next_id, "word": word})
        json_store.write(TABOO_FILE, words)
        return True

    def remove_word(self, word):
        """Remove a word (any letter case). Return False if it is not listed."""
        target = (word or "").strip().casefold()
        words = self.taboo_words
        kept = [item for item in words if item["word"].casefold() != target]
        if len(kept) == len(words):
            return False
        json_store.write(TABOO_FILE, kept)
        return True
