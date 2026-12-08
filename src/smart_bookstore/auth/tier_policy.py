"""VIP tier policy (design 1.3 / 4.1, class TierPolicy).

Checks the VIP rule after a purchase and promotes a Registered Customer (RC) to
VIP Customer (VC). The rule (root AGENTS.md Section 4): more than 3 purchases or
more than $200 spent. A user marked `demoted` is never auto-promoted again.

Spending is summed in cents from the user's orders (`price_paid_cents` in S3's
OrderHistory), so $200 is 20000 cents. TierPolicy reaches OrderHistory through the
`OrderHistoryLike` protocol (root AGENTS.md Section 3), so S1 does not import S3.
"""

from typing import Protocol

from smart_bookstore.storage import JsonStore

VIP_MIN_PURCHASES = 3  # "more than 3": strictly greater
VIP_MIN_SPEND_CENTS = 20000  # "more than $200": strictly greater


class OrderHistoryLike(Protocol):
    """The one S3 OrderHistory method TierPolicy calls (root AGENTS.md Section 3)."""

    def get_orders(self, user_id: int) -> list: ...


class TierPolicy:
    """Promote an RC to VC when the VIP rule is met."""

    def __init__(self, store: JsonStore, orders: OrderHistoryLike) -> None:
        self._store = store
        self._orders = orders

    def check_upgrade(self, user_id: int) -> bool:
        """Promote the user to VC if they pass the VIP rule. True if promoted.

        Skips a user who is unknown, not an RC, or marked `demoted`.
        """
        user = self._find_user(user_id)
        if user is None or user["role"] != "RC" or user.get("demoted"):
            return False
        orders = self._orders.get_orders(user_id)
        total_cents = sum(order["price_paid_cents"] for order in orders)
        if len(orders) > VIP_MIN_PURCHASES or total_cents > VIP_MIN_SPEND_CENTS:
            return self.promote_to_vip(user_id)
        return False

    def promote_to_vip(self, user_id: int) -> bool:
        """Change an RC to VC and save it. Returns False if the user is unknown."""
        users = self._store.read("users", default=[])
        user = next((u for u in users if u["user_id"] == user_id), None)
        if user is None:
            return False
        user["role"] = "VC"
        self._store.write("users", users)
        return True

    def _find_user(self, user_id: int) -> dict | None:
        users = self._store.read("users", default=[])
        return next((u for u in users if u["user_id"] == user_id), None)
