"""Standalone auth demo: `uv run python -m smart_bookstore.auth.app`.

Runs only the auth subsystem in its own window for development. It mounts the
same AppApi facade as the integrated app, so the frontend namespace
(`pywebview.api.auth.*`) and the registration HTML are identical to what
`smart_bookstore.__main__` uses. The logic lives in `controller.AuthController`;
the screens live in `view.REGISTRATION_HTML`.

Camera permission is a one-time setup; see `controller` module docstring.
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
