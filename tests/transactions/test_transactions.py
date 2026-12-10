"""All tests for the transactions subsystem (S3).

Covers Ledger, OrderHistory, DepositService, FinanceReport, TransactionService and
TransactionController, plus one end-to-end scenario at the bottom.

Run from the project root:
    uv run pytest tests/transactions/test_transactions.py -v
"""

import re
from pathlib import Path

import pytest

from smart_bookstore.auth.view import REGISTRATION_HTML
from smart_bookstore.catalog.view import CATALOG_HTML
from smart_bookstore.storage import JsonStore
from smart_bookstore.transactions import (
    DepositService,
    FinanceReport,
    Ledger,
    OrderHistory,
    TransactionService,
)
from smart_bookstore.transactions.controller import TransactionController
from smart_bookstore.transactions.view import BALANCE_HTML

SRC = Path(__file__).resolve().parents[2] / "src" / "smart_bookstore"

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


class FakeAccountManager:
    """Stands in for S1's AccountManager and remembers who was suspended."""

    def __init__(self):
        self.suspended = []

    def suspend_user(self, user_id, reason):
        self.suspended.append((user_id, reason))
        return True


class FakeTierPolicy:
    """Stands in for S1's TierPolicy. `promotes` decides what check_upgrade returns."""

    def __init__(self, promotes=False):
        self.promotes = promotes
        self.checked = []

    def check_upgrade(self, user_id):
        self.checked.append(user_id)
        return self.promotes


def make_user(user_id=1, role="RC", balance=5000, status="Active"):
    return {
        "user_id": user_id,
        "name": f"user{user_id}",
        "role": role,
        "status": status,
        "balance": balance,
    }


def make_book(book_id=10, price_cents=2000, stock=3):
    return {"book_id": book_id, "title": "Dune", "price_cents": price_cents, "stock": stock}


# ---------------------------------------------------------------------------
# Ledger
# ---------------------------------------------------------------------------


@pytest.fixture
def ledger(tmp_path):
    return Ledger(JsonStore(tmp_path))


def test_ledger_stores_purchases_and_fines_as_negative_and_deposits_as_positive(ledger):
    purchase = ledger.record_entry(1, "purchase", 1500, order_id=7)
    fine = ledger.record_entry(1, "fine", 100, order_id=7)
    deposit = ledger.record_entry(1, "deposit", 5000)

    assert purchase["amount_cents"] == -1500
    assert fine["amount_cents"] == -100
    assert deposit["amount_cents"] == 5000
    assert deposit["order_id"] is None


def test_ledger_gives_each_entry_the_next_id(ledger):
    first = ledger.record_entry(1, "deposit", 100)
    second = ledger.record_entry(2, "deposit", 100)

    assert (first["entry_id"], second["entry_id"]) == (1, 2)


@pytest.mark.parametrize(("entry_type", "amount"), [("refund", 100), ("deposit", 0), ("fine", -5)])
def test_ledger_rejects_bad_type_or_amount(ledger, entry_type, amount):
    with pytest.raises(ValueError):
        ledger.record_entry(1, entry_type, amount)


def test_ledger_timestamp_is_utc_ending_in_z(ledger):
    entry = ledger.record_entry(1, "deposit", 100)

    assert entry["created_at"].endswith("Z")
    assert len(entry["created_at"]) == len("2026-11-24T20:30:00Z")


def test_ledger_get_entries_without_period_returns_everything(ledger):
    ledger.record_entry(1, "deposit", 100)
    ledger.record_entry(1, "deposit", 200)

    assert len(ledger.get_entries()) == 2


def test_ledger_get_entries_includes_both_end_days_and_reads_z_and_offset_times(tmp_path):
    store = JsonStore(tmp_path)
    days = ["2026-10-31", "2026-11-01", "2026-11-30", "2026-12-01"]
    store.write(
        "ledger",
        [
            {
                "entry_id": i,
                "user_id": 1,
                "order_id": None,
                "type": "deposit",
                "amount_cents": 100,
                "created_at": f"{day}T09:00:00Z" if i % 2 else f"{day}T09:00:00+00:00",
            }
            for i, day in enumerate(days, start=1)
        ],
    )

    entries = Ledger(store).get_entries("2026-11-01/2026-11-30")

    assert [e["entry_id"] for e in entries] == [2, 3]


def test_ledger_get_entries_rejects_a_badly_formed_period(ledger):
    with pytest.raises(ValueError):
        ledger.get_entries("November")


def test_ledger_save_balance_updates_only_the_balance_of_that_user(tmp_path):
    store = JsonStore(tmp_path)
    store.write("users", [make_user(1, balance=100), make_user(2, balance=200)])

    Ledger(store).save_balance({"user_id": 1, "name": "changed", "balance": 900})

    users = store.read("users")
    assert users[0] == make_user(1, balance=900)
    assert users[1]["balance"] == 200


def test_ledger_save_balance_for_an_unknown_user_raises(tmp_path):
    store = JsonStore(tmp_path)
    store.write("users", [])

    with pytest.raises(ValueError):
        Ledger(store).save_balance({"user_id": 9, "balance": 0})


# ---------------------------------------------------------------------------
# OrderHistory
# ---------------------------------------------------------------------------


@pytest.fixture
def orders(tmp_path):
    return OrderHistory(JsonStore(tmp_path))


def test_order_history_add_order_fills_in_id_and_time(orders):
    saved = orders.add_order({"user_id": 1, "book_id": 10, "price_paid_cents": 1550})

    assert saved["order_id"] == 1
    assert saved["price_paid_cents"] == 1550
    assert saved["ordered_at"].endswith("Z")


def test_order_history_get_orders_returns_only_that_users_orders(orders):
    orders.add_order({"user_id": 1, "book_id": 10, "price_paid_cents": 100})
    orders.add_order({"user_id": 2, "book_id": 11, "price_paid_cents": 200})
    orders.add_order({"user_id": 1, "book_id": 12, "price_paid_cents": 300})

    assert [o["book_id"] for o in orders.get_orders(1)] == [10, 12]
    assert orders.get_orders(99) == []


def test_order_history_has_purchased_checks_user_and_book(orders):
    orders.add_order({"user_id": 1, "book_id": 10, "price_paid_cents": 100})

    assert orders.has_purchased(1, 10) is True
    assert orders.has_purchased(1, 11) is False
    assert orders.has_purchased(2, 10) is False


def test_order_history_has_purchased_does_not_create_orders(orders):
    orders.has_purchased(1, 10)

    assert orders.get_orders(1) == []


# ---------------------------------------------------------------------------
# DepositService
# ---------------------------------------------------------------------------


@pytest.fixture
def deposit_env(tmp_path):
    store = JsonStore(tmp_path)
    store.write("users", [make_user(1, balance=500)])
    return store, make_user(1, balance=500), DepositService(Ledger(store))


@pytest.mark.parametrize(
    ("amount", "valid"),
    [(1, True), (5000, True), (0, False), (-5, False), (10.5, False), (True, False), ("50", False)],
)
def test_deposit_validate_amount(deposit_env, amount, valid):
    _, _, service = deposit_env

    assert service.validate_amount(amount) is valid


def test_deposit_credits_balance_saves_it_and_logs_it(deposit_env):
    store, user, service = deposit_env

    assert service.deposit(user, 2500) is True

    assert user["balance"] == 3000
    assert store.read("users")[0]["balance"] == 3000
    entry = store.read("ledger")[0]
    assert (entry["type"], entry["amount_cents"], entry["user_id"]) == ("deposit", 2500, 1)


def test_deposit_invalid_amount_changes_nothing(deposit_env):
    store, user, service = deposit_env

    assert service.deposit(user, 0) is False

    assert user["balance"] == 500
    assert store.read("users")[0]["balance"] == 500
    assert store.read("ledger") is None


# ---------------------------------------------------------------------------
# FinanceReport
# ---------------------------------------------------------------------------


@pytest.fixture
def report(tmp_path):
    ledger = Ledger(JsonStore(tmp_path))
    ledger.record_entry(1, "purchase", 1500)
    ledger.record_entry(2, "purchase", 2000)
    ledger.record_entry(2, "fine", 100)
    ledger.record_entry(1, "deposit", 9999)
    return FinanceReport(ledger)


def test_finance_total_revenue_adds_purchases_only(report):
    assert report.total_revenue() == 3500


def test_finance_total_fines_adds_fines_only(report):
    assert report.total_fines() == 100


def test_finance_build_summary_for_all_time(report):
    assert report.build_summary() == {"revenue_cents": 3500, "fines_cents": 100}


def test_finance_build_summary_for_a_period_with_no_entries(report):
    assert report.build_summary("2000-01-01/2000-01-31") == {"revenue_cents": 0, "fines_cents": 0}


# ---------------------------------------------------------------------------
# TransactionService
# ---------------------------------------------------------------------------


@pytest.fixture
def service_env(tmp_path):
    store = JsonStore(tmp_path)
    accounts = FakeAccountManager()
    tiers = FakeTierPolicy()
    service = TransactionService(store, Ledger(store), OrderHistory(store), accounts, tiers)

    def load(user, book):
        store.write("users", [dict(user)])
        store.write("books", [dict(book)])

    return store, service, accounts, tiers, load


def test_service_apply_discount_gives_vc_ten_percent_off_and_rc_nothing(service_env):
    service = service_env[1]

    assert service.apply_discount(make_user(role="RC"), 1999) == 1999
    assert service.apply_discount(make_user(role="VC"), 2000) == 1800
    assert service.apply_discount(make_user(role="VC"), 1725) == 1553  # 1552.5 rounds up


def test_service_normal_purchase(service_env):
    store, service, accounts, tiers, load = service_env
    user, book = make_user(balance=5000), make_book(price_cents=2000, stock=3)
    load(user, book)

    result = service.purchase_book(user, book)

    assert result["ok"] is True
    assert (result["price_paid_cents"], result["fine_cents"], result["suspended"]) == (
        2000,
        0,
        False,
    )
    assert user["balance"] == 3000
    assert store.read("users")[0]["balance"] == 3000
    assert store.read("books")[0]["stock"] == 2
    order = store.read("orders")[0]
    assert (order["user_id"], order["book_id"], order["price_paid_cents"]) == (1, 10, 2000)
    ledger = store.read("ledger")
    assert [(e["type"], e["amount_cents"], e["order_id"]) for e in ledger] == [
        ("purchase", -2000, 1)
    ]
    assert tiers.checked == [1]
    assert accounts.suspended == []


def test_service_vc_pays_the_discounted_price(service_env):
    store, service, _, _, load = service_env
    user, book = make_user(role="VC", balance=5000), make_book(price_cents=2000)
    load(user, book)

    result = service.purchase_book(user, book)

    assert result["price_paid_cents"] == 1800
    assert user["balance"] == 3200
    assert store.read("orders")[0]["price_paid_cents"] == 1800


def test_service_balance_exactly_equal_to_price_is_not_an_overdraft(service_env):
    _, service, accounts, _, load = service_env
    user, book = make_user(balance=2000), make_book(price_cents=2000)
    load(user, book)

    result = service.purchase_book(user, book)

    assert result["suspended"] is False
    assert user["balance"] == 0
    assert accounts.suspended == []


def test_service_overdraft_completes_purchase_fines_and_suspends(service_env):
    store, service, accounts, tiers, load = service_env
    user, book = make_user(balance=1500), make_book(price_cents=2000, stock=3)
    load(user, book)

    result = service.purchase_book(user, book)

    assert result["ok"] is True
    assert (result["fine_cents"], result["suspended"]) == (100, True)
    assert user["balance"] == 1500 - 2000 - 100
    assert user["status"] == "Active"  # status belongs to S1, so the service leaves it alone
    assert store.read("users")[0]["balance"] == -600
    assert store.read("books")[0]["stock"] == 2
    ledger = store.read("ledger")
    assert [(e["type"], e["amount_cents"]) for e in ledger] == [("purchase", -2000), ("fine", -100)]
    assert all(e["order_id"] == 1 for e in ledger)
    assert accounts.suspended == [(1, "negative balance")]
    assert tiers.checked == [1]


def test_service_suspended_user_cannot_purchase(service_env):
    store, service, _, _, load = service_env
    user, book = make_user(status="Suspended"), make_book()
    load(user, book)

    result = service.purchase_book(user, book)

    assert result["ok"] is False
    assert store.read("orders") is None
    assert user["balance"] == 5000


def test_service_out_of_stock_book_cannot_be_purchased(service_env):
    store, service, _, _, load = service_env
    user, book = make_user(), make_book(stock=0)
    load(user, book)

    result = service.purchase_book(user, book)

    assert result["ok"] is False
    assert "out of stock" in result["message"]
    assert store.read("orders") is None
    assert user["balance"] == 5000


def test_service_never_changes_role_itself_even_when_tier_policy_promotes(service_env):
    store, _, accounts, _, load = service_env
    tiers = FakeTierPolicy(promotes=True)
    service = TransactionService(store, Ledger(store), OrderHistory(store), accounts, tiers)
    user, book = make_user(), make_book()
    load(user, book)

    service.purchase_book(user, book)

    assert tiers.checked == [1]
    assert user["role"] == "RC"  # role belongs to S1, so the service leaves it alone


class PersistingTierPolicy:
    """Behaves like S1's real TierPolicy: saves the promotion to users.json, then returns True."""

    def __init__(self, store):
        self._store = store

    def check_upgrade(self, user_id):
        users = self._store.read("users")
        for record in users:
            if record["user_id"] == user_id:
                record["role"] = "VC"
        self._store.write("users", users)
        return True


def test_service_promotion_saved_by_s1_survives_and_keeps_the_new_balance(service_env):
    store, _, accounts, _, load = service_env
    service = TransactionService(
        store, Ledger(store), OrderHistory(store), accounts, PersistingTierPolicy(store)
    )
    user, book = make_user(balance=5000), make_book(price_cents=2000)
    load(user, book)

    service.purchase_book(user, book)

    saved = store.read("users")[0]
    assert saved["role"] == "VC"
    assert saved["balance"] == 3000


def test_service_unknown_book_changes_nothing(service_env):
    store, service, _, tiers, load = service_env
    user = make_user()
    load(user, make_book(book_id=10))
    missing = make_book(book_id=99, stock=3)

    result = service.purchase_book(user, missing)

    assert result["ok"] is False
    assert result["message"] == "Book not found."
    assert user["balance"] == 5000
    assert missing["stock"] == 3
    assert store.read("users")[0]["balance"] == 5000
    assert store.read("books")[0]["stock"] == 3
    assert store.read("orders") is None
    assert store.read("ledger") is None
    assert tiers.checked == []


def test_service_uses_stock_and_price_from_books_json_not_the_callers_copy(service_env):
    store, service, _, _, load = service_env
    user = make_user(balance=5000)
    load(user, make_book(price_cents=2000, stock=0))  # store: sold out
    stale = make_book(price_cents=500, stock=9)  # caller still thinks it is available

    assert service.purchase_book(user, stale)["message"] == "This book is out of stock."

    store.write("books", [make_book(price_cents=2000, stock=4)])  # store: restocked, real price
    result = service.purchase_book(user, stale)

    assert result["price_paid_cents"] == 2000
    assert store.read("books")[0]["stock"] == 3
    assert stale["stock"] == 3  # the caller's copy is refreshed from the store


# ---------------------------------------------------------------------------
# TransactionController (what the frontend calls)
# ---------------------------------------------------------------------------


@pytest.fixture
def controller_env(tmp_path):
    store = JsonStore(tmp_path)
    store.write(
        "users",
        [
            make_user(1),
            make_user(2, "VC"),
            make_user(3, "SU"),
            make_user(4, status="Suspended", balance=-600),
        ],
    )
    store.write("books", [make_book()])
    accounts = FakeAccountManager()
    controller = TransactionController(tmp_path, accounts, FakeTierPolicy())
    return store, controller, accounts


def test_controller_get_balance(controller_env):
    _, controller, _ = controller_env

    assert controller.get_balance(1) == {
        "ok": True,
        "balance": 5000,
        "role": "RC",
        "status": "Active",
    }


def test_controller_unknown_user_is_an_error(controller_env):
    _, controller, _ = controller_env

    assert controller.get_balance(99) == {"ok": False, "error": "User not found."}
    assert controller.deposit(99, 100)["ok"] is False
    assert controller.purchase(99, 10)["ok"] is False


def test_controller_deposit_accepts_a_string_amount_and_saves(controller_env):
    store, controller, _ = controller_env

    result = controller.deposit("1", "2500")

    assert result["ok"] is True
    assert result["balance"] == 7500
    assert store.read("users")[0]["balance"] == 7500


@pytest.mark.parametrize("amount", [0, -5, "abc", 12.5, None, True])
def test_controller_deposit_rejects_bad_amounts(controller_env, amount):
    store, controller, _ = controller_env

    result = controller.deposit(1, amount)

    assert result["ok"] is False
    assert store.read("users")[0]["balance"] == 5000


def test_controller_suspended_user_can_deposit(controller_env):
    _, controller, _ = controller_env

    result = controller.deposit(4, 1000)

    assert result["ok"] is True
    assert result["balance"] == 400
    assert result["status"] == "Suspended"


def test_controller_super_user_cannot_deposit_or_purchase(controller_env):
    _, controller, _ = controller_env

    assert controller.deposit(3, 100)["ok"] is False
    assert controller.purchase(3, 10)["ok"] is False


def test_controller_purchase_with_string_ids(controller_env):
    store, controller, _ = controller_env

    result = controller.purchase("1", "10")

    assert result["ok"] is True
    assert result["balance"] == 3000
    assert result["price_paid_cents"] == 2000
    assert result["suspended"] is False
    assert store.read("books")[0]["stock"] == 2
    assert store.read("orders")[0]["book_id"] == 10


def test_controller_get_balance_reads_back_the_role_s1_saved_after_a_purchase(tmp_path):
    store = JsonStore(tmp_path)
    store.write("users", [make_user(1, balance=5000)])
    store.write("books", [make_book()])
    controller = TransactionController(tmp_path, FakeAccountManager(), PersistingTierPolicy(store))

    assert controller.purchase(1, 10)["ok"] is True

    assert controller.get_balance(1)["role"] == "VC"
    assert store.read("users")[0]["balance"] == 3000


def test_controller_vc_purchase_is_discounted(controller_env):
    _, controller, _ = controller_env

    assert controller.purchase(2, 10)["price_paid_cents"] == 1800


def test_controller_purchase_unknown_book(controller_env):
    _, controller, _ = controller_env

    assert controller.purchase(1, 999) == {"ok": False, "error": "Book not found."}
    assert controller.purchase(1, "abc")["ok"] is False


def test_controller_purchase_by_suspended_user_is_an_error(controller_env):
    _, controller, _ = controller_env

    result = controller.purchase(4, 10)

    assert result["ok"] is False
    assert "suspended" in result["error"]


def test_controller_overdraft_purchase_succeeds_and_suspends(controller_env):
    store, controller, accounts = controller_env
    store.write("users", [make_user(1, balance=1500)])

    result = controller.purchase(1, 10)

    assert result["ok"] is True
    assert (result["fine_cents"], result["suspended"]) == (100, True)
    assert result["balance"] == -600
    assert accounts.suspended == [(1, "negative balance")]


def test_controller_default_wiring_marks_user_suspended_in_users_json(tmp_path):
    store = JsonStore(tmp_path)
    store.write("users", [make_user(1, balance=0)])
    store.write("books", [make_book()])

    TransactionController(tmp_path).purchase(1, 10)

    assert store.read("users")[0]["status"] == "Suspended"


def test_controller_get_history_is_this_users_entries_newest_first(controller_env):
    _, controller, _ = controller_env
    controller.deposit(1, 100)
    controller.deposit(2, 999)
    controller.purchase(1, 10)

    entries = controller.get_history("1")["entries"]

    assert [e["type"] for e in entries] == ["purchase", "deposit"]
    assert all(e["user_id"] == 1 for e in entries)


def test_controller_finance_summary_is_super_user_only(controller_env):
    _, controller, _ = controller_env
    controller.purchase(1, 10)

    assert controller.finance_summary(3) == {"ok": True, "revenue_cents": 2000, "fines_cents": 0}
    denied = controller.finance_summary(1)
    assert denied["ok"] is False
    assert "Access Denied" in denied["error"]


def test_controller_finance_summary_bad_period_is_an_error(controller_env):
    _, controller, _ = controller_env

    assert controller.finance_summary(3, "November")["ok"] is False


def test_controller_missing_balance_field_gives_a_readable_error(tmp_path):
    store = JsonStore(tmp_path)
    store.write("users", [{"user_id": 1, "role": "RC", "status": "Active"}])

    result = TransactionController(tmp_path).get_balance(1)

    assert result["ok"] is False
    assert "'balance'" in result["error"]


# ---------------------------------------------------------------------------
# End to end: overdraft -> suspended -> deposit -> history -> finance report
# ---------------------------------------------------------------------------


def test_end_to_end_overdraft_then_deposit_then_report(tmp_path):
    store = JsonStore(tmp_path)
    store.write("users", [make_user(1, balance=1500), make_user(3, "SU")])
    store.write("books", [make_book(price_cents=2000, stock=3)])
    controller = TransactionController(tmp_path)  # uses the real S1 AccountManager and TierPolicy

    purchase = controller.purchase(1, 10)
    assert purchase["ok"] is True
    assert (purchase["balance"], purchase["suspended"]) == (-600, True)
    assert controller.get_balance(1)["status"] == "Suspended"

    assert controller.purchase(1, 10)["ok"] is False  # suspended users cannot buy
    assert store.read("books")[0]["stock"] == 2  # only the first purchase took a copy

    assert controller.deposit(1, 1000)["balance"] == 400
    assert store.read("users")[0]["balance"] == 400

    history = controller.get_history(1)["entries"]
    assert [(e["type"], e["amount_cents"]) for e in history] == [
        ("deposit", 1000),
        ("fine", -100),
        ("purchase", -2000),
    ]
    assert controller.finance_summary(3) == {"ok": True, "revenue_cents": 2000, "fines_cents": 100}


def test_controller_get_history_describes_each_entry(tmp_path):
    store = JsonStore(tmp_path)
    store.write("users", [make_user(1, balance=0)])
    store.write("books", [make_book()])
    controller = TransactionController(tmp_path)
    controller.deposit(1, 500)
    controller.purchase(1, 10)  # costs 2000, so it overdrafts: a purchase plus a fine

    descriptions = [e["description"] for e in controller.get_history(1)["entries"]]

    assert descriptions == ["Overdraft fine", "Purchase: Dune", "Deposit"]


# ---------------------------------------------------------------------------
# UI contract: the balance screen hooks into files owned by other subsystems
# ---------------------------------------------------------------------------


def test_view_only_calls_controller_methods_that_exist():
    called = set(re.findall(r"callTxn\('(\w+)'", BALANCE_HTML))

    assert called == {"get_balance", "deposit", "purchase", "get_history", "finance_summary"}
    assert all(callable(getattr(TransactionController, name)) for name in called)


def test_view_shell_has_the_two_elements_the_balance_screen_replaces():
    assert 'id="balance-nav"' in REGISTRATION_HTML
    assert 'id="home-deposit"' in REGISTRATION_HTML


def test_view_catalog_dialog_exposes_the_book_id_for_purchases():
    assert 'id="catalog-details"' in CATALOG_HTML
    assert "details.dataset.bookId" in CATALOG_HTML


def test_app_mounts_the_balance_screen_after_the_catalog_and_registers_txn():
    main = (SRC / "__main__.py").read_text(encoding="utf-8")
    api = (SRC / "app_api.py").read_text(encoding="utf-8")

    assert main.index("{CATALOG_HTML}") < main.index("{BALANCE_HTML}")
    assert "self.txn = TransactionController()" in api


def test_ledger_period_uses_the_local_day_for_an_entry_near_midnight_utc(tmp_path, monkeypatch):
    """Issue #42: 9 PM in New York on Nov 1 is 02:00 UTC on Nov 2. It belongs to Nov 1."""
    import time

    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        store = JsonStore(tmp_path)
        store.write(
            "ledger",
            [
                {
                    "entry_id": 1,
                    "user_id": 1,
                    "order_id": None,
                    "type": "deposit",
                    "amount_cents": 100,
                    "created_at": "2026-11-02T02:00:00Z",
                }
            ],
        )
        ledger = Ledger(store)

        assert [e["entry_id"] for e in ledger.get_entries("2026-11-01/2026-11-01")] == [1]
        assert ledger.get_entries("2026-11-02/2026-11-02") == []
    finally:
        monkeypatch.undo()
        time.tzset()
