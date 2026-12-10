"""Creative feature: achievement badges (UC-14, owner: Rasul). See AGENTS.md here."""

from smart_bookstore.badges.controller import BadgeController
from smart_bookstore.badges.service import BADGES, Badge, BadgeService

__all__ = ["BADGES", "Badge", "BadgeController", "BadgeService"]
