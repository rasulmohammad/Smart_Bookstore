import pytest

from smart_bookstore.rag_inventory import AccessPolicy


@pytest.mark.parametrize(
    ("role", "level"), [("VS", 0), ("RC", 1), ("VC", 2), ("SU", 3), ("unknown", 0)]
)
def test_access_level_rises_with_role(role, level):
    assert AccessPolicy().get_access_level(role) == level


@pytest.mark.parametrize("topic", ["finance", "admin", "unknown topic"])
def test_only_su_sees_restricted_topics(topic):
    policy = AccessPolicy()
    assert [r for r in ("VS", "RC", "VC", "SU", "unknown") if policy.is_allowed(r, topic)] == ["SU"]


def test_each_role_sees_its_own_level_and_below():
    policy = AccessPolicy()
    assert policy.is_allowed("VS", "public")
    assert not policy.is_allowed("VS", "customer")
    assert policy.is_allowed("RC", "customer")
    assert not policy.is_allowed("RC", "vip")
    assert policy.is_allowed("VC", "vip")
    assert policy.is_allowed("VC", "public")
