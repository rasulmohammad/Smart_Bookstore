"""Role-based limits on what the chat assistant may reveal (design 1.7, UC-12)."""

PUBLIC, CUSTOMER, VIP, ADMIN = range(4)

# The highest document level each role may read. Each role also sees every level below it.
_ROLE_LEVELS = {"VS": PUBLIC, "RC": CUSTOMER, "VC": VIP, "SU": ADMIN}

# The lowest level that may ask about each topic.
_TOPIC_LEVELS = {
    "public": PUBLIC,
    "customer": CUSTOMER,
    "vip": VIP,
    "admin": ADMIN,
    "finance": ADMIN,
}


class AccessPolicy:
    """Map a user's role to the information the assistant may reveal."""

    def get_access_level(self, role: str) -> int:
        """Return the role's level, 0 (public) to 3 (admin). An unknown role is a visitor."""
        return _ROLE_LEVELS.get(role, PUBLIC)

    def is_allowed(self, role: str, topic: str) -> bool:
        """Return True if the role may see the topic. An unknown topic is admin-only."""
        return self.get_access_level(role) >= _TOPIC_LEVELS.get(topic, ADMIN)
