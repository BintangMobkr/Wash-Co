import sqlite3
import unittest

from auth import (
    ROLE_KEPALA,
    ROLE_OWNER,
    ROLE_PETUGAS,
    LEGACY_OWNER_PASSWORD,
    authenticate_user,
    change_own_password,
    create_initial_accounts,
    create_petugas,
    has_permission,
    initialize_auth_schema,
    set_petugas_active,
)


class AuthenticationTests(unittest.TestCase):
    @staticmethod
    def empty_connection():
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        initialize_auth_schema(connection)
        return connection

    def setUp(self):
        self.connection = self.empty_connection()
        self.owner_id, self.head_id = create_initial_accounts(
            self.connection,
            LEGACY_OWNER_PASSWORD,
            LEGACY_OWNER_PASSWORD,
            {
                "username": "owner01",
                "display_name": "Owner",
                "password": "owner-passphrase-1",
            },
            {
                "username": "kepala01",
                "display_name": "Kepala",
                "password": "kepala-passphrase-1",
            },
        )

    def tearDown(self):
        self.connection.close()

    def test_role_permissions_match_dashboard_policy(self):
        self.assertTrue(has_permission(ROLE_PETUGAS, "view_orders"))
        self.assertTrue(has_permission(ROLE_PETUGAS, "update_order_status"))
        self.assertFalse(has_permission(ROLE_PETUGAS, "edit_order"))
        self.assertTrue(has_permission(ROLE_KEPALA, "edit_order"))
        self.assertTrue(has_permission(ROLE_KEPALA, "manage_staff"))
        self.assertFalse(has_permission(ROLE_KEPALA, "view_owner_dashboard"))
        self.assertTrue(has_permission(ROLE_OWNER, "view_owner_dashboard"))
        self.assertFalse(has_permission(ROLE_OWNER, "view_orders"))

    def test_bootstrap_accounts_authenticate_by_role(self):
        owner = authenticate_user(
            self.connection, "OWNER01", "owner-passphrase-1"
        )
        self.assertEqual(owner["role"], ROLE_OWNER)
        self.assertEqual(
            authenticate_user(self.connection, "owner01", "wrong-password"), None
        )

    def test_head_can_create_and_disable_only_petugas_accounts(self):
        staff_id = create_petugas(
            self.connection,
            ROLE_KEPALA,
            "staff01",
            "Petugas Laundry",
            "staff-passphrase-1",
        )
        self.assertEqual(
            authenticate_user(
                self.connection, "staff01", "staff-passphrase-1"
            )["role"],
            ROLE_PETUGAS,
        )
        set_petugas_active(self.connection, ROLE_KEPALA, staff_id, False)
        self.assertIsNone(
            authenticate_user(
                self.connection, "staff01", "staff-passphrase-1"
            )
        )

    def test_staff_cannot_manage_accounts(self):
        with self.assertRaises(PermissionError):
            create_petugas(
                self.connection,
                ROLE_PETUGAS,
                "staff02",
                "Petugas Lain",
                "staff-passphrase-2",
            )

    def test_password_change_requires_current_password(self):
        with self.assertRaises(ValueError):
            change_own_password(
                self.connection,
                ROLE_OWNER,
                self.owner_id,
                "wrong-password",
                "owner-new-passphrase",
            )
        change_own_password(
            self.connection,
            ROLE_OWNER,
            self.owner_id,
            "owner-passphrase-1",
            "owner-new-passphrase",
        )
        self.assertIsNone(
            authenticate_user(self.connection, "owner01", "owner-passphrase-1")
        )
        self.assertEqual(
            authenticate_user(
                self.connection, "owner01", "owner-new-passphrase"
            )["role"],
            ROLE_OWNER,
        )

    def test_bootstrap_is_atomic_when_usernames_match(self):
        connection = self.empty_connection()
        with self.assertRaises(ValueError):
            create_initial_accounts(
                connection,
                LEGACY_OWNER_PASSWORD,
                LEGACY_OWNER_PASSWORD,
                {
                    "username": "sameuser",
                    "display_name": "Owner Baru",
                    "password": "owner-passphrase-2",
                },
                {
                    "username": "sameuser",
                    "display_name": "Kepala Baru",
                    "password": "kepala-passphrase-2",
                },
            )
        self.assertEqual(
            connection.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            0,
        )
        connection.close()

    def test_initial_accounts_must_have_different_passwords(self):
        connection = self.empty_connection()
        with self.assertRaises(ValueError):
            create_initial_accounts(
                connection,
                LEGACY_OWNER_PASSWORD,
                LEGACY_OWNER_PASSWORD,
                {
                    "username": "owner02",
                    "display_name": "Owner Baru",
                    "password": "shared-passphrase",
                },
                {
                    "username": "head02",
                    "display_name": "Kepala Baru",
                    "password": "shared-passphrase",
                },
            )
        self.assertEqual(
            connection.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            0,
        )
        connection.close()

    def test_incorrect_legacy_password_cannot_bootstrap_accounts(self):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        initialize_auth_schema(connection)
        with self.assertRaisesRegex(ValueError, "Sandi owner lama salah"):
            create_initial_accounts(
                connection,
                "incorrect-legacy-password",
                LEGACY_OWNER_PASSWORD,
                {
                    "username": "owner02",
                    "display_name": "Owner Baru",
                    "password": "owner-passphrase-2",
                },
                {
                    "username": "head02",
                    "display_name": "Kepala Baru",
                    "password": "head-passphrase-2",
                },
            )
        self.assertEqual(
            connection.execute("SELECT COUNT(*) FROM users").fetchone()[0],
            0,
        )
        connection.close()

    def test_petugas_can_change_own_password(self):
        staff_id = create_petugas(
            self.connection,
            ROLE_KEPALA,
            "staff02",
            "Petugas Laundry",
            "staff-passphrase-2",
        )
        change_own_password(
            self.connection,
            ROLE_PETUGAS,
            staff_id,
            "staff-passphrase-2",
            "staff-new-passphrase",
        )
        self.assertEqual(
            authenticate_user(
                self.connection, "staff02", "staff-new-passphrase"
            )["role"],
            ROLE_PETUGAS,
        )


if __name__ == "__main__":
    unittest.main()
