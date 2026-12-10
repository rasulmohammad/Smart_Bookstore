"""Admin CLI for the auth subsystem: delete an account, or make it a super-user.

Dev/demo utility. Removes a user and every record that references them through
the shared JsonStore, so after a delete that person no longer logs in and a demo
can start from scratch:

    uv run python -m smart_bookstore.auth.admin <name>
    uv run python -m smart_bookstore.auth.admin <name> --yes   # skip the prompt
    uv run python -m smart_bookstore.auth.admin <name> --make-su

Registration only creates Registered Customers, so `--make-su` is how the first
super-user is set up. It takes effect at that person's next sign-in.

The raw enrollment samples on disk (`face_samples/<id>`, `voice_samples/<id>`)
are left in place on purpose, so the material to re-enroll from is not lost.
Removing one user's index vectors does not touch any other user's, so the
remaining accounts match exactly as before.
"""

import argparse
import sys
from pathlib import Path

from smart_bookstore.storage import JsonStore

_DATA_DIR = Path(__file__).resolve().parents[3] / "data"

# Every store a user_id can appear in. Each row carries a "user_id" field, so the
# same filter clears them all. Sample files on disk are kept (see module docstring).
_USER_STORES = (
    "users",
    "biometric_profiles",
    "suspensions",
    "face_index",
    "voice_index",
    "auth_log",
    "badge_awards",
)


def delete_account(store: JsonStore, name: str) -> dict:
    """Delete the account named `name` and every record that references it.

    The name match is case-insensitive, like registration. Returns a summary
    `{"user_id": int, "removed": {store_name: count}}`. Raises ValueError if the
    name is blank, matches no account, or matches more than one.
    """
    target = (name or "").strip().casefold()
    if not target:
        raise ValueError("name is required")

    users = store.read("users", default=[])
    matches = [u for u in users if u["name"].casefold() == target]
    if not matches:
        raise ValueError(f"no account named {name!r}")
    if len(matches) > 1:
        ids = ", ".join(str(u["user_id"]) for u in matches)
        raise ValueError(f"{name!r} matches more than one account (ids: {ids})")

    user_id = matches[0]["user_id"]
    removed: dict[str, int] = {}
    for key in _USER_STORES:
        records = store.read(key, default=[])
        kept = [r for r in records if r.get("user_id") != user_id]
        if len(kept) != len(records):
            store.write(key, kept)
            removed[key] = len(records) - len(kept)
    return {"user_id": user_id, "removed": removed}


def make_su(store: JsonStore, name: str) -> int:
    """Give the account named `name` the SU role. Returns its user_id."""
    target = (name or "").strip().casefold()
    users = store.read("users", default=[])
    user = next((u for u in users if u["name"].casefold() == target), None)
    if user is None:
        raise ValueError(f"no account named {name!r}")
    user["role"] = "SU"
    store.write("users", users)
    return user["user_id"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage an auth account by name.")
    parser.add_argument("name", help="the account username")
    parser.add_argument("-y", "--yes", action="store_true", help="skip the confirmation prompt")
    parser.add_argument("--make-su", action="store_true", help="make it a super-user, not delete")
    args = parser.parse_args(argv)

    store = JsonStore(_DATA_DIR)
    users = store.read("users", default=[])
    match = next((u for u in users if u["name"].casefold() == args.name.strip().casefold()), None)
    if match is None:
        print(f"No account named {args.name!r} in {_DATA_DIR}/users.json")
        return 1

    if not args.yes:
        action = "Make super-user" if args.make_su else "Delete account"
        reply = input(f"{action} {match['name']!r} (id {match['user_id']})? [y/N] ")
        if reply.strip().lower() not in ("y", "yes"):
            print("Cancelled.")
            return 0

    if args.make_su:
        user_id = make_su(store, args.name)
        print(f"Account id {user_id} is now a super-user. Sign in again to see the SU screens.")
        return 0

    summary = delete_account(store, args.name)
    removed = summary["removed"]
    if removed:
        details = ", ".join(f"{key} {count}" for key, count in removed.items())
        print(f"Deleted account id {summary['user_id']}. Removed rows: {details}.")
    else:
        print(f"Deleted account id {summary['user_id']}. No records to remove.")
    print("Kept the raw sample folders (face_samples/, voice_samples/).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
