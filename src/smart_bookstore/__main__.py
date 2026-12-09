"""Integrated app entry point: `uv run python -m smart_bookstore`.

Opens the single pywebview window and mounts the AppApi facade as its js_api, so
every subsystem is reachable under its namespace (`pywebview.api.auth.*`, etc.).

PLACEHOLDER SHELL: the HTML here is auth's registration flow, used only so the
window runs end to end today. The unified multi-subsystem UI is a team decision;
replace REGISTRATION_HTML with the shared shell when it exists.
"""

import webview

from smart_bookstore.app_api import AppApi
from smart_bookstore.auth.view import REGISTRATION_HTML


def main() -> None:
    api = AppApi()
    window = webview.create_window(
        "Smart Bookstore",
        html=REGISTRATION_HTML,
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
