"""Record of completed orders (design 1.5, file: orders.json)."""

from datetime import UTC, datetime
from typing import TypedDict

from smart_bookstore.storage import JsonStore


class NewOrder(TypedDict):
    """What the caller supplies. `add_order` fills in the rest."""

    user_id: int
    book_id: int
    price_paid_cents: int


class Order(TypedDict):
    """A record in orders.json. `price_paid_cents` is after any VC discount."""

    order_id: int
    user_id: int
    book_id: int
    price_paid_cents: int
    ordered_at: str


class OrderHistory:
    """Read and write completed orders."""

    def __init__(self, store: JsonStore) -> None:
        self._store = store

    def add_order(self, order: NewOrder) -> Order:
        """Save a new order and return it with its `order_id` and `ordered_at`."""
        orders: list[Order] = self._store.read("orders", default=[])
        saved: Order = {
            "order_id": max((o["order_id"] for o in orders), default=0) + 1,
            "user_id": order["user_id"],
            "book_id": order["book_id"],
            "price_paid_cents": order["price_paid_cents"],
            "ordered_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        orders.append(saved)
        self._store.write("orders", orders)
        return saved

    def get_orders(self, user_id: int) -> list[Order]:
        """Return every order placed by this user, oldest first."""
        orders: list[Order] = self._store.read("orders", default=[])
        return [o for o in orders if o["user_id"] == user_id]

    def has_purchased(self, user_id: int, book_id: int) -> bool:
        """Return True if this user has bought this book."""
        return any(o["book_id"] == book_id for o in self.get_orders(user_id))
