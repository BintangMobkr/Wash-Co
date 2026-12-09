import hashlib
import hmac
import re
import secrets
import sqlite3
from datetime import datetime


ROLE_PETUGAS = "Petugas"
ROLE_KEPALA = "Kepala"
ROLE_OWNER = "Owner"
ROLE_END_USER = "End-User"
ROLES = (ROLE_PETUGAS, ROLE_KEPALA, ROLE_OWNER)
LEGACY_OWNER_PASSWORD = "1234567890"

PERMISSIONS = {
    ROLE_PETUGAS: frozenset(
        {"view_orders", "update_order_status", "update_payment", "change_password"}
    ),
    ROLE_KEPALA: frozenset(
        {
            "view_orders",
            "update_order_status",
            "update_payment",
            "edit_order",
            "cancel_order",
            "manage_services",
            "manage_staff",
            "manage_customer_accounts",
            "manage_financial_inputs",
            "change_password",
        }
    ),
    ROLE_OWNER: frozenset({"view_owner_dashboard", "change_password"}),
    ROLE_END_USER: frozenset(
        {"view_own_history", "place_orders", "change_password"}
    ),
}

PASSWORD_ITERATIONS = 310_000
PASSWORD_MIN_LENGTH = 12
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{3,32}$")


def has_permission(role, permission):
    return permission in PERMISSIONS.get(role, ())


def require_permission(role, permission):
    if not has_permission(role, permission):
        raise PermissionError(f"Role {role!r} tidak memiliki izin {permission!r}.")


def validate_username(username):
    username = username.strip()
    if not USERNAME_PATTERN.fullmatch(username):
        raise ValueError(
            "Username harus 3–32 karakter dan hanya boleh berisi huruf, angka, titik, "
            "garis bawah, atau tanda hubung."
        )
    return username


def validate_password(password):
    if len(password) < PASSWORD_MIN_LENGTH:
        raise ValueError(
            f"Kata sandi harus memiliki minimal {PASSWORD_MIN_LENGTH} karakter."
        )


def hash_password(password, salt=None):
    validate_password(password)
    salt = salt or secrets.token_hex(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        PASSWORD_ITERATIONS,
    ).hex()
    return salt, password_hash


def verify_password(password, salt, expected_hash):
    actual_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        PASSWORD_ITERATIONS,
    ).hex()
    return hmac.compare_digest(actual_hash, expected_hash)


def initialize_auth_schema(connection):
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL COLLATE NOCASE UNIQUE,
            display_name TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('Petugas', 'Kepala', 'Owner')),
            password_salt TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            entity_id TEXT NOT NULL DEFAULT '',
            reason TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (actor_id) REFERENCES users (id)
        );

        CREATE TABLE IF NOT EXISTS customer_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL UNIQUE,
            password_salt TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            must_change_password INTEGER NOT NULL DEFAULT 0
                CHECK (must_change_password IN (0, 1)),
            created_at TEXT NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES pelanggan (id)
        );

        CREATE TABLE IF NOT EXISTS monthly_operating_costs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            period TEXT NOT NULL,
            category TEXT NOT NULL,
            amount INTEGER NOT NULL CHECK (amount > 0),
            description TEXT NOT NULL,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (created_by) REFERENCES users (id)
        );

        CREATE TABLE IF NOT EXISTS monthly_targets (
            period TEXT PRIMARY KEY,
            revenue_target INTEGER NOT NULL CHECK (revenue_target >= 0),
            profit_target INTEGER NOT NULL CHECK (profit_target >= 0),
            updated_by INTEGER NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (updated_by) REFERENCES users (id)
        );
        """
    )


def active_user_count(connection):
    return connection.execute(
        "SELECT COUNT(*) FROM users WHERE is_active = 1"
    ).fetchone()[0]


def _insert_user(connection, username, display_name, role, password):
    username = validate_username(username)
    display_name = display_name.strip()
    if not display_name:
        raise ValueError("Nama pengguna wajib diisi.")
    if role not in ROLES:
        raise ValueError("Role pengguna tidak valid.")
    salt, password_hash = hash_password(password)
    cursor = connection.execute(
        """
        INSERT INTO users (
            username, display_name, role, password_salt, password_hash, created_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            username,
            display_name,
            role,
            salt,
            password_hash,
            datetime.now().isoformat(timespec="seconds"),
        ),
    )
    return cursor.lastrowid


def create_initial_accounts(
    connection, legacy_password, expected_legacy_password, owner, head
):
    if not hmac.compare_digest(
        legacy_password.encode("utf-8"),
        expected_legacy_password.encode("utf-8"),
    ):
        raise ValueError("Sandi owner lama salah.")
    connection.execute("BEGIN IMMEDIATE")
    try:
        if active_user_count(connection):
            raise ValueError("Akun awal sudah dibuat.")
        if owner["username"].strip().casefold() == head["username"].strip().casefold():
            raise ValueError("Username Owner dan Kepala harus berbeda.")
        if hmac.compare_digest(owner["password"], head["password"]):
            raise ValueError("Kata sandi Owner dan Kepala harus berbeda.")
        owner_id = _insert_user(
            connection,
            owner["username"],
            owner["display_name"],
            ROLE_OWNER,
            owner["password"],
        )
        head_id = _insert_user(
            connection,
            head["username"],
            head["display_name"],
            ROLE_KEPALA,
            head["password"],
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    return owner_id, head_id


def get_active_user(connection, user_id):
    row = connection.execute(
        """
        SELECT id, username, display_name, role
        FROM users
        WHERE id = ? AND is_active = 1
        """,
        (user_id,),
    ).fetchone()
    return dict(row) if row else None


def authenticate_user(connection, username, password):
    username = username.strip()
    row = connection.execute(
        """
        SELECT id, username, display_name, role, password_salt, password_hash
        FROM users
        WHERE username = ? AND is_active = 1
        """,
        (username,),
    ).fetchone()
    if row is None or not verify_password(
        password, row["password_salt"], row["password_hash"]
    ):
        return None
    return {
        "id": row["id"],
        "username": row["username"],
        "display_name": row["display_name"],
        "role": row["role"],
    }


def authenticate_customer(connection, phone, password):
    row = connection.execute(
        """
        SELECT ca.id, ca.customer_id, ca.password_salt, ca.password_hash,
               ca.must_change_password, p.nama, p.telepon
        FROM customer_accounts ca
        JOIN pelanggan p ON p.id = ca.customer_id
        WHERE p.telepon = ? AND ca.is_active = 1
        """,
        (phone,),
    ).fetchone()
    if row is None or not verify_password(
        password, row["password_salt"], row["password_hash"]
    ):
        return None
    return {
        "id": row["id"],
        "customer_id": row["customer_id"],
        "display_name": row["nama"],
        "phone": row["telepon"],
        "role": ROLE_END_USER,
        "account_type": "customer",
        "must_change_password": bool(row["must_change_password"]),
    }


def create_new_customer_account(
    connection, display_name, phone, address, customer_type, password
):
    phone = re.sub(r"\D", "", phone)
    if phone.startswith("62"):
        phone = "0" + phone[2:]
    if not 9 <= len(phone) <= 15:
        raise ValueError("Nomor telepon harus terdiri dari 9–15 digit.")
    if not display_name.strip() or not address.strip():
        raise ValueError("Nama dan alamat pelanggan wajib diisi.")
    if customer_type not in ("Umum", "Mahasiswa", "Pelajar", "Karyawan"):
        raise ValueError("Jenis pelanggan tidak valid.")
    salt, password_hash = hash_password(password)
    connection.execute("BEGIN IMMEDIATE")
    try:
        existing = connection.execute(
            "SELECT id FROM pelanggan WHERE telepon = ?", (phone,)
        ).fetchone()
        if existing:
            raise ValueError(
                "Nomor ini sudah tercatat. Minta Kepala memverifikasi identitas "
                "dan menautkan akun pelanggan."
            )
        customer_id = connection.execute(
            """
            INSERT INTO pelanggan (nama, telepon, alamat, jenis, dibuat_pada)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                display_name.strip(),
                phone,
                address.strip(),
                customer_type,
                datetime.now().isoformat(timespec="seconds"),
            ),
        ).lastrowid
        account_id = connection.execute(
            """
            INSERT INTO customer_accounts (
                customer_id, password_salt, password_hash, created_at
            ) VALUES (?, ?, ?, ?)
            """,
            (
                customer_id,
                salt,
                password_hash,
                datetime.now().isoformat(timespec="seconds"),
            ),
        ).lastrowid
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    return account_id


def create_verified_customer_account(
    connection, actor_role, customer_id, temporary_password
):
    require_permission(actor_role, "manage_customer_accounts")
    salt, password_hash = hash_password(temporary_password)
    with connection:
        customer = connection.execute(
            "SELECT id FROM pelanggan WHERE id = ?", (customer_id,)
        ).fetchone()
        if customer is None:
            raise ValueError("Pelanggan tidak ditemukan.")
        cursor = connection.execute(
            """
            INSERT INTO customer_accounts (
                customer_id, password_salt, password_hash,
                must_change_password, created_at
            ) VALUES (?, ?, ?, 1, ?)
            """,
            (
                customer_id,
                salt,
                password_hash,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
    return cursor.lastrowid


def get_active_customer_account(connection, account_id):
    row = connection.execute(
        """
        SELECT ca.id, ca.customer_id, ca.must_change_password,
               p.nama, p.telepon
        FROM customer_accounts ca
        JOIN pelanggan p ON p.id = ca.customer_id
        WHERE ca.id = ? AND ca.is_active = 1
        """,
        (account_id,),
    ).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "customer_id": row["customer_id"],
        "display_name": row["nama"],
        "phone": row["telepon"],
        "role": ROLE_END_USER,
        "account_type": "customer",
        "must_change_password": bool(row["must_change_password"]),
    }


def list_unlinked_customers(connection):
    return connection.execute(
        """
        SELECT p.id, p.nama, p.telepon
        FROM pelanggan p
        LEFT JOIN customer_accounts ca ON ca.customer_id = p.id
        WHERE ca.id IS NULL
        ORDER BY p.nama, p.telepon
        """
    ).fetchall()


def change_own_password(
    connection,
    role,
    user_id,
    current_password,
    new_password,
    account_type="staff",
):
    require_permission(role, "change_password")
    if account_type == "customer":
        table = "customer_accounts"
    elif account_type == "staff":
        table = "users"
    else:
        raise ValueError("Jenis akun tidak valid.")
    row = connection.execute(
        f"""
        SELECT password_salt, password_hash
        FROM {table}
        WHERE id = ? AND is_active = 1
        """,
        (user_id,),
    ).fetchone()
    if row is None or not verify_password(
        current_password, row["password_salt"], row["password_hash"]
    ):
        raise ValueError("Kata sandi saat ini salah.")
    salt, password_hash = hash_password(new_password)
    with connection:
        if account_type == "customer":
            connection.execute(
                """
                UPDATE customer_accounts
                SET password_salt = ?, password_hash = ?, must_change_password = 0
                WHERE id = ? AND is_active = 1
                """,
                (salt, password_hash, user_id),
            )
        else:
            connection.execute(
                """
                UPDATE users SET password_salt = ?, password_hash = ?
                WHERE id = ? AND is_active = 1
                """,
                (salt, password_hash, user_id),
            )


def create_petugas(connection, actor_role, username, display_name, password):
    require_permission(actor_role, "manage_staff")
    with connection:
        return _insert_user(
            connection, username, display_name, ROLE_PETUGAS, password
        )


def set_petugas_active(connection, actor_role, user_id, is_active):
    require_permission(actor_role, "manage_staff")
    with connection:
        cursor = connection.execute(
            """
            UPDATE users SET is_active = ?
            WHERE id = ? AND role = ?
            """,
            (int(is_active), user_id, ROLE_PETUGAS),
        )
    if cursor.rowcount != 1:
        raise ValueError("Akun Petugas tidak ditemukan.")


def list_users(connection):
    return connection.execute(
        """
        SELECT id, username, display_name, role, is_active, created_at
        FROM users
        ORDER BY CASE role WHEN 'Kepala' THEN 0 ELSE 1 END, username
        """
    ).fetchall()


def log_action(connection, actor_id, action, entity_id="", reason=""):
    connection.execute(
        """
        INSERT INTO audit_log (actor_id, action, entity_id, reason, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            actor_id,
            action,
            str(entity_id),
            reason.strip(),
            datetime.now().isoformat(timespec="seconds"),
        ),
    )
