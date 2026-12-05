import re

from . import TABOO_FILE, json_store


class ModerationFilter:
    def __init__(self):
        self.taboo_words = json_store.read(TABOO_FILE, [])

    # scan the comment check if exist the taboo word
    def scan_text(self, text):
        for item in self.taboo_words:
            word = item["word"]
            if re.search(r"\b" + re.escape(word) + r"\b", text, re.IGNORECASE):
                return True

        return False

    # scan the comment check how many taboo word
    def count_taboo(self, text):
        count = 0

        if not self.scan_text(text):
            return count

        for item in self.taboo_words:
            word = item["word"]
            matches = re.findall(
                r"\b" + re.escape(word) + r"\b",
                text,
                re.IGNORECASE
            )
            count += len(matches)

        return count

    # replace the taboo word with *
    def mask_words(self, text):
        for item in self.taboo_words:
            word = item["word"]
            pattern = r"\b" + re.escape(word) + r"\b"
            text = re.sub(pattern, "*", text, flags=re.IGNORECASE)

        return text