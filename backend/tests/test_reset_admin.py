import unittest

from app.auth import password_hasher
from reset_admin import reset_admin_account


class MemoryUsers:
    def __init__(self, users=None):
        self.users = users or []

    def read_collection(self, name):
        return [dict(row) for row in self.users] if name == "users" else []

    def write_collection(self, name, rows):
        if name == "users":
            self.users = [dict(row) for row in rows]


class ResetAdminTests(unittest.TestCase):
    def test_reset_creates_admin_and_stores_only_argon2_hash(self):
        store = MemoryUsers()
        action = reset_admin_account(store, "Admin@example.test", "new-admin-password-123")
        user = store.users[0]
        self.assertEqual(action, "created")
        self.assertEqual(user["email"], "admin@example.test")
        self.assertEqual(user["role"], "admin")
        self.assertTrue(password_hasher.verify(user["password_hash"], "new-admin-password-123"))
        self.assertNotEqual(user["password_hash"], "new-admin-password-123")

    def test_reset_updates_existing_user_and_promotes_it_to_admin(self):
        old_hash = password_hasher.hash("old-admin-password-123")
        store = MemoryUsers([{"id": "existing-id", "email": "admin@example.test", "role": "customer", "password_hash": old_hash}])
        action = reset_admin_account(store, "ADMIN@example.test", "new-admin-password-123")
        user = store.users[0]
        self.assertEqual(action, "reset")
        self.assertEqual(user["id"], "existing-id")
        self.assertEqual(user["role"], "admin")
        self.assertTrue(password_hasher.verify(user["password_hash"], "new-admin-password-123"))

