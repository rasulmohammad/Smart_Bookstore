from . import json_store, TABOO_FILE


class TabooWordManager:
    def __init__(self):
        self.taboo_words = json_store.read(TABOO_FILE, [])

    def get_taboo_word(self):
        res = []
        for item in self.taboo_words:
            res.append(item["word"])
        return res

    def add_word(self, word):
        next_taboo_id = max(
            (taboo_word["word_id"] for taboo_word in self.taboo_words),
            default=0
        ) + 1

        data = {
            "word_id": next_taboo_id,
            "word": word
        }

        self.taboo_words.append(data)

        json_store.write(TABOO_FILE, self.taboo_words)

        return True

    def remove_word(self, word):
        for item in self.taboo_words:
            if item["word"] == word:
                self.taboo_words.remove(item)

                json_store.write(TABOO_FILE, self.taboo_words)

                return True

        return False