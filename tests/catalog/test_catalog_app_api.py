from smart_bookstore.app_api import AppApi
from smart_bookstore.auth import controller as auth_controller
from smart_bookstore.auth.account_manager import AccountManager
from smart_bookstore.auth.biometric_auth import Session
from smart_bookstore.catalog import controller as catalog_controller


def test_open_book_reconciles_suspended_session(catalog_store, monkeypatch):
    monkeypatch.setattr(auth_controller, "_DATA_DIR", catalog_store.data_dir)
    monkeypatch.setattr(catalog_controller, "_DATA_DIR", catalog_store.data_dir)
    catalog_store.write("users", [{"user_id": 37, "role": "RC", "status": "Active"}])
    api = AppApi()
    monkeypatch.setattr(api.auth, "_session", Session(37, "RC", "test-token", name="Ada"))

    before = api.catalog.open_book(5)
    assert before["ok"] is True
    assert before["book"]["title"] == "The Red Planet"

    assert AccountManager(catalog_store).suspend_user(37, "Test suspension") is True
    after = api.catalog.open_book(20)
    assert after["ok"] is True
    assert after["book"]["title"] == "Missing Keys"

    assert [(view["book_id"], view["user_id"]) for view in catalog_store.read("browse_log")] == [
        (5, 37),
        (20, None),
    ]
    assert api.auth._session is None
    assert api.auth.whoami() == {"ok": True, "authenticated": False}
