from smart_bookstore.__main__ import APP_HTML
from smart_bookstore.app_api import AppApi
from smart_bookstore.auth import controller as auth_controller
from smart_bookstore.auth.biometric_auth import Session
from smart_bookstore.rag_inventory import controller as rag_controller


def test_app_mounts_the_assistant_and_inventory_screens():
    for marker in ('id="rag-screen-template"', 'id="screen-assistant"', 'id="screen-inventory"'):
        assert APP_HTML.count(marker) == 1
    assert APP_HTML.index("rag-screen-template") > APP_HTML.index('id="home-view"')


def test_app_api_passes_the_signed_in_user_to_rag(store, monkeypatch):
    monkeypatch.setattr(auth_controller, "_DATA_DIR", store.data_dir)
    monkeypatch.setattr(rag_controller, "_DATA_DIR", store.data_dir)
    store.write("users", [{"user_id": 7, "role": "SU", "status": "Active", "balance": 0}])
    api = AppApi()

    assert api.rag.list_books()["ok"] is False
    monkeypatch.setattr(api.auth, "_session", Session(7, "SU", "token", name="Ada"))
    assert api.rag.list_books() == {"ok": True, "books": []}
