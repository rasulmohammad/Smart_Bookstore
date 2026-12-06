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
from pathlib import Path
from typing import Any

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


class _UnwiredAccounts(AccountManagerLike, TierPolicyLike):
    """Stand-in until S1's AccountManager and TierPolicy exist.

    It marks a user Suspended in users.json and never promotes anyone.
    """

    def __init__(self, store: JsonStore):
        self._store = store

    def suspend_user(self, user_id: int, reason: str) -> bool:
        users: list[dict[str, Any]] = self._store.read("users", default=[])
        for user in users:
            if user["user_id"] == user_id:
                user["status"] = "Suspended"
                self._store.write("users", users)
                return True
        return False

    @staticmethod
    def check_upgrade(user_id: int) -> bool:
        return False


def _fail(message: str) -> Result:
    return {"ok": False, "error": message}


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
        self._deposits = DepositService(self._store, self._ledger)
        self._report = FinanceReport(self._ledger)
        # TODO: pass S1's AccountManager and TierPolicy from AppApi once they exist.
        unwired = _UnwiredAccounts(self._store)
        self._service = TransactionService(
            self._store,
            self._ledger,
            OrderHistory(self._store),
            account_manager if account_manager is not None else unwired,
            tier_policy if tier_policy is not None else unwired,
        )

    @_safe
    def get_balance(self, user_id: int | str) -> Result:
        """Return the user's balance in cents, plus role and status."""
        user = self._find_user(user_id)
        if user is None:
            return _fail("User not found.")
        return {
            "ok": True,
            "balance_cents": user["balance_cents"],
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

        return {"ok": True, "balance_cents": user["balance_cents"], "status": user["status"]}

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
            "balance_cents": user["balance_cents"],
            "role": user["role"],
        }

    @_safe
    def get_history(self, user_id: int | str) -> Result:
        """Return the user's ledger entries, newest first."""
        user_number = _to_int(user_id)
        if user_number is None:
            return _fail("Invalid user ID.")
        entries = [e for e in self._ledger.get_entries() if e["user_id"] == user_number]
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
