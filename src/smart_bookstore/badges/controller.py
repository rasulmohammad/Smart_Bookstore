"""Badge calls for the webview, under `pywebview.api.badges`."""

from base64 import b64encode
from collections.abc import Callable
from pathlib import Path

from smart_bookstore.badges.service import BADGES, BadgeService
from smart_bookstore.storage import JsonStore

_ROOT = Path(__file__).resolve().parents[3]
IMAGE_DIR = _ROOT / "public" / "badges"


class BadgeController:
    """Serve the signed-in customer's badges. The user comes from the session, not the page."""

    def __init__(
        self,
        *,
        current_user_id: Callable[[], int | None],
        store: JsonStore | None = None,
    ) -> None:
        self._store = JsonStore(_ROOT / "data") if store is None else store
        self._current_user_id = current_user_id
        self._service = BadgeService(self._store)

    def list_badges(self) -> dict:
        """Return all badges with progress, and the slugs earned since the last call."""
        user_id = self._current_user_id()
        users = self._store.read("users", default=[])
        if not any(u["user_id"] == user_id and u["role"] in ("RC", "VC") for u in users):
            return {"ok": False, "error": "Badges are for members and VIP customers."}
        badges = self._service.get_badges(user_id)
        return {"ok": True, "badges": badges, "new": [b["slug"] for b in badges if b["new"]]}

    def images(self) -> dict:
        """Return the badge art as data URIs. The page cannot load files by path."""
        images = {}
        for badge in BADGES:
            path = IMAGE_DIR / f"{badge.slug}.png"
            if path.is_file():
                encoded = b64encode(path.read_bytes()).decode("ascii")
                images[badge.slug] = f"data:image/png;base64,{encoded}"
        return {"ok": True, "images": images}
