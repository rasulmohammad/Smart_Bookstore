"""Transactions (S3) controller: the balance, purchase and finance logic exposed to the frontend.

This class holds no view code. It is mounted on the app-wide bridge under the `txn` namespace
(see `smart_bookstore.app_api.AppApi`), so the frontend calls it as
`pywebview.api.txn.<method>(...)`. Every method returns a JSON-serializable dict with an `ok`
boolean. On failure it carries `error`; on success it carries the data for the screen.

Money is always whole cents. The frontend converts to and from dollars.
IDs may arrive from JavaScript as numbers or strings, so they are converted to int here.
"""

import functools
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# Import S1's classes from their submodules, not the `auth` package, so S3 does
# not pull in the GUI controller's `cv2` dependency.
from smart_bookstore.auth.account_manager import AccountManager
from smart_bookstore.auth.tier_policy import TierPolicy
from smart_bookstore.storage import JsonStore
from smart_bookstore.transactions.deposit_service import DepositService
from smart_bookstore.transactions.finance_report import FinanceReport
from smart_bookstore.transactions.ledger import Ledger
from smart_bookstore.transactions.order_history import OrderHistory
from smart_bookstore.transactions.transaction_service import (
    AccountManagerLike,
    TierPolicyLike,
    TransactionService,
)

_DATA_DIR = Path(__file__).resolve().parents[3] / "data"
CUSTOMER_ROLES = ("RC", "VC")

Result = dict[str, Any]


def _fail(message: str) -> Result:
    return {"ok": False, "error": message}


def _describe(entry_type: str, title: str | None) -> str:
    """Return the text shown for a ledger entry in the history table."""
    if entry_type == "deposit":
        return "Deposit"
    if entry_type == "fine":
        return "Overdraft fine"
    return f"Purchase: {title}" if title else "Purchase"


def _to_int(value: object) -> int | None:
    """Return `value` as an int if it is an int or a string of digits, else None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def _safe(method: Callable[..., Result]) -> Callable[..., Result]:
    """Turn an unexpected data or value error into an `{"ok": False, ...}` result."""

    @functools.wraps(method)
    def wrapper(*args: Any, **kwargs: Any) -> Result:
        try:
            return method(*args, **kwargs)
        except KeyError as err:
            return _fail(f"A data file is missing the field {err}")
        except (ValueError, TypeError, OSError) as err:
            return _fail(str(err))

    return wrapper


class TransactionController:
    """Balance, deposits, purchases, history and the Super-User finance summary."""

    def __init__(
        self,
        data_dir: str | Path | None = None,
        account_manager: AccountManagerLike | None = None,
        tier_policy: TierPolicyLike | None = None,
    ):
        self._store = JsonStore(data_dir if data_dir is not None else _DATA_DIR)
        self._ledger = Ledger(self._store)
        self._deposits = DepositService(self._ledger)
        self._report = FinanceReport(self._ledger)
        # Default to S1's real AccountManager and TierPolicy; callers (tests, the
        # app bridge) may still inject their own. TierPolicy and the purchase flow
        # share one OrderHistory.
        orders = OrderHistory(self._store)
        self._service = TransactionService(
            self._store,
            self._ledger,
            orders,
            account_manager if account_manager is not None else AccountManager(self._store),
            tier_policy if tier_policy is not None else TierPolicy(self._store, orders),
        )

    @_safe
    def get_balance(self, user_id: int | str) -> Result:
        """Return the user's balance in cents, plus role and status."""
        user = self._find_user(user_id)
        if user is None:
            return _fail("User not found.")
        return {
            "ok": True,
            "balance": user["balance"],
            "role": user["role"],
            "status": user["status"],
        }

    @_safe
    def deposit(self, user_id: int | str, amount_cents: int | str) -> Result:
        """Add `amount_cents` to the balance. A suspended user may deposit (UC-08)."""
        user = self._find_user(user_id)
        if user is None:
            return _fail("User not found.")
        if user["role"] not in CUSTOMER_ROLES:
            return _fail("Only customers can make deposits.")

        amount = _to_int(amount_cents)
        if amount is None or not self._deposits.deposit(user, amount):
            return _fail("Enter a deposit amount greater than zero.")

        if user["status"] == "Suspended" and user["balance"] > 0:
            self._notify_reinstate_ready(user)
        return {"ok": True, "balance": user["balance"], "status": user["status"]}

    def _notify_reinstate_ready(self, user: dict[str, Any]) -> None:
        """Event A (root AGENTS.md Section 4): tell the SU a suspended user is above $0.

        Saves one open notification per user in notifications.json. The SU's Notifications
        screen reads it, and S1 closes it when the account is reinstated.
        """
        notes: list[dict[str, Any]] = self._store.read("notifications", default=[])
        if any(n["user_id"] == user["user_id"] and n.get("resolved_at") is None for n in notes):
            return
        notes.append(
            {
                "notification_id": max((n["notification_id"] for n in notes), default=0) + 1,
                "user_id": user["user_id"],
                "type": "reinstate_ready",
                "created_at": datetime.now(UTC).isoformat(),
                "resolved_at": None,
                "resolved_by": None,
            }
        )
        self._store.write("notifications", notes)

    @_safe
    def purchase(self, user_id: int | str, book_id: int | str) -> Result:
        """Buy one copy of a book (UC-07). An overdraft still succeeds, with `suspended` True."""
        user = self._find_user(user_id)
        if user is None:
            return _fail("User not found.")
        if user["role"] not in CUSTOMER_ROLES:
            return _fail("Only customers can purchase books.")

        book_number = _to_int(book_id)
        books: list[dict[str, Any]] = self._store.read("books", default=[])
        book = next((b for b in books if b["book_id"] == book_number), None)
        if book is None:
            return _fail("Book not found.")

        result = self._service.purchase_book(user, book)  # type: ignore[arg-type]
        if not result["ok"]:
            return _fail(result["message"])
        return {
            "ok": True,
            "message": result["message"],
            "order": result["order"],
            "price_paid_cents": result["price_paid_cents"],
            "fine_cents": result["fine_cents"],
            "suspended": result["suspended"],
            "balance": user["balance"],
        }

    @_safe
    def get_history(self, user_id: int | str) -> Result:
        """Return the user's ledger entries, newest first, each with a `description`."""
        user_number = _to_int(user_id)
        if user_number is None:
            return _fail("Invalid user ID.")

        orders: list[dict[str, Any]] = self._store.read("orders", default=[])
        books: list[dict[str, Any]] = self._store.read("books", default=[])
        book_by_order = {o["order_id"]: o["book_id"] for o in orders}
        title_by_book = {b["book_id"]: b["title"] for b in books}

        entries = []
        for entry in self._ledger.get_entries():
            if entry["user_id"] != user_number:
                continue
            title = title_by_book.get(book_by_order.get(entry["order_id"]))
            entries.append({**entry, "description": _describe(entry["type"], title)})
        return {"ok": True, "entries": list(reversed(entries))}

    @_safe
    def finance_summary(self, user_id: int | str, period: str | None = None) -> Result:
        """Return revenue and fines in cents. Super-User only.

        `period` looks like "2026-11-01/2026-11-30"; leave it out for all time.
        """
        user = self._find_user(user_id)
        if user is None:
            return _fail("User not found.")
        if user["role"] != "SU":
            return _fail("Access Denied: Financial reports reserved for Administrator")
        summary = self._report.build_summary(period or None)
        return {
            "ok": True,
            "revenue_cents": summary["revenue_cents"],
            "fines_cents": summary["fines_cents"],
        }

    def _find_user(self, user_id: object) -> dict[str, Any] | None:
        user_number = _to_int(user_id)
        users: list[dict[str, Any]] = self._store.read("users", default=[])
        return next((u for u in users if u["user_id"] == user_number), None)
