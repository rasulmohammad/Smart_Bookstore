import math
import re

import pytest

from smart_bookstore.rag_inventory import OllamaUnavailable
from smart_bookstore.storage import JsonStore

VOCABULARY = [
    "vip",
    "discount",
    "deposit",
    "balance",
    "fine",
    "overdraft",
    "suspended",
    "review",
    "taboo",
    "sign",
    "face",
    "voice",
    "revenue",
    "prune",
    "inventory",
    "bread",
    "recipe",
]


class FakeOllama:
    """Embeds text as word counts over VOCABULARY, and returns canned answers."""

    embed_model = "fake-embed"

    def __init__(self, answers=None):
        self.answers = list(answers or [])
        self.prompts = []
        self.embedded = []
        self.online = True

    def embed(self, text):
        if not self.online:
            raise OllamaUnavailable("offline")
        self.embedded.append(text)
        words = re.findall(r"[a-z]+", text.lower())
        return [float(words.count(w)) for w in VOCABULARY] + [0.01]

    def generate(self, prompt):
        if not self.online:
            raise OllamaUnavailable("offline")
        self.prompts.append(prompt)
        return self.answers.pop(0) if self.answers else "A generated answer."

    def is_available(self):
        return self.online


@pytest.fixture
def store(tmp_path):
    return JsonStore(tmp_path / "data")


@pytest.fixture
def ollama():
    return FakeOllama()


@pytest.fixture
def documents(tmp_path):
    root = tmp_path / "documents"
    files = {
        "public/guide.md": "# Store guide\n\n## Sign in\n\nSign in with your face and voice.",
        "customer/money.md": (
            "# Money\n\n## Deposit\n\nA deposit adds to your balance.\n\n"
            "## Overdraft\n\nAn overdraft costs a fine and your account is suspended."
        ),
        "vip/perks.md": "# VIP perks\n\nA VIP gets a 10% discount.",
        "admin/admin.md": "# Admin\n\nUse prune on the inventory page.",
        "README.md": "# Not indexed\n\nThis file sits outside the level folders.",
    }
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True)) / (
        math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    )
