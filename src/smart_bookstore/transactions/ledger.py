"""Record of every purchase, deposit and fine (design 1.5, file: ledger.json)."""

from datetime import UTC, date, datetime
from typing import Any, TypedDict

from smart_bookstore.storage import JsonStore

PURCHASE = "purchase"
DEPOSIT = "deposit"
FINE = "fine"
ENTRY_TYPES = (PURCHASE, DEPOSIT, FINE)

UserRecord = dict[str, Any]


class LedgerEntry(TypedDict):
    """A record in ledger.json. `amount_cents` is the change to the balance."""

    entry_id: int
    user_id: int
    order_id: int | None
    type: str
    amount_cents: int
    created_at: str


class Ledger:
    """Append-only list of balance changes."""

    def __init__(self, store: JsonStore) -> None:
        self._store = store

    def record_entry(
        self, user_id: int, type: str, amount: int, order_id: int | None = None
    ) -> LedgerEntry:
        """Add an entry. `amount` is a positive number of cents.

        The sign is applied here: purchases and fines are stored as negative amounts,
        deposits as positive (design section 3.4).
        """
        if type not in ENTRY_TYPES:
            raise ValueError(f"type must be one of {ENTRY_TYPES}, got {type!r}")
        if amount <= 0:
            raise ValueError("amount must be a positive number of cents")

        entries: list[LedgerEntry] = self._store.read("ledger", default=[])
        entry: LedgerEntry = {
            "entry_id": max((e["entry_id"] for e in entries), default=0) + 1,
            "user_id": user_id,
            "order_id": order_id,
            "type": type,
            "amount_cents": amount if type == DEPOSIT else -amount,
            "created_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        entries.append(entry)
        self._store.write("ledger", entries)
        return entry

    def save_balance(self, user: UserRecord) -> None:
        """Copy `user["balance"]` into the matching record in users.json.

        `balance` is the only users.json field S3 changes. The rest of the file belongs to S1.
        """
        users: list[UserRecord] = self._store.read("users", default=[])
        for record in users:
            if record["user_id"] == user["user_id"]:
                record["balance"] = user["balance"]
                self._store.write("users", users)
                return
        raise ValueError(f"No user with user_id {user['user_id']}.")

    def get_entries(self, period: str | None = None) -> list[LedgerEntry]:
        """Return entries in a period, oldest first.

        `period` looks like "2026-11-01/2026-11-30" (both days included). Days are in this
        computer's local time zone, so an evening purchase counts on the day it happened;
        `created_at` stays in UTC on disk. `None` returns every entry.
        """
        entries: list[LedgerEntry] = self._store.read("ledger", default=[])
        if period is None:
            return entries

        start, end = _parse_period(period)
        return [
            e
            for e in entries
            if start <= datetime.fromisoformat(e["created_at"]).astimezone().date() <= end
        ]


def _parse_period(period: str) -> tuple[date, date]:
    try:
        start_text, end_text = period.split("/")
        return date.fromisoformat(start_text), date.fromisoformat(end_text)
    except ValueError as exc:
        raise ValueError("period must look like 'YYYY-MM-DD/YYYY-MM-DD'") from exc
