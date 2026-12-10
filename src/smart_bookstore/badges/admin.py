"""Demo and test CLI: take a badge away from a customer.

    uv run python -m smart_bookstore.badges.admin <username> <badge>

`<badge>` is the slug (`fresh-ink`) or the name (`"Fresh Ink"`). If the customer still
meets the rule, the app awards the badge again at its next check and shows the pop-up.
"""

import argparse
import sys
from pathlib import Path

from smart_bookstore.badges.service import BADGES, BadgeService
from smart_bookstore.storage import JsonStore

_DATA_DIR = Path(__file__).resolve().parents[3] / "data"


def main(argv: list[str] | None = None, *, store: JsonStore | None = None) -> int:
    parser = argparse.ArgumentParser(description="Remove a badge from a customer.")
    parser.add_argument("username")
    parser.add_argument("badge", help="badge slug or name")
    args = parser.parse_args(argv)
    store = JsonStore(_DATA_DIR) if store is None else store

    wanted = args.badge.strip().casefold()
    badge = next((b for b in BADGES if wanted in (b.slug, b.name.casefold())), None)
    if badge is None:
        print(f"No badge {args.badge!r}. Choose one of: {', '.join(b.slug for b in BADGES)}")
        return 1

    name = args.username.strip().casefold()
    users = store.read("users", default=[])
    user = next((u for u in users if u["name"].casefold() == name), None)
    if user is None:
        print(f"No account named {args.username!r}.")
        return 1

    service = BadgeService(store)
    if not service.remove_badge(user["user_id"], badge.slug):
        print(f"{user['name']} does not have {badge.name}.")
        return 1
    print(f"Removed {badge.name} from {user['name']}.")
    if service.progress(user["user_id"])[badge.slug] >= badge.target:
        print("They still meet the rule, so it will be awarded again at the app's next check.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
