"""Integrated app entry point: `uv run python -m smart_bookstore`.

Opens the single pywebview window and mounts the AppApi facade as its js_api, so
every subsystem is reachable under its namespace (`pywebview.api.auth.*`, etc.).

The window combines the existing Login and Home shell with the catalog, balance and
assistant, badges and moderation screens.
"""

import webview

from smart_bookstore.app_api import AppApi
from smart_bookstore.auth.view import REGISTRATION_HTML
from smart_bookstore.badges.view import BADGES_HTML
from smart_bookstore.catalog.view import CATALOG_HTML
from smart_bookstore.moderation.review_form import REVIEW_FORM_HTML
from smart_bookstore.moderation.view import MODERATION_HTML
from smart_bookstore.rag_inventory.view import RAG_HTML
from smart_bookstore.transactions.view import BALANCE_HTML

# Order matters: balance, review and badge code all hook into the catalog's elements.
_SCREENS = (
    f"{CATALOG_HTML}\n{BALANCE_HTML}\n{REVIEW_FORM_HTML}\n{BADGES_HTML}\n"
    f"{RAG_HTML}\n{MODERATION_HTML}"
)
APP_HTML = REGISTRATION_HTML.replace("</body>", f"{_SCREENS}\n</body>", 1)


def main() -> None:
    api = AppApi()
    window = webview.create_window(
        "Smart Bookstore",
        html=APP_HTML,
        js_api=api,
        width=1120,
        height=760,
        min_size=(880, 620),
    )
    # Release the camera and drop the session when the window closes, so an
    # interrupted login never leaks the camera or a half-open session.
    window.events.closed += api.auth.shutdown
    webview.start()


if __name__ == "__main__":
    main()
