"""S1: Biometric authentication and user management (owner: Rasul). See docs/design/section1, 1.3."""

from smart_bookstore.auth.account_manager import AccountManager
from smart_bookstore.auth.biometric_auth import BiometricAuth, Samples, Session
from smart_bookstore.auth.controller import AuthController
from smart_bookstore.auth.faces import FaceRecognizer
from smart_bookstore.auth.registration import User, register_account, username_exists

__all__ = [
    "AccountManager",
    "AuthController",
    "BiometricAuth",
    "FaceRecognizer",
    "Samples",
    "Session",
    "User",
    "register_account",
    "username_exists",
]
