import sqlite3
import unittest

from auth import (
    ROLE_KEPALA,
    ROLE_END_USER,
    ROLE_OWNER,
    ROLE_PETUGAS,
    LEGACY_OWNER_PASSWORD,
    authenticate_user,
    authenticate_customer,
    change_own_password,
    create_initial_accounts,
    create_new_customer_account,
    create_petugas,
    create_verified_customer_account,
    has_permission,
    initialize_auth_schema,
    set_petugas_active,
)


class AuthenticationTests(unittest.TestCase):
    @staticmethod
    def empty_connection():
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute(
            """
            CREATE TABLE pelanggan (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nama TEXT NOT NULL,
                telepon TEXT NOT NULL UNIQUE,
                alamat TEXT NOT NULL,
                jenis TEXT NOT NULL,
                dibuat_pada TEXT NOT NULL
            )
            """
        )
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
        self.assertTrue(has_permission(ROLE_END_USER, "view_own_history"))
        self.assertFalse(has_permission(ROLE_END_USER, "view_orders"))
        self.assertFalse(has_permission(ROLE_PETUGAS, "manage_financial_inputs"))

    def test_customer_registration_and_login_use_customer_identity(self):
        account_id = create_new_customer_account(
            self.connection,
            "Pelanggan Baru",
            "+62 812-3456-7890",
            "Alamat pelanggan",
            "Umum",
            "customer-passphrase",
        )
        customer = authenticate_customer(
            self.connection, "081234567890", "customer-passphrase"
        )
        self.assertEqual(customer["id"], account_id)
        self.assertEqual(customer["role"], ROLE_END_USER)
        self.assertEqual(customer["phone"], "081234567890")

    def test_customer_cannot_claim_existing_customer_record(self):
        self.connection.execute(
            """
            INSERT INTO pelanggan (nama, telepon, alamat, jenis, dibuat_pada)
            VALUES ('Pelanggan Lama', '081234567890', 'Alamat', 'Umum', '2026-01-01')
            """
        )
        self.connection.commit()
        with self.assertRaisesRegex(ValueError, "Minta Kepala"):
            create_new_customer_account(
                self.connection,
                "Nama lain",
                "081234567890",
                "Alamat",
                "Umum",
                "customer-passphrase",
            )

    def test_head_can_link_legacy_customer_with_password_reset_required(self):
        customer_id = self.connection.execute(
            """
            INSERT INTO pelanggan (nama, telepon, alamat, jenis, dibuat_pada)
            VALUES ('Pelanggan Lama', '081234567890', 'Alamat', 'Umum', '2026-01-01')
            """
        ).lastrowid
        account_id = create_verified_customer_account(
            self.connection,
            ROLE_KEPALA,
            customer_id,
            "temporary-passphrase",
        )
        customer = authenticate_customer(
            self.connection, "081234567890", "temporary-passphrase"
        )
        self.assertEqual(customer["id"], account_id)
        self.assertTrue(customer["must_change_password"])

    def test_customer_can_change_own_password(self):
        account_id = create_new_customer_account(
            self.connection,
            "Pelanggan",
            "081234567890",
            "Alamat",
            "Umum",
            "customer-passphrase",
        )
        change_own_password(
            self.connection,
            ROLE_END_USER,
            account_id,
            "customer-passphrase",
            "customer-new-passphrase",
            account_type="customer",
        )
        self.assertIsNone(
            authenticate_customer(
                self.connection, "081234567890", "customer-passphrase"
            )
        )
        self.assertEqual(
            authenticate_customer(
                self.connection, "081234567890", "customer-new-passphrase"
            )["id"],
            account_id,
        )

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
