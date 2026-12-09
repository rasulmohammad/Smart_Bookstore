"""VIP tier policy (S1 TierPolicy): promote an RC to VC after a purchase.

The rule (root AGENTS.md Section 4): more than 3 purchases or more than $200
spent, and a demoted user is never auto-promoted. Spending is summed in cents
from the user's orders, so $200 is 20000 cents. A small fake stands in for S3's
OrderHistory, like the S3 tests use fakes for S1.
"""

import pytest

from smart_bookstore.auth.tier_policy import VIP_MIN_SPEND_CENTS, TierPolicy
from smart_bookstore.storage import JsonStore


class FakeOrders:
    """Stand-in for S3's OrderHistory: returns this user's order dicts."""

    def __init__(self, orders):
        self._orders = orders

    def get_orders(self, user_id):
        return [o for o in self._orders if o["user_id"] == user_id]


@pytest.fixture
def store(tmp_path):
    return JsonStore(tmp_path)


def _add_user(store, user_id=1, role="RC", demoted=False):
    users = store.read("users", default=[])
    users.append(
        {
            "user_id": user_id,
            "name": f"user{user_id}",
            "role": role,
            "status": "Active",
            "balance": 0,
            "warnings": 0,
            "demoted": demoted,
            "created_at": "2026-01-01T00:00:00Z",
        }
    )
    store.write("users", users)


def _orders(user_id, count, each_cents):
    return [{"user_id": user_id, "price_paid_cents": each_cents} for _ in range(count)]


def test_promotes_on_more_than_three_purchases(store):
    _add_user(store, 1)
    policy = TierPolicy(store, FakeOrders(_orders(1, count=4, each_cents=100)))

    assert policy.check_upgrade(1) is True
    assert store.read("users")[0]["role"] == "VC"


def test_promotes_on_more_than_200_dollars_spent(store):
    _add_user(store, 1)
    # One order just over $200 (20000 cents), only 1 purchase.
    policy = TierPolicy(store, FakeOrders(_orders(1, count=1, each_cents=VIP_MIN_SPEND_CENTS + 1)))

    assert policy.check_upgrade(1) is True
    assert store.read("users")[0]["role"] == "VC"


def test_no_promotion_at_the_boundary(store):
    # Exactly 3 purchases and exactly $200: the rule is "more than", so no promotion.
    _add_user(store, 1)
    policy = TierPolicy(store, FakeOrders(_orders(1, count=3, each_cents=VIP_MIN_SPEND_CENTS // 3)))

    assert policy.check_upgrade(1) is False
    assert store.read("users")[0]["role"] == "RC"


def test_demoted_user_is_never_auto_promoted(store):
    _add_user(store, 1, demoted=True)
    policy = TierPolicy(store, FakeOrders(_orders(1, count=10, each_cents=100000)))

    assert policy.check_upgrade(1) is False
    assert store.read("users")[0]["role"] == "RC"


def test_non_rc_is_not_promoted(store):
    _add_user(store, 1, role="VC")
    policy = TierPolicy(store, FakeOrders(_orders(1, count=10, each_cents=100000)))

    assert policy.check_upgrade(1) is False


def test_unknown_user_returns_false(store):
    policy = TierPolicy(store, FakeOrders([]))
    assert policy.check_upgrade(999) is False
    assert policy.promote_to_vip(999) is False


def test_promote_to_vip_sets_role(store):
    _add_user(store, 1)
    assert TierPolicy(store, FakeOrders([])).promote_to_vip(1) is True
    assert store.read("users")[0]["role"] == "VC"
