"""Account status and standing (design 1.3, class AccountManager).

Reads and writes User records in `users.json` and Suspension records in
`suspensions.json`, both through the shared JsonStore. Other subsystems call
`suspend_user` (S3) and `add_warning` (S4); see the repo root AGENTS.md Section 3.
"""

from datetime import UTC, datetime

from smart_bookstore.storage import JsonStore


class AccountManager:
    """Suspend, reinstate, warn, and demote user accounts."""

    def __init__(self, store: JsonStore) -> None:
        self._store = store

    def check_status(self, user_id: int) -> str | None:
        """Return the account status ("Active" / "Suspended"), or None if unknown."""
        user = self._find_user(user_id)
        return user["status"] if user is not None else None

    def suspend_user(self, user_id: int, reason: str) -> bool:
        """Suspend an account and record the reason. Returns False if unknown.

        If the account is already suspended, the reason is added to its open
        Suspension record instead of opening a second one.
        """
        users = self._store.read("users", default=[])
        user = next((u for u in users if u["user_id"] == user_id), None)
        if user is None:
            return False

        if user["status"] == "Suspended":
            self._append_reason(user_id, reason)
        else:
            user["status"] = "Suspended"
            self._store.write("users", users)
            self._open_suspension(user_id, reason)
        return True

    def reinstate_user(self, user_id: int, by_user_id: int) -> bool:
        """Restore a suspended account whose balance is above $0 (SU action).

        Records `by_user_id` (the SU performing the action) on the Suspension
        record, resets warnings to 0, and closes the open record. Returns False
        if the user is unknown, not suspended, or the balance is not positive.
        """
        users = self._store.read("users", default=[])
        user = next((u for u in users if u["user_id"] == user_id), None)
        if user is None or user["status"] != "Suspended":
            return False
        if user["balance"] <= 0:
            return False

        user["status"] = "Active"
        user["warnings"] = 0
        self._store.write("users", users)
        self._close_suspension(user_id, by_user_id)
        return True

    def add_warning(self, user_id: int) -> bool:
        """Add one warning, then demote a VC or suspend an RC past 2 warnings.

        Returns False if the user is unknown.
        """
        users = self._store.read("users", default=[])
        user = next((u for u in users if u["user_id"] == user_id), None)
        if user is None:
            return False

        user["warnings"] += 1
        role = user["role"]
        warnings = user["warnings"]
        self._store.write("users", users)

        if role == "VC":
            self.demote_user(user_id)
        elif role == "RC" and warnings > 2:
            self.suspend_user(user_id, "More than 2 warnings")
        return True

    def demote_user(self, user_id: int) -> bool:
        """Change a VC back to RC and block automatic re-promotion.

        Returns False if the user is unknown or is not a VC.
        """
        users = self._store.read("users", default=[])
        user = next((u for u in users if u["user_id"] == user_id), None)
        if user is None or user["role"] != "VC":
            return False

        user["role"] = "RC"
        user["demoted"] = True
        self._store.write("users", users)
        return True

    # internals

    def _find_user(self, user_id: int) -> dict | None:
        users = self._store.read("users", default=[])
        return next((u for u in users if u["user_id"] == user_id), None)

    def _open_suspension(self, user_id: int, reason: str) -> None:
        records = self._store.read("suspensions", default=[])
        records.append(
            {
                "suspension_id": max((r["suspension_id"] for r in records), default=0) + 1,
                "user_id": user_id,
                "reason": reason,
                "suspended_at": _now(),
                "reinstated_at": None,
                # Set to the SU's id by reinstate_user when the account is restored.
                "reinstated_by": None,
            }
        )
        self._store.write("suspensions", records)

    def _append_reason(self, user_id: int, reason: str) -> None:
        records = self._store.read("suspensions", default=[])
        rec = self._open_record(records, user_id)
        if rec is None:
            self._open_suspension(user_id, reason)
            return
        rec["reason"] = f"{rec['reason']}; {reason}"
        self._store.write("suspensions", records)

    def _close_suspension(self, user_id: int, by_user_id: int) -> None:
        records = self._store.read("suspensions", default=[])
        rec = self._open_record(records, user_id)
        if rec is None:
            return
        rec["reinstated_at"] = _now()
        rec["reinstated_by"] = by_user_id
        self._store.write("suspensions", records)

    @staticmethod
    def _open_record(records: list[dict], user_id: int) -> dict | None:
        """The user's unresolved Suspension record (reinstated_at is None), if any."""
        return next(
            (r for r in records if r["user_id"] == user_id and r["reinstated_at"] is None),
            None,
        )


def _now() -> str:
    return datetime.now(UTC).isoformat()
