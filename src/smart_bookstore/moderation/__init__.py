"""S4: Content moderation and community reviews (owner: Bryant).
See docs/design/section1, 1.6."""

from pathlib import Path

from smart_bookstore.storage import JsonStore


# Package root directory
PACKAGE_ROOT = Path(__file__).resolve().parent.parent.parent.parent

# Data directory
DATA_ROOT = PACKAGE_ROOT / "data"

# Shared JSON storage
json_store = JsonStore(DATA_ROOT)

# JSON file names
REVIEW_FILE = "reviews"
TABOO_FILE = "taboo_words"
ORDER_LIST_FILE = "order_list"

# Initialize JSON files if they do not exist
for name in (REVIEW_FILE, TABOO_FILE, ORDER_LIST_FILE):
    if json_store.read(name) is None:
        json_store.write(name, [])