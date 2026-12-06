"""Purchase flow: discount, balance, overdraft fine, stock, order and ledger (UC-07)."""

import threading
from typing import Protocol, TypedDict

from smart_bookstore.catalog import Book
from smart_bookstore.storage import JsonStore
from smart_bookstore.transactions.ledger import FINE, PURCHASE, Ledger
from smart_bookstore.transactions.order_history import Order, OrderHistory
from smart_bookstore.transactions.user_records import UserRecord, save_balance

FINE_CENTS = 100  # the $1 overdraft penalty


class AccountManagerLike(Protocol):
    """The one S1 AccountManager method this class calls."""

    def suspend_user(self, user_id: int, reason: str) -> bool: ...


class TierPolicyLike(Protocol):
    """The one S1 TierPolicy method this class calls."""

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

        If the price is more than the balance, the purchase still completes, the balance goes
        negative, a $1 fine is charged and the account is suspended (UC-07, UC-02).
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
        """Take the $1 fine off `user["balance_cents"]` and log it.

        This changes the `user` dict and the Ledger only. The caller saves the balance.
        """
        user["balance_cents"] -= FINE_CENTS
        self._ledger.record_entry(user["user_id"], FINE, FINE_CENTS, order_id)

    def _complete_purchase(self, user: UserRecord, book: Book) -> PurchaseResult:
        if user["status"] != "Active":
            return _rejected("Your account is suspended.")
        if book.get("is_active", True) is False or book["stock"] <= 0:
            return _rejected("This book is out of stock.")

        price = self.apply_discount(user, book["price_cents"])
        overdraft = user["balance_cents"] < price

        user["balance_cents"] -= price
        order = self._orders.add_order(
            {"user_id": user["user_id"], "book_id": book["book_id"], "price_paid_cents": price}
        )
        self._ledger.record_entry(user["user_id"], PURCHASE, price, order["order_id"])
        if overdraft:
            self.apply_overdraft_fine(user, order["order_id"])

        save_balance(self._store, user)
        self._decrement_stock(book)

        if self._tier_policy.check_upgrade(user["user_id"]):
            user["role"] = "VC"
        if overdraft:
            self._account_manager.suspend_user(user["user_id"], "negative balance")
            user["status"] = "Suspended"

        return {
            "ok": True,
            "message": _receipt_message(price, overdraft),
            "order": order,
            "price_paid_cents": price,
            "fine_cents": FINE_CENTS if overdraft else 0,
            "suspended": overdraft,
        }

    def _decrement_stock(self, book: Book) -> None:
        books: list[Book] = self._store.read("books", default=[])
        for record in books:
            if record["book_id"] == book["book_id"]:
                record["stock"] -= 1
                self._store.write("books", books)
                break
        book["stock"] -= 1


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
