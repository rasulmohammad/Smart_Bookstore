import re

from . import TABOO_FILE, json_store


def _pattern(word):
    """Match the whole word, even when it starts or ends with a symbol (for example `a$$`)."""
    return r"(?<!\w)" + re.escape(word) + r"(?!\w)"


class ModerationFilter:
    """Find and mask taboo words. The list is read on every call, so SU edits apply at once."""

    @property
    def taboo_words(self):
        return json_store.read(TABOO_FILE, [])

    def scan_text(self, text):
        """Return True if the text holds at least one taboo word."""
        return any(
            re.search(_pattern(item["word"]), text, re.IGNORECASE) for item in self.taboo_words
        )

    def count_taboo(self, text):
        """Return how many taboo words the text holds, counting each use."""
        return sum(
            len(re.findall(_pattern(item["word"]), text, re.IGNORECASE))
            for item in self.taboo_words
        )

    def mask_words(self, text):
        """Replace each taboo word with one `*` per character."""
        for item in self.taboo_words:
            text = re.sub(
                _pattern(item["word"]),
                lambda match: "*" * len(match.group(0)),
                text,
                flags=re.IGNORECASE,
            )
        return text
