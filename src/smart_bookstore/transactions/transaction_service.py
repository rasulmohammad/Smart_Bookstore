"""Purchase flow: discount, balance, overdraft fine, stock, order and ledger (UC-07)."""

import threading
from typing import Protocol, TypedDict

from smart_bookstore.catalog import Book
from smart_bookstore.storage import JsonStore
from smart_bookstore.transactions.ledger import FINE, PURCHASE, Ledger, UserRecord
from smart_bookstore.transactions.order_history import Order, OrderHistory

FINE_CENTS = 100  # the $1 overdraft penalty


class AccountManagerLike(Protocol):
    """The one S1 AccountManager method this class calls.

    `suspend_user` saves the new status to users.json itself.
    """

    def suspend_user(self, user_id: int, reason: str) -> bool: ...


class TierPolicyLike(Protocol):
    """The one S1 TierPolicy method this class calls.

    `check_upgrade` saves a promotion to users.json itself (design 4.1, `promote_to_vip`) and
    returns True only if the user was promoted. This class never writes `role`.
    """

    def check_upgrade(self, user_id: int) -> bool: ...


class PurchaseResult(TypedDict):
    """What the screen needs to show the receipt or the error."""

    ok: bool
    message: str
    order: Order | None
    price_paid_cents: int
    fine_cents: int
    suspended: bool


class TransactionService:
    """Carry out a purchase. One purchase writes the JSON files at a time."""

    def __init__(
        self,
        store: JsonStore,
        ledger: Ledger,
        order_history: OrderHistory,
        account_manager: AccountManagerLike,
        tier_policy: TierPolicyLike,
    ):
        self._store = store
        self._ledger = ledger
        self._orders = order_history
        self._account_manager = account_manager
        self._tier_policy = tier_policy
        self._lock = threading.Lock()  # the "JSON store lock" token in the UC-07 Petri net

    def purchase_book(self, user: UserRecord, book: Book) -> PurchaseResult:
        """Buy one copy of `book` for `user`.

        The book's price and stock are read from books.json, which is the source of truth,
        so a stale `book` dict cannot change what is charged. If the price is more than the
        balance, the purchase still completes, the balance goes negative, a $1 fine is
        charged and the account is suspended (UC-07, UC-02).

        Only `user["balance"]` is changed in the `user` dict. Promotion and suspension are done
        by S1 and saved to users.json, so `user["role"]` and `user["status"]` can be out of date
        afterwards.
        """
        with self._lock:
            result = self._complete_purchase(user, book)
        return result

    @staticmethod
    def apply_discount(user: UserRecord, price: int) -> int:
        """Return the price in cents after the 10% VC discount (rounded to the nearest cent)."""
        if user["role"] == "VC":
            return (price * 9 + 5) // 10
        return price

    def apply_overdraft_fine(self, user: UserRecord, order_id: int | None = None) -> None:
        """Take the $1 fine off `user["balance"]` and log it.

        This changes the `user` dict and the Ledger only. The caller saves the balance.
        """
        user["balance"] -= FINE_CENTS
        self._ledger.record_entry(user["user_id"], FINE, FINE_CENTS, order_id)

    def _complete_purchase(self, user: UserRecord, book: Book) -> PurchaseResult:
        if user["status"] != "Active":
            return _rejected("Your account is suspended.")

        # Read books.json once. The same list is written back after the sale, so the copy we
        # check and the copy we change can never differ.
        books: list[Book] = self._store.read("books", default=[])
        stored = next((b for b in books if b["book_id"] == book["book_id"]), None)
        if stored is None:
            return _rejected("Book not found.")
        if stored.get("is_active", True) is False or stored["stock"] <= 0:
            return _rejected("This book is out of stock.")

        price = self.apply_discount(user, stored["price_cents"])
        overdraft = user["balance"] < price

        user["balance"] -= price
        order = self._orders.add_order(
            {"user_id": user["user_id"], "book_id": stored["book_id"], "price_paid_cents": price}
        )
        self._ledger.record_entry(user["user_id"], PURCHASE, price, order["order_id"])
        if overdraft:
            self.apply_overdraft_fine(user, order["order_id"])

        self._ledger.save_balance(user)
        stored["stock"] -= 1
        self._store.write("books", books)
        book["stock"] = stored["stock"]

        # `role` and `status` belong to S1: ask S1 to change them and never touch them here.
        # The balance is saved above first, so S1's read-modify-write keeps the new balance.
        # After this, re-read users.json if you need the current role or status.
        self._tier_policy.check_upgrade(user["user_id"])
        if overdraft:
            self._account_manager.suspend_user(user["user_id"], "negative balance")

        return {
            "ok": True,
            "message": _receipt_message(price, overdraft),
            "order": order,
            "price_paid_cents": price,
            "fine_cents": FINE_CENTS if overdraft else 0,
            "suspended": overdraft,
        }


def _rejected(message: str) -> PurchaseResult:
    return {
        "ok": False,
        "message": message,
        "order": None,
        "price_paid_cents": 0,
        "fine_cents": 0,
        "suspended": False,
    }


def _receipt_message(price: int, overdraft: bool) -> str:
    text = f"Purchase complete: ${price / 100:.2f}."
    if overdraft:
        text += (
            " Your balance went below $0, a $1.00 fine was charged and your account is suspended."
        )
    return text
