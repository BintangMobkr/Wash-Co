"""Wash&Co - aplikasi pencatatan laundry (Streamlit + SQLite)."""

import os
import re
import sqlite3
from datetime import date, datetime, timedelta
from io import BytesIO
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

import pandas as pd
import streamlit as st
import auth as rbac
import analytics as business_analytics
from streamlit.errors import StreamlitSecretNotFoundError
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "washco.db"
QRIS_IMAGE = BASE_DIR / "assets" / "qris.png"

TARIF_ANTAR = 7_000
STATUS_PESANAN = ["Baru", "Dicuci", "Siap diambil", "Sudah diambil", "Dibatalkan"]
STATUS_BAYAR = ["Belum bayar", "Lunas"]
METODE_BAYAR = ["Cash", "QRIS"]
JENIS_PELANGGAN = ["Umum", "Mahasiswa", "Pelajar", "Karyawan"]
KATEGORI_BIAYA = [
    "Bahan pencuci",
    "Listrik dan air",
    "Tenaga kerja",
    "Antar-jemput",
    "Perawatan mesin",
    "Operasional lain",
]
BULAN = [
    "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
    "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
]

st.set_page_config(
    page_title="Wash&Co - Pencatatan Laundry",
    page_icon="🧺",
    layout="wide",
)

st.markdown(
    """
    <style>
        :root {
            --washco-navy: #12304a;
            --washco-blue: #1677a8;
            --washco-aqua: #17b6b0;
            --washco-mist: #edf8fb;
            --washco-ink: #19354b;
            --washco-muted: #668095;
        }
        [data-testid="stAppViewContainer"] {
            background:
                radial-gradient(ellipse at 92% 3%, rgba(23, 182, 176, .11), transparent 30rem),
                linear-gradient(180deg, #f3fbfd 0%, #f7fafc 48%, #eef6fa 100%);
        }
        [data-testid="stHeader"] {background: rgba(243, 251, 253, .86);}
        .block-container {padding-top: 1.4rem; padding-bottom: 3rem; max-width: 1180px;}
        h1, h2, h3, h4 {color: var(--washco-ink);}
        .washco-title {
            font-size: 2.15rem; font-weight: 800; letter-spacing: -1.1px;
            line-height: 1.05; color: #ffffff; margin-bottom: .35rem;
        }
        .washco-hero {
            position: relative; overflow: hidden; display: flex; align-items: center;
            gap: 1rem; padding: 1.25rem 1.5rem; margin-bottom: 1.15rem;
            border: 1px solid rgba(255,255,255,.25); border-radius: 20px;
            background: linear-gradient(112deg, #12304a 0%, #176d91 58%, #17aeb0 100%);
            box-shadow: 0 14px 32px rgba(18, 68, 96, .16);
        }
        .washco-hero::after {
            content: ""; position: absolute; width: 210px; height: 210px;
            right: 7%; top: -135px; border: 1px solid rgba(255,255,255,.18);
            border-radius: 50%; box-shadow: 0 0 0 24px rgba(255,255,255,.045),
                0 0 0 50px rgba(255,255,255,.035);
        }
        .washco-mark {
            z-index: 1; display: grid; place-items: center; flex: 0 0 58px;
            width: 58px; height: 58px; border: 1px solid rgba(255,255,255,.32);
            border-radius: 17px; background: rgba(255,255,255,.15);
            font-size: 1.85rem;
        }
        .washco-brand {z-index: 1;}
        .washco-sub {color: #d7eff4; margin: 0; font-size: .96rem;}
        .washco-tag {
            z-index: 1; margin-left: auto; padding: .48rem .8rem;
            border: 1px solid rgba(255,255,255,.25); border-radius: 999px;
            color: #efffff; background: rgba(255,255,255,.12);
            font-size: .73rem; font-weight: 700; letter-spacing: .08em;
        }
        div[data-testid="stTabs"] > div[role="tablist"] {
            gap: .45rem; border-bottom: 1px solid #d5e7ee;
        }
        div[data-testid="stTabs"] button[role="tab"] {
            border-radius: 11px 11px 0 0; color: #557187; font-weight: 650;
        }
        div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
            color: #116b91; background: rgba(255,255,255,.8);
            border-bottom: 3px solid var(--washco-aqua);
        }
        [data-testid="stMetric"] {
            background: linear-gradient(145deg, #ffffff, #f5fbfd);
            border: 1px solid #dcebf0; border-left: 4px solid var(--washco-aqua);
            padding: 14px 16px; border-radius: 14px;
            box-shadow: 0 5px 16px rgba(28, 79, 104, .055);
        }
        [data-testid="stMetricValue"] {font-size: 1.55rem;}
        [data-testid="stMetricLabel"] {color: var(--washco-muted);}
        div[data-testid="stExpander"] {
            border: 1px solid #d9e9ef; border-radius: 13px;
            background: rgba(255,255,255,.7);
        }
        [data-testid="stDataFrame"], [data-testid="stTable"] {
            border: 1px solid #dcebf0; border-radius: 12px; overflow: hidden;
        }
        [data-testid="stForm"] {
            border: 1px solid #dcebf0; border-radius: 14px;
            background: rgba(255,255,255,.72); padding: 1rem;
        }
        [data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea,
        [data-testid="stNumberInput"] input, [data-testid="stSelectbox"] div[data-baseweb="select"] > div {
            border-color: #c9dfe8; border-radius: 10px;
        }
        .stButton > button, .stDownloadButton > button, .stLinkButton > a {
            border-radius: 10px; font-weight: 650;
            transition: transform .15s ease, box-shadow .15s ease;
        }
        .stButton > button[kind="primary"], .stDownloadButton > button {
            border: 0; color: white;
            background: linear-gradient(105deg, #1478a5, #14a9a7);
            box-shadow: 0 5px 14px rgba(20, 120, 165, .18);
        }
        .stButton > button:hover, .stDownloadButton > button:hover,
        .stLinkButton > a:hover {
            transform: translateY(-1px);
            box-shadow: 0 7px 18px rgba(20, 120, 165, .2);
        }
        [data-testid="stAlert"] {border-radius: 12px;}
        .washco-footer {
            margin-top: 2rem; padding: .85rem 1rem; border: 1px solid #dcebf0;
            border-radius: 12px; color: #668095; background: rgba(255,255,255,.72);
            text-align: center; font-size: .85rem;
        }
        @media (max-width: 640px) {
            .block-container {padding-top: .8rem;}
            .washco-hero {gap: .75rem; padding: 1rem;}
            .washco-mark {flex-basis: 48px; width: 48px; height: 48px;}
            .washco-title {font-size: 1.8rem;}
            .washco-tag {display: none;}
        }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS pelanggan (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nama TEXT NOT NULL,
                telepon TEXT NOT NULL UNIQUE,
                alamat TEXT NOT NULL DEFAULT '',
                jenis TEXT NOT NULL DEFAULT 'Umum',
                dibuat_pada TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS layanan (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nama TEXT NOT NULL UNIQUE,
                harga_per_kg INTEGER NOT NULL,
                durasi_hari INTEGER NOT NULL DEFAULT 1,
                keterangan TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS pesanan (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kode TEXT NOT NULL UNIQUE,
                pelanggan_id INTEGER NOT NULL,
                berat REAL NOT NULL,
                pengambilan TEXT NOT NULL,
                biaya_antar INTEGER NOT NULL DEFAULT 0,
                metode_bayar TEXT NOT NULL,
                status_bayar TEXT NOT NULL DEFAULT 'Belum bayar',
                status_pesanan TEXT NOT NULL DEFAULT 'Baru',
                total INTEGER NOT NULL,
                tanggal_masuk TEXT NOT NULL,
                estimasi_selesai TEXT NOT NULL,
                catatan TEXT NOT NULL DEFAULT '',
                dibuat_pada TEXT NOT NULL,
                FOREIGN KEY (pelanggan_id) REFERENCES pelanggan (id)
            );

            CREATE TABLE IF NOT EXISTS detail_pesanan (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pesanan_id INTEGER NOT NULL,
                layanan_id INTEGER NOT NULL,
                harga_per_kg INTEGER NOT NULL,
                FOREIGN KEY (pesanan_id) REFERENCES pesanan (id) ON DELETE CASCADE,
                FOREIGN KEY (layanan_id) REFERENCES layanan (id)
            );

            CREATE INDEX IF NOT EXISTS idx_pesanan_pelanggan
                ON pesanan (pelanggan_id);
            CREATE INDEX IF NOT EXISTS idx_detail_pesanan
                ON detail_pesanan (pesanan_id);
            """
        )
        kolom_pesanan = {
            kolom["name"]
            for kolom in conn.execute("PRAGMA table_info(pesanan)").fetchall()
        }
        if "jarak_antar_km" not in kolom_pesanan:
            conn.execute(
                "ALTER TABLE pesanan ADD COLUMN jarak_antar_km REAL NOT NULL DEFAULT 0"
            )
        jumlah_layanan = conn.execute("SELECT COUNT(*) FROM layanan").fetchone()[0]
        if jumlah_layanan == 0:
            conn.executemany(
                """
                INSERT INTO layanan (nama, harga_per_kg, durasi_hari, keterangan)
                VALUES (?, ?, ?, ?)
                """,
                [
                    ("Cuci", 7_000, 3, "Cuci bersih, selesai 3 hari"),
                    ("Cuci Setrika", 10_000, 4, "Cuci dan setrika, selesai 3-5 hari"),
                    ("Cuci Setrika Kilat", 15_000, 1, "Cuci setrika ekspres, selesai 1 hari"),
                ],
            )
        rbac.initialize_auth_schema(conn)
        conn.commit()
    finally:
        conn.close()


def get_layanan():
    conn = get_conn()
    try:
        return conn.execute("SELECT * FROM layanan ORDER BY id").fetchall()
    finally:
        conn.close()


def get_signed_in_user():
    conn = get_conn()
    try:
        user_id = st.session_state.get("auth_user_id")
        if user_id is not None:
            user = rbac.get_active_user(conn, user_id)
            if user is None:
                st.session_state.pop("auth_user_id", None)
            else:
                user["account_type"] = "staff"
            return user

        customer_id = st.session_state.get("customer_account_id")
        if customer_id is None:
            return None
        user = rbac.get_active_customer_account(conn, customer_id)
    finally:
        conn.close()
    if user is None:
        st.session_state.pop("customer_account_id", None)
    return user


def get_legacy_owner_password():
    password = os.environ.get("OWNER_PASSWORD")
    if password is not None:
        return password
    try:
        password = st.secrets.get("OWNER_PASSWORD")
    except StreamlitSecretNotFoundError:
        password = None
    return password or rbac.LEGACY_OWNER_PASSWORD


def get_owner_summary():
    conn = get_conn()
    try:
        summary = conn.execute(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE
                       WHEN status_pesanan NOT IN ('Sudah diambil', 'Dibatalkan')
                       THEN 1 ELSE 0
                   END) AS in_progress,
                   SUM(CASE
                       WHEN status_bayar = 'Lunas'
                            AND status_pesanan != 'Dibatalkan'
                       THEN total ELSE 0
                   END) AS paid,
                   SUM(CASE
                       WHEN status_bayar != 'Lunas'
                            AND status_pesanan != 'Dibatalkan'
                       THEN total ELSE 0
                   END) AS unpaid
            FROM pesanan
            """
        ).fetchone()
        services = conn.execute(
            """
            SELECT l.nama,
                   COUNT(DISTINCT CASE
                       WHEN p.status_pesanan != 'Dibatalkan' THEN p.id
                   END) AS jumlah
            FROM layanan l
            LEFT JOIN detail_pesanan d ON d.layanan_id = l.id
            LEFT JOIN pesanan p ON p.id = d.pesanan_id
            GROUP BY l.id, l.nama
            ORDER BY jumlah DESC, l.nama
            """
        ).fetchall()
    finally:
        conn.close()
    return summary, services


def get_customer_details(customer_id):
    conn = get_conn()
    try:
        return conn.execute(
            "SELECT * FROM pelanggan WHERE id = ?", (customer_id,)
        ).fetchone()
    finally:
        conn.close()


def get_customer_orders(customer_id):
    conn = get_conn()
    try:
        return conn.execute(
            """
            SELECT p.kode, p.tanggal_masuk, p.estimasi_selesai,
                   services.daftar_layanan, p.berat, p.total, p.status_pesanan,
                   p.status_bayar, p.metode_bayar
            FROM pesanan p
            JOIN (
                SELECT d.pesanan_id, GROUP_CONCAT(l.nama, ', ') AS daftar_layanan
                FROM detail_pesanan d
                JOIN layanan l ON l.id = d.layanan_id
                GROUP BY d.pesanan_id
            ) services ON services.pesanan_id = p.id
            WHERE p.pelanggan_id = ?
            ORDER BY p.id DESC
            """,
            (customer_id,),
        ).fetchall()
    finally:
        conn.close()


def get_owner_analytics_data(months):
    month_list = business_analytics.previous_months(months)
    if not month_list:
        return month_list, [], [], []
    conn = get_conn()
    try:
        orders = [
            dict(row)
            for row in conn.execute(
                """
                SELECT substr(p.tanggal_masuk, 1, 7) AS month,
                       p.id AS order_id,
                       p.tanggal_masuk AS order_date,
                       p.total,
                       p.status_bayar = 'Lunas' AS paid,
                       p.status_pesanan = 'Dibatalkan' AS cancelled,
                       p.pelanggan_id AS customer_id,
                       (CAST(strftime('%w', p.tanggal_masuk) AS INTEGER) + 6) % 7
                           AS weekday
                FROM pesanan p
                WHERE substr(p.tanggal_masuk, 1, 7) BETWEEN ? AND ?
                """,
                (month_list[0], month_list[-1]),
            )
        ]
        service_orders = [
            dict(row)
            for row in conn.execute(
                """
                SELECT substr(p.tanggal_masuk, 1, 7) AS month,
                       p.id AS order_id,
                       p.status_pesanan = 'Dibatalkan' AS cancelled,
                       p.status_bayar = 'Lunas' AS paid,
                       p.pelanggan_id AS customer_id,
                       l.nama AS service,
                       ROUND(d.harga_per_kg * p.berat) AS total
                FROM pesanan p
                JOIN detail_pesanan d ON d.pesanan_id = p.id
                JOIN layanan l ON l.id = d.layanan_id
                WHERE substr(p.tanggal_masuk, 1, 7) BETWEEN ? AND ?
                """,
                (month_list[0], month_list[-1]),
            )
        ]
        costs = [
            dict(row)
            for row in conn.execute(
                """
                SELECT period, category, amount
                FROM monthly_operating_costs
                WHERE period BETWEEN ? AND ?
                """,
                (month_list[0], month_list[-1]),
            )
        ]
        targets = [
            dict(row)
            for row in conn.execute(
                """
                SELECT period, revenue_target, profit_target
                FROM monthly_targets
                WHERE period BETWEEN ? AND ?
                """,
                (month_list[0], month_list[-1]),
            )
        ]
    finally:
        conn.close()
    return month_list, orders, service_orders, costs, targets


def add_operating_cost(user, period, category, amount, description):
    rbac.require_permission(user["role"], "manage_financial_inputs")
    if category not in KATEGORI_BIAYA:
        raise ValueError("Kategori biaya tidak valid.")
    if amount <= 0:
        raise ValueError("Jumlah biaya harus lebih besar dari 0.")
    if not description.strip():
        raise ValueError("Keterangan biaya wajib diisi.")
    try:
        date.fromisoformat(f"{period}-01")
    except ValueError as error:
        raise ValueError("Pilih bulan biaya yang valid.") from error
    conn = get_conn()
    try:
        with conn:
            cursor = conn.execute(
                """
                INSERT INTO monthly_operating_costs (
                    period, category, amount, description, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    period,
                    category,
                    amount,
                    description.strip(),
                    user["id"],
                    datetime.now().isoformat(timespec="seconds"),
                ),
            )
            rbac.log_action(
                conn, user["id"], "operating_cost_added", cursor.lastrowid,
                f"{period}: {category} · {description.strip()}",
            )
    finally:
        conn.close()


def save_monthly_targets(user, period, revenue_target, profit_target):
    rbac.require_permission(user["role"], "manage_financial_inputs")
    if revenue_target < 0 or profit_target < 0:
        raise ValueError("Target tidak boleh negatif.")
    try:
        date.fromisoformat(f"{period}-01")
    except ValueError as error:
        raise ValueError("Pilih bulan target yang valid.") from error
    conn = get_conn()
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO monthly_targets (
                    period, revenue_target, profit_target, updated_by, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(period) DO UPDATE SET
                    revenue_target = excluded.revenue_target,
                    profit_target = excluded.profit_target,
                    updated_by = excluded.updated_by,
                    updated_at = excluded.updated_at
                """,
                (
                    period,
                    revenue_target,
                    profit_target,
                    user["id"],
                    datetime.now().isoformat(timespec="seconds"),
                ),
            )
            rbac.log_action(
                conn,
                user["id"],
                "monthly_targets_updated",
                period,
                "Target omzet dan laba diperbarui.",
            )
    finally:
        conn.close()


def delete_operating_cost(user, cost_id, reason):
    rbac.require_permission(user["role"], "manage_financial_inputs")
    if not reason.strip():
        raise ValueError("Alasan penghapusan biaya wajib diisi.")
    conn = get_conn()
    try:
        with conn:
            cursor = conn.execute(
                "DELETE FROM monthly_operating_costs WHERE id = ?",
                (cost_id,),
            )
            if cursor.rowcount != 1:
                raise ValueError("Catatan biaya tidak ditemukan.")
            rbac.log_action(
                conn, user["id"], "operating_cost_deleted", cost_id, reason
            )
    finally:
        conn.close()


def get_operating_costs(period=None):
    conn = get_conn()
    try:
        if period:
            rows = conn.execute(
                """
                SELECT id, period, category, amount, description
                FROM monthly_operating_costs
                WHERE period = ?
                ORDER BY id DESC
                """,
                (period,),
            )
        else:
            rows = conn.execute(
                """
                SELECT id, period, category, amount, description
                FROM monthly_operating_costs
                ORDER BY period DESC, id DESC
                LIMIT 100
                """
            )
        return [dict(row) for row in rows.fetchall()]
    finally:
        conn.close()


def get_monthly_targets(period):
    conn = get_conn()
    try:
        return conn.execute(
            """
            SELECT period, revenue_target, profit_target
            FROM monthly_targets
            WHERE period = ?
            """,
            (period,),
        ).fetchone()
    finally:
        conn.close()


def save_order_status(order, status, payment_status, user, reason=""):
    if status not in STATUS_PESANAN:
        raise ValueError("Status pesanan tidak valid.")
    if payment_status not in STATUS_BAYAR:
        raise ValueError("Status pembayaran tidak valid.")
    if status != order["status_pesanan"]:
        rbac.require_permission(user["role"], "update_order_status")
    if payment_status != order["status_bayar"]:
        rbac.require_permission(user["role"], "update_payment")
    if status == "Dibatalkan":
        rbac.require_permission(user["role"], "cancel_order")
        if not reason.strip():
            raise ValueError("Alasan pembatalan wajib diisi.")
    if order["status_pesanan"] == "Dibatalkan" and status != "Dibatalkan":
        rbac.require_permission(user["role"], "cancel_order")

    conn = get_conn()
    try:
        with conn:
            conn.execute(
                """
                UPDATE pesanan
                SET status_pesanan = ?, status_bayar = ?
                WHERE id = ?
                """,
                (status, payment_status, order["id"]),
            )
            if status != order["status_pesanan"]:
                rbac.log_action(
                    conn,
                    user["id"],
                    "order_cancelled" if status == "Dibatalkan" else "order_status_changed",
                    order["kode"],
                    reason,
                )
            if payment_status != order["status_bayar"]:
                rbac.log_action(
                    conn, user["id"], "payment_status_changed", order["kode"]
                )
    finally:
        conn.close()


def update_order_details(
    order,
    user,
    service_id,
    weight,
    pickup_method,
    delivery_distance,
    payment_method,
    note,
    reason,
):
    rbac.require_permission(user["role"], "edit_order")
    if order["status_pesanan"] == "Dibatalkan":
        raise ValueError("Pesanan yang dibatalkan tidak dapat diubah.")
    if not reason.strip():
        raise ValueError("Alasan perubahan pesanan wajib diisi.")
    if not 0.1 <= weight <= 100:
        raise ValueError("Berat cucian harus antara 0,1 dan 100 kg.")
    if pickup_method not in ("Ambil di outlet", "Antar ke alamat"):
        raise ValueError("Metode pengambilan tidak valid.")
    if payment_method not in METODE_BAYAR:
        raise ValueError("Metode pembayaran tidak valid.")
    delivery_required = pickup_method == "Antar ke alamat"
    if delivery_required and delivery_distance <= 0:
        raise ValueError("Jarak pengantaran harus lebih dari 0 km.")

    conn = get_conn()
    try:
        service = conn.execute(
            """
            SELECT id, harga_per_kg, durasi_hari
            FROM layanan
            WHERE id = ?
            """,
            (service_id,),
        ).fetchone()
        if service is None:
            raise ValueError("Layanan tidak ditemukan.")
        old_detail = conn.execute(
            """
            SELECT layanan_id, harga_per_kg
            FROM detail_pesanan
            WHERE pesanan_id = ?
            ORDER BY id
            LIMIT 1
            """,
            (order["id"],),
        ).fetchone()
        service_rate = (
            old_detail["harga_per_kg"]
            if old_detail and old_detail["layanan_id"] == service_id
            else service["harga_per_kg"]
        )
        delivery_fee = (
            int(round(TARIF_ANTAR * delivery_distance)) if delivery_required else 0
        )
        total = int(round(service_rate * weight)) + delivery_fee
        estimate = date.fromisoformat(order["tanggal_masuk"]) + timedelta(
            days=service["durasi_hari"]
        )
        with conn:
            conn.execute(
                """
                UPDATE pesanan
                SET berat = ?, pengambilan = ?, jarak_antar_km = ?,
                    biaya_antar = ?, metode_bayar = ?, total = ?,
                    estimasi_selesai = ?, catatan = ?
                WHERE id = ?
                """,
                (
                    weight,
                    pickup_method,
                    delivery_distance if delivery_required else 0,
                    delivery_fee,
                    payment_method,
                    total,
                    estimate.isoformat(),
                    note.strip(),
                    order["id"],
                ),
            )
            conn.execute(
                "DELETE FROM detail_pesanan WHERE pesanan_id = ?",
                (order["id"],),
            )
            conn.execute(
                """
                INSERT INTO detail_pesanan (pesanan_id, layanan_id, harga_per_kg)
                VALUES (?, ?, ?)
                """,
                (order["id"], service_id, service_rate),
            )
            rbac.log_action(
                conn, user["id"], "order_details_changed", order["kode"], reason
            )
    finally:
        conn.close()


def get_orders():
    conn = get_conn()
    try:
        return conn.execute(
            """
            SELECT p.*, pl.nama, pl.telepon, pl.alamat, pl.jenis,
                   GROUP_CONCAT(l.nama, ', ') AS daftar_layanan
            FROM pesanan p
            JOIN pelanggan pl ON pl.id = p.pelanggan_id
            JOIN detail_pesanan d ON d.pesanan_id = p.id
            JOIN layanan l ON l.id = d.layanan_id
            GROUP BY p.id
            ORDER BY p.id DESC
            """
        ).fetchall()
    finally:
        conn.close()


def get_order_by_kode(kode):
    conn = get_conn()
    try:
        return conn.execute(
            """
            SELECT p.*, pl.nama, pl.telepon, pl.alamat, pl.jenis,
                   GROUP_CONCAT(l.nama, ', ') AS daftar_layanan
            FROM pesanan p
            JOIN pelanggan pl ON pl.id = p.pelanggan_id
            JOIN detail_pesanan d ON d.pesanan_id = p.id
            JOIN layanan l ON l.id = d.layanan_id
            WHERE p.kode = ?
            GROUP BY p.id
            """,
            (kode,),
        ).fetchone()
    finally:
        conn.close()


def get_order_details(pesanan_id):
    conn = get_conn()
    try:
        return conn.execute(
            """
            SELECT d.harga_per_kg, l.nama
            FROM detail_pesanan d
            JOIN layanan l ON l.id = d.layanan_id
            WHERE d.pesanan_id = ?
            ORDER BY d.id
            """,
            (pesanan_id,),
        ).fetchall()
    finally:
        conn.close()


def get_order_service_id(pesanan_id):
    conn = get_conn()
    try:
        row = conn.execute(
            """
            SELECT layanan_id
            FROM detail_pesanan
            WHERE pesanan_id = ?
            ORDER BY id
            LIMIT 1
            """,
            (pesanan_id,),
        ).fetchone()
        return row["layanan_id"] if row else None
    finally:
        conn.close()


def simpan_pesanan(
    nama,
    telepon,
    alamat,
    jenis,
    layanan_terpilih,
    berat,
    antar,
    jarak_antar_km,
    metode_bayar,
    sudah_bayar,
    catatan,
    authenticated_customer_id=None,
):
    """Simpan pelanggan, pesanan, dan rincian layanan. Mengembalikan kode pesanan."""
    sekarang = datetime.now().replace(microsecond=0)
    tanggal_masuk = sekarang.date()
    estimasi = tanggal_masuk + timedelta(
        days=max(layanan["durasi_hari"] for layanan in layanan_terpilih)
    )

    biaya_layanan = int(
        round(sum(layanan["harga_per_kg"] for layanan in layanan_terpilih) * berat)
    )
    biaya_antar = int(round(TARIF_ANTAR * jarak_antar_km)) if antar else 0
    total = biaya_layanan + biaya_antar

    conn = get_conn()
    try:
        cur = conn.cursor()
        account = None
        if authenticated_customer_id is not None:
            account = cur.execute(
                """
                SELECT ca.customer_id, p.telepon
                FROM customer_accounts ca
                JOIN pelanggan p ON p.id = ca.customer_id
                WHERE ca.id = ? AND ca.is_active = 1
                """,
                (authenticated_customer_id,),
            ).fetchone()
            if account is None:
                raise PermissionError("Akun pelanggan tidak aktif.")
            if normalisasi_telepon(telepon) != account["telepon"]:
                raise PermissionError(
                    "Pesanan tidak sesuai dengan identitas akun pelanggan."
                )
            sudah_bayar = False

        pelanggan = cur.execute(
            "SELECT id FROM pelanggan WHERE telepon = ?", (telepon,)
        ).fetchone()

        if account is not None:
            pelanggan_id = account["customer_id"]
        elif pelanggan:
            pelanggan_id = pelanggan["id"]
            cur.execute(
                "UPDATE pelanggan SET nama = ?, alamat = ?, jenis = ? WHERE id = ?",
                (nama, alamat, jenis, pelanggan_id),
            )
        else:
            pelanggan_id = cur.execute(
                """
                INSERT INTO pelanggan (nama, telepon, alamat, jenis, dibuat_pada)
                VALUES (?, ?, ?, ?, ?)
                """,
                (nama, telepon, alamat, jenis, sekarang.isoformat()),
            ).lastrowid

        next_id = cur.execute(
            "SELECT COALESCE(MAX(id), 0) + 1 FROM pesanan"
        ).fetchone()[0]
        kode = f"WC-{next_id:04d}"

        pesanan_id = cur.execute(
            """
            INSERT INTO pesanan (
                kode, pelanggan_id, berat, pengambilan, jarak_antar_km, biaya_antar,
                metode_bayar, status_bayar, status_pesanan, total,
                tanggal_masuk, estimasi_selesai, catatan, dibuat_pada
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Baru', ?, ?, ?, ?, ?)
            """,
            (
                kode,
                pelanggan_id,
                berat,
                "Antar ke alamat" if antar else "Ambil di outlet",
                jarak_antar_km if antar else 0,
                biaya_antar,
                metode_bayar,
                "Lunas" if sudah_bayar else "Belum bayar",
                total,
                tanggal_masuk.isoformat(),
                estimasi.isoformat(),
                catatan,
                sekarang.isoformat(),
            ),
        ).lastrowid

        cur.executemany(
            """
            INSERT INTO detail_pesanan (pesanan_id, layanan_id, harga_per_kg)
            VALUES (?, ?, ?)
            """,
            [
                (pesanan_id, layanan["id"], layanan["harga_per_kg"])
                for layanan in layanan_terpilih
            ],
        )
        conn.commit()
        return kode
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Utilitas
# ---------------------------------------------------------------------------
def rupiah(nilai):
    return "Rp" + f"{int(round(nilai)):,}".replace(",", ".")


def tanggal_indo(iso):
    try:
        d = date.fromisoformat(str(iso)[:10])
        return f"{d.day:02d} {BULAN[d.month - 1]} {d.year}"
    except (ValueError, TypeError):
        return str(iso)


def waktu_indo(stamp):
    try:
        return datetime.fromisoformat(str(stamp)).strftime("%d/%m/%Y %H:%M")
    except (ValueError, TypeError):
        return str(stamp)


def normalisasi_telepon(nomor):
    angka = re.sub(r"\D", "", nomor or "")
    if angka.startswith("62"):
        angka = "0" + angka[2:]
    return angka


def label_layanan(layanan):
    return (
        f"{layanan['nama']} - {rupiah(layanan['harga_per_kg'])}/kg "
        f"(selesai {layanan['durasi_hari']} hari)"
    )


# ---------------------------------------------------------------------------
# Komponen halaman
# ---------------------------------------------------------------------------
def render_struk(kode):
    order = get_order_by_kode(kode)
    if order is None:
        st.warning("Pesanan tidak ditemukan.")
        return

    details = get_order_details(order["id"])
    biaya_layanan = sum(
        int(round(detail["harga_per_kg"] * order["berat"])) for detail in details
    )

    with st.container(border=True):
        st.markdown(
            "<h2 style='text-align:center; margin-bottom:0;'>Wash&amp;Co</h2>",
            unsafe_allow_html=True,
        )
        st.markdown(
            "<p style='text-align:center; color:#6b7280; margin-top:0;'>"
            "Struk laundry</p>",
            unsafe_allow_html=True,
        )
        st.caption(
            f"Kode {order['kode']} · dibuat {waktu_indo(order['dibuat_pada'])}"
        )
        st.divider()

        kiri, kanan = st.columns(2)
        with kiri:
            st.markdown(f"**Pelanggan**  \n{order['nama']}")
            st.markdown(f"**Telepon / WhatsApp**  \n{order['telepon']}")
        with kanan:
            st.markdown(f"**Alamat**  \n{order['alamat']}")
            st.markdown(f"**Jenis pelanggan**  \n{order['jenis']}")

        st.divider()
        st.markdown("**Rincian layanan**")
        tabel = pd.DataFrame(
            [
                {
                    "Layanan": detail["nama"],
                    "Harga/kg": rupiah(detail["harga_per_kg"]),
                    "Berat": f"{order['berat']:.1f} kg",
                    "Subtotal": rupiah(detail["harga_per_kg"] * order["berat"]),
                }
                for detail in details
            ]
        )
        st.table(tabel)

        st.divider()
        kiri, kanan = st.columns([2, 1])
        with kiri:
            st.write(f"Biaya layanan: **{rupiah(biaya_layanan)}**")
            jarak_antar = float(order["jarak_antar_km"] or 0)
            label_biaya_antar = (
                f"Biaya antar ({jarak_antar:.1f} km × "
                f"{rupiah(TARIF_ANTAR)}/km)"
                if jarak_antar
                else "Biaya antar"
            )
            st.write(f"{label_biaya_antar}: **{rupiah(order['biaya_antar'])}**")
            st.write(f"Estimasi selesai: **{tanggal_indo(order['estimasi_selesai'])}**")
            st.write(f"Status pesanan: **{order['status_pesanan']}**")
            st.write(
                f"Pembayaran: **{order['metode_bayar']} · {order['status_bayar']}**"
            )
            if order["catatan"]:
                st.write(f"Catatan: **{order['catatan']}**")
        with kanan:
            st.metric("Total", rupiah(order["total"]))

    st.download_button(
        "Unduh struk (.pdf)",
        data=buat_pdf_struk(order, details),
        file_name=f"struk-{order['kode']}.pdf",
        mime="application/pdf",
        key=f"unduh_{order['kode']}",
    )


def buat_pdf_struk(order, details):
    buffer = BytesIO()
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="ReceiptTitle",
            parent=styles["Title"],
            alignment=TA_CENTER,
            textColor=colors.HexColor("#1f2937"),
            spaceAfter=2,
        )
    )
    styles.add(
        ParagraphStyle(
            name="ReceiptSubtitle",
            parent=styles["Normal"],
            alignment=TA_CENTER,
            textColor=colors.HexColor("#6b7280"),
            spaceAfter=14,
        )
    )
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"Struk {order['kode']} - Wash&Co",
        author="Wash&Co",
    )
    story = [
        Paragraph("Wash&amp;Co", styles["ReceiptTitle"]),
        Paragraph("Struk laundry", styles["ReceiptSubtitle"]),
        Paragraph(
            f"<b>Kode pesanan:</b> {escape(str(order['kode']))}"
            f"&nbsp;&nbsp;&nbsp; <b>Tanggal:</b> "
            f"{escape(waktu_indo(order['dibuat_pada']))}",
            styles["Normal"],
        ),
        Spacer(1, 8),
    ]

    customer_rows = [
        ["Pelanggan", Paragraph(escape(str(order["nama"])), styles["Normal"])],
        [
            "Telepon / WhatsApp",
            Paragraph(escape(str(order["telepon"])), styles["Normal"]),
        ],
        ["Alamat", Paragraph(escape(str(order["alamat"])), styles["Normal"])],
        [
            "Jenis pelanggan",
            Paragraph(escape(str(order["jenis"])), styles["Normal"]),
        ],
    ]
    customer_table = Table(customer_rows, colWidths=[42 * mm, 128 * mm])
    customer_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#6b7280")),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("LINEBELOW", (0, -1), (-1, -1), 0.6, colors.HexColor("#d1d5db")),
            ]
        )
    )
    story.extend(
        [
            customer_table,
            Spacer(1, 14),
            Paragraph("Rincian layanan", styles["Heading3"]),
        ]
    )

    detail_rows = [["Layanan", "Harga/kg", "Berat", "Subtotal"]]
    for detail in details:
        detail_rows.append(
            [
                Paragraph(escape(str(detail["nama"])), styles["Normal"]),
                rupiah(detail["harga_per_kg"]),
                f"{order['berat']:.1f} kg",
                rupiah(detail["harga_per_kg"] * order["berat"]),
            ]
        )
    detail_table = Table(
        detail_rows,
        colWidths=[66 * mm, 32 * mm, 27 * mm, 45 * mm],
        repeatRows=1,
    )
    detail_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f6")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#374151")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d1d5db")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.extend([detail_table, Spacer(1, 14)])

    jarak_antar = float(order["jarak_antar_km"] or 0)
    label_biaya_antar = (
        f"Biaya antar ({jarak_antar:.1f} km x {rupiah(TARIF_ANTAR)}/km)"
        if jarak_antar
        else "Biaya antar"
    )
    totals_rows = [
        ["Biaya layanan", rupiah(order["total"] - order["biaya_antar"])],
        [label_biaya_antar, rupiah(order["biaya_antar"])],
        ["TOTAL", rupiah(order["total"])],
    ]
    totals_table = Table(totals_rows, colWidths=[130 * mm, 40 * mm])
    totals_table.setStyle(
        TableStyle(
            [
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.HexColor("#9ca3af")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, -1), (-1, -1), 12),
            ]
        )
    )
    story.extend(
        [
            totals_table,
            Spacer(1, 12),
            Paragraph(
                f"<b>Estimasi selesai:</b> "
                f"{escape(tanggal_indo(order['estimasi_selesai']))}",
                styles["Normal"],
            ),
            Paragraph(
                f"<b>Status pesanan:</b> {escape(str(order['status_pesanan']))}",
                styles["Normal"],
            ),
            Paragraph(
                f"<b>Pembayaran:</b> {escape(str(order['metode_bayar']))} - "
                f"{escape(str(order['status_bayar']))}",
                styles["Normal"],
            ),
            Paragraph(
                f"<b>Catatan:</b> {escape(str(order['catatan'] or '-'))}",
                styles["Normal"],
            ),
            Spacer(1, 18),
            Paragraph(
                "Terima kasih telah menggunakan layanan Wash&amp;Co.",
                styles["ReceiptSubtitle"],
            ),
        ]
    )
    doc.build(story)
    return buffer.getvalue()


def render_dashboard():
    user = get_signed_in_user()
    if user is None:
        conn = get_conn()
        try:
            needs_setup = rbac.active_user_count(conn) == 0
        finally:
            conn.close()
        if needs_setup:
            st.markdown("### Migrasi akun owner")
            st.info(
                "Masukkan sandi dashboard owner lama untuk membuat akun Owner "
                "dan Kepala. Ini hanya dapat dilakukan sekali. Setelah migrasi, "
                "sandi lama tidak berlaku; gunakan sandi baru minimal 12 karakter."
            )
            with st.form("initial_accounts_form"):
                legacy_password = st.text_input(
                    "Sandi dashboard owner lama", type="password"
                )
                st.markdown("#### Akun Owner")
                owner_username = st.text_input("Username Owner")
                owner_name = st.text_input("Nama Owner")
                owner_password = st.text_input(
                    "Kata sandi Owner", type="password"
                )
                st.markdown("#### Akun Kepala")
                head_username = st.text_input("Username Kepala")
                head_name = st.text_input("Nama Kepala")
                head_password = st.text_input(
                    "Kata sandi Kepala", type="password"
                )
                create_accounts = st.form_submit_button(
                    "Migrasikan akun", type="primary"
                )
            if create_accounts:
                conn = get_conn()
                try:
                    rbac.create_initial_accounts(
                        conn,
                        legacy_password,
                        get_legacy_owner_password(),
                        {
                            "username": owner_username,
                            "display_name": owner_name,
                            "password": owner_password,
                        },
                        {
                            "username": head_username,
                            "display_name": head_name,
                            "password": head_password,
                        },
                    )
                except (ValueError, sqlite3.IntegrityError) as error:
                    st.error(
                        str(error)
                        if isinstance(error, ValueError)
                        else "Username sudah digunakan. Pilih username yang berbeda."
                    )
                else:
                    st.success("Akun awal dibuat. Silakan masuk.")
                    st.rerun()
                finally:
                    conn.close()
            return

        st.markdown("### Masuk ke dashboard")
        with st.form("user_login_form"):
            username = st.text_input("Username")
            password = st.text_input("Kata sandi", type="password")
            submitted = st.form_submit_button("Masuk", type="primary")
        if submitted:
            conn = get_conn()
            try:
                user = rbac.authenticate_user(conn, username, password)
            finally:
                conn.close()
            if user is None:
                st.error("Username atau kata sandi salah.")
            else:
                st.session_state["auth_user_id"] = user["id"]
                st.rerun()
        return

    st.caption(f"Masuk sebagai **{user['display_name']} · {user['role']}**")
    if st.button("Keluar dari dashboard", key="user_logout"):
        st.session_state.pop("auth_user_id", None)
        st.session_state.pop("customer_account_id", None)
        st.rerun()

    if st.session_state.get("owner_flash"):
        st.success(st.session_state.pop("owner_flash"))

    if user["role"] == rbac.ROLE_OWNER:
        if not rbac.has_permission(user["role"], "view_owner_dashboard"):
            st.error("Akses dashboard Owner tidak diizinkan.")
            return
        render_owner_dashboard(user)
        render_change_password(user)
        return

    if user["role"] == rbac.ROLE_END_USER:
        if user.get("must_change_password"):
            st.warning("Silakan ganti kata sandi sementara sebelum melanjutkan.")
            render_change_password(user)
            return
        render_customer_dashboard(user)
        return

    if not rbac.has_permission(user["role"], "view_orders"):
        st.error("Akun ini tidak memiliki akses operasional.")
        return

    render_operational_dashboard(user)
    if rbac.has_permission(user["role"], "manage_staff"):
        render_staff_management(user)
        render_customer_account_management(user)
        render_financial_input_management(user)
        render_audit_history(user)
    if rbac.has_permission(user["role"], "change_password"):
        render_change_password(user)


def render_owner_dashboard(user):
    rbac.require_permission(user["role"], "view_owner_dashboard")
    summary, services = get_owner_summary()
    total_pesanan = summary["total"] or 0
    aktif = summary["in_progress"] or 0
    pendapatan = summary["paid"] or 0
    belum_bayar = summary["unpaid"] or 0

    st.markdown("### Ringkasan usaha")
    st.caption(
        "Ringkasan ini hanya-baca. Owner tidak dapat membuka daftar, "
        "kontak pelanggan, atau mengubah data operasional."
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total pesanan", total_pesanan)
    c2.metric("Masih diproses", aktif)
    c3.markdown("**Ringkasan keuangan**")
    c3.metric("Pendapatan (lunas)", rupiah(pendapatan))
    c3.caption(f"Belum dibayar: {rupiah(belum_bayar)}")
    if not services:
        c4.info("Belum ada data layanan.")
    else:
        service_counts = [service["jumlah"] for service in services]
        best_count = max(service_counts)
        least_count = min(service_counts)
        best = [
            service["nama"]
            for service in services
            if service["jumlah"] == best_count
        ]
        least = [
            service["nama"]
            for service in services
            if service["jumlah"] == least_count
        ]
        c4.markdown("**Popularitas layanan**")
        c4.write(f"Terlaris: **{', '.join(best)}**")
        c4.caption(f"{best_count} pesanan")
        c4.write(f"Paling sedikit: **{', '.join(least)}**")
        c4.caption(
            f"{least_count} pesanan · berlaku untuk seluruh data"
        )

    st.divider()
    render_owner_analytics(user)


def render_owner_analytics(user):
    rbac.require_permission(user["role"], "view_owner_dashboard")
    st.markdown("### Tren dan indikator usaha")
    controls = st.columns([1, 1, 2])
    months_count = controls[0].selectbox(
        "Rentang tren",
        [6, 12],
        format_func=lambda value: f"{value} bulan terakhir",
        key="owner_trend_months",
    )
    use_demo = controls[1].checkbox(
        "Simulasi data contoh",
        value=False,
        help="Data simulasi hanya untuk tampilan dan tidak disimpan ke database.",
        key="owner_demo_data",
    )
    if use_demo:
        orders, costs, targets = business_analytics.make_demo_data()
        service_orders = orders
        st.info("Menampilkan data simulasi. Data nyata tidak diubah.")
    else:
        month_list, orders, service_orders, costs, targets = (
            get_owner_analytics_data(months_count)
        )

    month_list = business_analytics.previous_months(months_count)
    if not orders and not use_demo:
        st.info(
            "Belum ada data pesanan pada rentang ini. Kepala dapat mencatat "
            "target dan biaya di dashboard operasional."
        )
    monthly = business_analytics.build_monthly_analytics(
        month_list, orders, costs, targets
    )
    if monthly.empty:
        st.info("Belum ada data untuk ditampilkan.")
        return

    current_period = monthly.iloc[-1]
    today = date.today()
    week_start = today - timedelta(days=6)
    today_orders = [
        order
        for order in orders
        if order["paid"]
        and not order["cancelled"]
        and order.get("order_date") == today.isoformat()
    ]
    week_orders = [
        order
        for order in orders
        if order["paid"]
        and not order["cancelled"]
        and week_start.isoformat() <= order.get("order_date", "") <= today.isoformat()
    ]
    metrics = st.columns(4)
    metrics[0].metric(
        "Omzet lunas hari ini",
        rupiah(sum(order["total"] for order in today_orders)),
        f"{len(today_orders)} pesanan",
    )
    metrics[1].metric(
        "Omzet lunas 7 hari",
        rupiah(sum(order["total"] for order in week_orders)),
        f"{len(week_orders)} pesanan",
    )
    metrics[2].metric(
        "Omzet lunas bulan ini", rupiah(current_period["Omzet lunas"])
    )
    if pd.isna(current_period["Laba setelah biaya tercatat"]):
        metrics[3].metric("Laba tercatat bulan ini", "Belum tersedia")
        metrics[3].caption("Belum ada biaya tercatat untuk bulan ini.")
    else:
        metrics[3].metric(
            "Estimasi laba setelah biaya",
            rupiah(current_period["Laba setelah biaya tercatat"]),
        )
        metrics[3].caption("Omzet lunas dikurangi biaya yang sudah dicatat.")
    if pd.isna(current_period["Target laba"]):
        st.caption("Target laba bulan ini belum diatur.")
    elif pd.isna(current_period["Laba setelah biaya tercatat"]):
        st.caption(
            f"Target laba bulan ini: {rupiah(current_period['Target laba'])}; "
            "capaian belum dapat dihitung tanpa catatan biaya."
        )
    elif current_period["Target laba"]:
        profit_progress = (
            current_period["Laba setelah biaya tercatat"]
            / current_period["Target laba"]
        )
        st.caption(
            f"Capaian target laba: {profit_progress:.0%} "
            f"(target {rupiah(current_period['Target laba'])})."
        )
    else:
        st.caption("Target laba bulan ini adalah Rp0.")
    if pd.isna(current_period["Target omzet"]):
        st.caption("Target omzet bulan ini belum diatur.")
    elif current_period["Target omzet"]:
        progress = current_period["Omzet lunas"] / current_period["Target omzet"]
        st.progress(
            min(float(progress), 1.0),
            text=f"Capaian target omzet: {progress:.0%}",
        )
    else:
        st.caption("Target omzet bulan ini adalah Rp0.")

    st.markdown("#### Tren omzet dan biaya")
    chart = monthly.set_index("Bulan")[
        ["Omzet lunas", "Biaya tercatat", "Target omzet"]
    ]
    st.line_chart(
        chart,
        y_label="Rupiah",
        color=["#1677a8", "#e79b38", "#17b6b0"],
    )
    st.caption(
        "Laba adalah estimasi berdasarkan biaya yang sudah dicatat; "
        "kelengkapan biaya belum dapat dipastikan oleh sistem."
    )
    st.dataframe(
        monthly,
        hide_index=True,
        width="stretch",
        column_config={
            "Omzet lunas": st.column_config.NumberColumn(format="Rp %d"),
            "Biaya tercatat": st.column_config.NumberColumn(format="Rp %d"),
            "Laba setelah biaya tercatat": st.column_config.NumberColumn(
                format="Rp %d"
            ),
            "Target omzet": st.column_config.NumberColumn(format="Rp %d"),
            "Target laba": st.column_config.NumberColumn(format="Rp %d"),
        },
    )

    st.markdown("#### Layanan dan pelanggan")
    service_summary = {}
    for order in service_orders:
        if order.get("cancelled"):
            continue
        summary = service_summary.setdefault(
            order["service"], {"order_ids": set(), "revenue": 0}
        )
        summary["order_ids"].add(order.get("order_id"))
        if order.get("paid"):
            summary["revenue"] += int(
                order.get("service_revenue", order["total"])
            )
    service_table = pd.DataFrame(
        [
            {
                "Layanan": service["nama"],
                "Jumlah pesanan": len(
                    service_summary.get(service["nama"], {}).get("order_ids", set())
                ),
                "Omzet lunas": service_summary.get(
                    service["nama"], {}
                ).get("revenue", 0),
            }
            for service in get_layanan()
        ]
    ).sort_values(
        ["Jumlah pesanan", "Layanan"],
        ascending=[False, True],
        ignore_index=True,
    )
    left, right = st.columns([1.2, 1])
    with left:
        st.caption("Peringkat berdasarkan jumlah pesanan, bukan berat cucian.")
        st.dataframe(
            service_table.head(5),
            hide_index=True,
            width="stretch",
            column_config={
                "Omzet lunas": st.column_config.NumberColumn(format="Rp %d")
            },
        )
        if not service_table.empty:
            top = service_table.iloc[0]
            least = service_table.iloc[-1]
            st.write(
                f"**Terlaris:** {top['Layanan']} "
                f"({int(top['Jumlah pesanan'])} pesanan)"
            )
            st.write(
                f"**Paling sedikit:** {least['Layanan']} "
                f"({int(least['Jumlah pesanan'])} pesanan)"
            )
    with right:
        insights = business_analytics.customer_and_workload_insights(orders)
        st.metric(
            "Pelanggan berulang",
            f"{insights['repeat_rate']:.0%}",
            help=(
                f"{insights['returning_customers']} dari "
                f"{insights['unique_customers']} pelanggan melakukan lebih "
                "dari satu pesanan pada rentang terpilih."
            ),
        )
        if insights["busiest_weekday"] is None:
            st.info("Belum ada data hari pesanan tersibuk.")
        else:
            st.metric(
                "Hari pesanan tersibuk",
                insights["busiest_weekday"],
                f"{insights['busiest_weekday_orders']} pesanan",
            )


def render_operational_dashboard(user):
    rbac.require_permission(user["role"], "view_orders")
    orders = get_orders()
    total_pesanan = len(orders)
    aktif = sum(
        1
        for o in orders
        if o["status_pesanan"] not in ("Sudah diambil", "Dibatalkan")
    )
    pendapatan = sum(
        o["total"]
        for o in orders
        if o["status_bayar"] == "Lunas"
        and o["status_pesanan"] != "Dibatalkan"
    )
    belum_bayar = sum(
        o["total"]
        for o in orders
        if o["status_bayar"] != "Lunas"
        and o["status_pesanan"] != "Dibatalkan"
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total pesanan", total_pesanan)
    c2.metric("Masih diproses", aktif)
    c3.metric("Pendapatan (lunas)", rupiah(pendapatan))
    c4.metric("Belum dibayar", rupiah(belum_bayar))

    st.markdown("### Daftar pesanan")

    if not orders:
        st.info(
            "Belum ada pesanan. Buat pesanan pertama dari **Dashboard pelanggan**."
        )
    else:
        data = pd.DataFrame(
            {
                "Kode": [o["kode"] for o in orders],
                "Tanggal": [tanggal_indo(o["tanggal_masuk"]) for o in orders],
                "Pelanggan": [o["nama"] for o in orders],
                "Telepon": [o["telepon"] for o in orders],
                "Layanan": [o["daftar_layanan"] for o in orders],
                "Berat": [o["berat"] for o in orders],
                "Jarak antar (km)": [
                    f"{float(o['jarak_antar_km']):.1f}"
                    if o["jarak_antar_km"]
                    else "-"
                    for o in orders
                ],
                "Biaya antar": [o["biaya_antar"] for o in orders],
                "Metode": [o["metode_bayar"] for o in orders],
                "Pembayaran": [o["status_bayar"] for o in orders],
                "Status": [o["status_pesanan"] for o in orders],
                "Total": [o["total"] for o in orders],
                "Tanggal ISO": [o["tanggal_masuk"] for o in orders],
            }
        )

        f1, f2, f3 = st.columns([1.2, 1.2, 2])
        filter_status = f1.selectbox(
            "Status pesanan",
            ["Semua"] + STATUS_PESANAN,
            key="filter_status",
        )
        filter_metode = f2.selectbox(
            "Metode bayar",
            ["Semua"] + METODE_BAYAR,
            key="filter_metode",
        )
        cari = f3.text_input(
            "Cari kode / nama / telepon",
            key="cari_owner",
            placeholder="Contoh: WC-0001 atau kia",
        )

        filtered = data.copy()
        if filter_status != "Semua":
            filtered = filtered[filtered["Status"] == filter_status]
        if filter_metode != "Semua":
            filtered = filtered[filtered["Metode"] == filter_metode]
        if cari.strip():
            teks = cari.strip().lower()
            gabungan = (
                filtered["Kode"].astype(str)
                + " "
                + filtered["Pelanggan"].astype(str)
                + " "
                + filtered["Telepon"].astype(str)
            )
            filtered = filtered[
                gabungan.str.lower().str.contains(teks, regex=False)
            ]

        if filtered.empty:
            st.info("Tidak ada pesanan yang sesuai filter.")
        else:
            tampil = filtered.drop(columns=["Tanggal ISO"]).copy()
            tampil["Berat"] = tampil["Berat"].map(lambda x: f"{float(x):.1f} kg")
            tampil["Biaya antar"] = tampil["Biaya antar"].map(
                lambda x: rupiah(x) if x else "Gratis"
            )
            tampil["Total"] = tampil["Total"].map(rupiah)
            st.dataframe(tampil, hide_index=True, width="stretch")
            st.caption(f"{len(filtered)} pesanan ditampilkan")

            lunas = filtered[filtered["Pembayaran"] == "Lunas"]
            if not lunas.empty:
                st.markdown("### Pendapatan lunas per tanggal")
                grafik = (
                    lunas.assign(
                        Tanggal=pd.to_datetime(lunas["Tanggal ISO"])
                    )
                    .groupby("Tanggal")["Total"]
                    .sum()
                    .sort_index()
                    .asfreq("D", fill_value=0)
                    .rename_axis("Tanggal")
                    .rename("Pendapatan (Rp)")
                )
                rentang_tanggal = pd.date_range(
                    grafik.index.min() - pd.Timedelta(days=1),
                    grafik.index.max() + pd.Timedelta(days=1),
                    freq="D",
                )
                grafik = grafik.reindex(rentang_tanggal, fill_value=0)
                st.line_chart(
                    grafik,
                    x_label="Tanggal",
                    y_label="Pendapatan (Rp)",
                    color="#17b6b0",
                )

        with st.expander("Ubah status pesanan atau pembayaran"):
            peta_pesanan = {
                f"{o['kode']} - {o['nama']}": o for o in orders
            }
            label = st.selectbox(
                "Pilih pesanan",
                list(peta_pesanan.keys()),
                key="ubah_pesanan",
            )
            pesanan = peta_pesanan[label]
            can_cancel = rbac.has_permission(user["role"], "cancel_order")
            allowed_statuses = (
                STATUS_PESANAN
                if can_cancel
                else [
                    status
                    for status in STATUS_PESANAN
                    if status != "Dibatalkan"
                ]
            )
            if pesanan["status_pesanan"] == "Dibatalkan" and not can_cancel:
                allowed_statuses = ["Dibatalkan"]

            kiri, kanan = st.columns(2)
            status_sekarang = (
                allowed_statuses.index(pesanan["status_pesanan"])
                if pesanan["status_pesanan"] in allowed_statuses
                else 0
            )
            bayar_sekarang = (
                STATUS_BAYAR.index(pesanan["status_bayar"])
                if pesanan["status_bayar"] in STATUS_BAYAR
                else 0
            )
            status_baru = kiri.selectbox(
                "Status pesanan",
                allowed_statuses,
                index=status_sekarang,
                key=f"status_{pesanan['id']}",
            )
            bayar_baru = kanan.selectbox(
                "Status pembayaran",
                STATUS_BAYAR,
                index=bayar_sekarang,
                key=f"bayar_{pesanan['id']}",
            )
            alasan = ""
            if can_cancel and status_baru == "Dibatalkan":
                alasan = st.text_input(
                    "Alasan pembatalan wajib diisi",
                    key=f"alasan_batal_{pesanan['id']}",
                )

            if st.button(
                "Simpan status",
                type="primary",
                key=f"ubah_status_{pesanan['id']}",
            ):
                try:
                    save_order_status(
                        pesanan,
                        status_baru,
                        bayar_baru,
                        user,
                        reason=alasan,
                    )
                except (ValueError, PermissionError) as error:
                    st.error(str(error))
                else:
                    st.session_state["owner_flash"] = (
                        f"Pesanan {pesanan['kode']} berhasil diperbarui."
                    )
                    st.rerun()

        if rbac.has_permission(user["role"], "edit_order"):
            with st.expander("Ubah detail pesanan"):
                edit_labels = {
                    f"{o['kode']} - {o['nama']}": o for o in orders
                    if o["status_pesanan"] != "Dibatalkan"
                }
                if edit_labels:
                    selected_label = st.selectbox(
                        "Pilih pesanan untuk diubah",
                        list(edit_labels),
                        key="edit_order_select",
                    )
                    selected_order = edit_labels[selected_label]
                    service_options = get_layanan()
                    current_service_id = get_order_service_id(
                        selected_order["id"]
                    )
                    service_ids = [service["id"] for service in service_options]
                    current_service_index = (
                        service_ids.index(current_service_id)
                        if current_service_id in service_ids
                        else 0
                    )
                    service_id = st.selectbox(
                        "Layanan",
                        service_ids,
                        index=current_service_index,
                        format_func=lambda value: next(
                            service["nama"]
                            for service in service_options
                            if service["id"] == value
                        ),
                        key=f"edit_order_service_{selected_order['id']}",
                    )
                    edit_weight = st.number_input(
                        "Berat cucian (kg)",
                        min_value=0.1,
                        max_value=100.0,
                        value=float(selected_order["berat"]),
                        step=0.1,
                        key=f"edit_order_weight_{selected_order['id']}",
                    )
                    pickup_options = ("Ambil di outlet", "Antar ke alamat")
                    current_pickup = (
                        "Antar ke alamat"
                        if selected_order["pengambilan"] == "Antar ke alamat"
                        else "Ambil di outlet"
                    )
                    pickup = st.selectbox(
                        "Pengambilan",
                        pickup_options,
                        index=pickup_options.index(current_pickup),
                        key=f"edit_order_pickup_{selected_order['id']}",
                    )
                    edit_distance = (
                        st.number_input(
                            "Jarak antar (km)",
                            min_value=0.1,
                            max_value=500.0,
                            value=max(
                                float(selected_order["jarak_antar_km"]), 0.1
                            ),
                            step=0.1,
                            key=f"edit_order_distance_{selected_order['id']}",
                        )
                        if pickup == "Antar ke alamat"
                        else 0.0
                    )
                    payment_options = METODE_BAYAR
                    current_payment_method = (
                        selected_order["metode_bayar"]
                        if selected_order["metode_bayar"] in payment_options
                        else payment_options[0]
                    )
                    edit_payment_method = st.selectbox(
                        "Metode pembayaran",
                        payment_options,
                        index=payment_options.index(current_payment_method),
                        key=f"edit_order_payment_method_{selected_order['id']}",
                    )
                    edit_note = st.text_input(
                        "Catatan pesanan",
                        value=selected_order["catatan"],
                        key=f"edit_order_note_{selected_order['id']}",
                    )
                    edit_reason = st.text_input(
                        "Alasan perubahan wajib diisi",
                        key=f"edit_order_reason_{selected_order['id']}",
                    )
                    if st.button(
                        "Simpan detail pesanan",
                        type="primary",
                        key="save_order_details",
                    ):
                        try:
                            update_order_details(
                                selected_order,
                                user,
                                service_id,
                                edit_weight,
                                pickup,
                                edit_distance,
                                edit_payment_method,
                                edit_note,
                                edit_reason,
                            )
                        except (ValueError, PermissionError) as error:
                            st.error(str(error))
                        else:
                            st.session_state["owner_flash"] = (
                                f"Detail pesanan {selected_order['kode']} "
                                "berhasil diperbarui."
                            )
                            st.rerun()
                else:
                    st.info("Tidak ada pesanan aktif untuk diubah.")

        with st.expander("Cetak atau unduh nota"):
            receipt_options = {order["kode"]: order for order in orders}
            receipt_code = st.selectbox(
                "Pilih nomor pesanan",
                list(receipt_options),
                key="receipt_order_select",
            )
            if st.button("Tampilkan nota", key="show_order_receipt"):
                st.session_state["staff_receipt_kode"] = receipt_code

        selected_receipt = st.session_state.get("staff_receipt_kode")
        if selected_receipt in {order["kode"] for order in orders}:
            if st.button("Tutup nota", key="close_order_receipt"):
                st.session_state.pop("staff_receipt_kode", None)
                st.rerun()
            render_struk(selected_receipt)

    if rbac.has_permission(user["role"], "manage_services"):
        render_service_management(user)


def render_service_management(user):
    rbac.require_permission(user["role"], "manage_services")
    with st.expander("Kelola tarif layanan"):
        st.caption("Perubahan tarif hanya berlaku untuk pesanan baru.")
        layanan_list = get_layanan()
        with st.form("form_tarif"):
            perubahan = []
            for layanan in layanan_list:
                kolom_nama, kolom_harga, kolom_durasi = st.columns([2, 1, 1])
                kolom_nama.markdown(f"**{layanan['nama']}**")
                harga = kolom_harga.number_input(
                    "Harga/kg",
                    min_value=500,
                    max_value=100_000,
                    step=500,
                    value=int(layanan["harga_per_kg"]),
                    key=f"tarif_{layanan['id']}",
                )
                durasi = kolom_durasi.number_input(
                    "Durasi (hari)",
                    min_value=1,
                    max_value=30,
                    value=int(layanan["durasi_hari"]),
                    key=f"durasi_{layanan['id']}",
                )
                perubahan.append((harga, durasi, layanan["id"]))

            if st.form_submit_button("Simpan tarif", type="primary"):
                rbac.require_permission(user["role"], "manage_services")
                conn = get_conn()
                try:
                    with conn:
                        conn.executemany(
                            """
                            UPDATE layanan
                            SET harga_per_kg = ?, durasi_hari = ?
                            WHERE id = ?
                            """,
                            perubahan,
                        )
                        rbac.log_action(
                            conn, user["id"], "services_updated"
                        )
                finally:
                    conn.close()
                st.session_state["owner_flash"] = "Tarif layanan berhasil diperbarui."
                st.rerun()


def render_staff_management(user):
    rbac.require_permission(user["role"], "manage_staff")
    with st.expander("Kelola akun Petugas"):
        with st.form("create_staff_form"):
            username = st.text_input("Username Petugas baru")
            display_name = st.text_input("Nama Petugas")
            password = st.text_input(
                "Kata sandi awal (minimal 12 karakter)", type="password"
            )
            create_staff = st.form_submit_button(
                "Buat akun Petugas", type="primary"
            )
        if create_staff:
            conn = get_conn()
            try:
                with conn:
                    staff_id = rbac.create_petugas(
                        conn,
                        user["role"],
                        username,
                        display_name,
                        password,
                    )
                    rbac.log_action(
                        conn, user["id"], "staff_created", staff_id
                    )
            except (ValueError, PermissionError, sqlite3.IntegrityError) as error:
                st.error(
                    str(error)
                    if not isinstance(error, sqlite3.IntegrityError)
                    else "Username sudah digunakan."
                )
            else:
                st.success("Akun Petugas berhasil dibuat.")
                st.rerun()
            finally:
                conn.close()

        conn = get_conn()
        try:
            staff_accounts = [
                dict(account)
                for account in rbac.list_users(conn)
                if account["role"] == rbac.ROLE_PETUGAS
            ]
        finally:
            conn.close()
        if not staff_accounts:
            st.info("Belum ada akun Petugas.")
        else:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Nama": account["display_name"],
                            "Username": account["username"],
                            "Status": (
                                "Aktif" if account["is_active"] else "Nonaktif"
                            ),
                        }
                        for account in staff_accounts
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
            active_accounts = [
                account for account in staff_accounts if account["is_active"]
            ]
            inactive_accounts = [
                account for account in staff_accounts if not account["is_active"]
            ]
            accounts_to_change = active_accounts or inactive_accounts
            selected_account = st.selectbox(
                "Pilih akun Petugas",
                accounts_to_change,
                format_func=lambda account: (
                    f"{account['display_name']} ({account['username']})"
                ),
                key="staff_account_to_change",
            )
            activate = not bool(selected_account["is_active"])
            action_label = "Aktifkan" if activate else "Nonaktifkan"
            if st.button(
                f"{action_label} akun Petugas",
                key="change_staff_active",
            ):
                conn = get_conn()
                try:
                    with conn:
                        rbac.set_petugas_active(
                            conn,
                            user["role"],
                            selected_account["id"],
                            activate,
                        )
                        rbac.log_action(
                            conn,
                            user["id"],
                            "staff_activated" if activate else "staff_deactivated",
                            selected_account["id"],
                        )
                except (ValueError, PermissionError) as error:
                    st.error(str(error))
                else:
                    st.rerun()
                finally:
                    conn.close()


def render_customer_account_management(user):
    rbac.require_permission(user["role"], "manage_customer_accounts")
    with st.expander("Tautkan akun pelanggan lama"):
        st.caption(
            "Gunakan hanya setelah Kepala memverifikasi identitas pelanggan. "
            "Berikan kata sandi sementara kepada pelanggan secara langsung."
        )
        conn = get_conn()
        try:
            unlinked = [
                dict(row) for row in rbac.list_unlinked_customers(conn)
            ]
        finally:
            conn.close()
        if not unlinked:
            st.info("Tidak ada pelanggan lama yang belum memiliki akun.")
            return
        with st.form("verified_customer_account_form"):
            customer = st.selectbox(
                "Pelanggan terverifikasi",
                unlinked,
                format_func=lambda item: (
                    f"{item['nama']} · {item['telepon']}"
                ),
            )
            temporary_password = st.text_input(
                "Kata sandi sementara (minimal 12 karakter)",
                type="password",
            )
            verified = st.checkbox(
                "Saya telah memverifikasi identitas pelanggan ini."
            )
            submitted = st.form_submit_button(
                "Buat akun sementara", type="primary"
            )
        if submitted:
            if not verified:
                st.error("Verifikasi identitas pelanggan wajib dikonfirmasi.")
                return
            conn = get_conn()
            try:
                with conn:
                    account_id = rbac.create_verified_customer_account(
                        conn,
                        user["role"],
                        customer["id"],
                        temporary_password,
                    )
                    rbac.log_action(
                        conn,
                        user["id"],
                        "verified_customer_account_created",
                        account_id,
                        f"Pelanggan ID {customer['id']} diverifikasi.",
                    )
            except (ValueError, PermissionError, sqlite3.IntegrityError) as error:
                st.error(
                    str(error)
                    if not isinstance(error, sqlite3.IntegrityError)
                    else "Pelanggan ini sudah memiliki akun."
                )
            else:
                st.success(
                    "Akun dibuat. Berikan nomor telepon terdaftar dan kata "
                    "sandi sementara kepada pelanggan."
                )
                st.rerun()
            finally:
                conn.close()


def render_financial_input_management(user):
    rbac.require_permission(user["role"], "manage_financial_inputs")
    st.markdown("### Input biaya dan target bulanan")
    st.caption(
        "Data ini dipakai untuk estimasi kinerja Owner. Catat seluruh biaya "
        "yang relevan; sistem tidak dapat memastikan kelengkapan pencatatan."
    )
    cost_tab, target_tab, history_tab = st.tabs(
        ["Catat biaya", "Atur target", "Riwayat biaya"]
    )
    with cost_tab:
        with st.form("operating_cost_form"):
            cost_month = st.date_input(
                "Bulan biaya",
                value=date.today().replace(day=1),
                key="operating_cost_month",
            )
            category = st.selectbox("Kategori", KATEGORI_BIAYA)
            amount = st.number_input(
                "Jumlah biaya (Rp)", min_value=1, step=10_000
            )
            description = st.text_input(
                "Keterangan biaya",
                placeholder="Contoh: tagihan listrik bulan berjalan",
            )
            submitted = st.form_submit_button("Simpan biaya", type="primary")
        if submitted:
            try:
                add_operating_cost(
                    user,
                    cost_month.strftime("%Y-%m"),
                    category,
                    int(amount),
                    description,
                )
            except (ValueError, PermissionError) as error:
                st.error(str(error))
            else:
                st.success("Biaya berhasil dicatat.")
                st.rerun()
    with target_tab:
        target_month = st.date_input(
            "Bulan target",
            value=date.today().replace(day=1),
            key="monthly_target_month",
        )
        period = target_month.strftime("%Y-%m")
        existing_target = get_monthly_targets(period)
        default_revenue = (
            int(existing_target["revenue_target"]) if existing_target else 0
        )
        default_profit = (
            int(existing_target["profit_target"]) if existing_target else 0
        )
        with st.form(f"monthly_target_form_{period}"):
            revenue_target = st.number_input(
                "Target omzet (Rp)",
                min_value=0,
                step=50_000,
                value=default_revenue,
            )
            profit_target = st.number_input(
                "Target laba (Rp)",
                min_value=0,
                step=50_000,
                value=default_profit,
            )
            submitted = st.form_submit_button("Simpan target", type="primary")
        if submitted:
            try:
                save_monthly_targets(
                    user,
                    period,
                    int(revenue_target),
                    int(profit_target),
                )
            except (ValueError, PermissionError) as error:
                st.error(str(error))
            else:
                st.success(f"Target {period} berhasil disimpan.")
                st.rerun()
    with history_tab:
        costs = get_operating_costs()
        if not costs:
            st.info("Belum ada biaya operasional yang dicatat.")
            return
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Bulan": row["period"],
                        "Kategori": row["category"],
                        "Jumlah": rupiah(row["amount"]),
                        "Keterangan": row["description"],
                    }
                    for row in costs
                ]
            ),
            hide_index=True,
            width="stretch",
        )
        with st.form("delete_operating_cost_form"):
            selected = st.selectbox(
                "Pilih catatan yang akan dihapus",
                costs,
                format_func=lambda row: (
                    f"{row['period']} · {row['category']} · "
                    f"{rupiah(row['amount'])} · {row['description']}"
                ),
            )
            reason = st.text_input("Alasan penghapusan wajib diisi")
            submitted = st.form_submit_button("Hapus catatan biaya")
        if submitted:
            try:
                delete_operating_cost(user, selected["id"], reason)
            except (ValueError, PermissionError) as error:
                st.error(str(error))
            else:
                st.success("Catatan biaya dihapus dan tercatat pada riwayat.")
                st.rerun()


def render_audit_history(user):
    if not rbac.has_permission(user["role"], "manage_staff"):
        return
    with st.expander("Riwayat perubahan"):
        conn = get_conn()
        try:
            rows = conn.execute(
                """
                SELECT a.created_at, u.display_name, u.role,
                       a.action, a.entity_id, a.reason
                FROM audit_log a
                JOIN users u ON u.id = a.actor_id
                ORDER BY a.id DESC
                LIMIT 100
                """
            ).fetchall()
        finally:
            conn.close()
        if not rows:
            st.info("Belum ada aktivitas yang dicatat.")
            return
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Waktu": waktu_indo(row["created_at"]),
                        "Pengguna": f"{row['display_name']} ({row['role']})",
                        "Tindakan": row["action"],
                        "Pesanan/akun": row["entity_id"],
                        "Alasan": row["reason"],
                    }
                    for row in rows
                ]
            ),
            hide_index=True,
            width="stretch",
        )


def render_change_password(user):
    with st.expander("Ganti kata sandi"):
        with st.form("change_own_password_form"):
            current_password = st.text_input(
                "Kata sandi saat ini", type="password"
            )
            new_password = st.text_input(
                "Kata sandi baru (minimal 12 karakter)", type="password"
            )
            confirm_password = st.text_input(
                "Ulangi kata sandi baru", type="password"
            )
            change_password = st.form_submit_button(
                "Simpan kata sandi", type="primary"
            )
        if change_password:
            if new_password != confirm_password:
                st.error("Kata sandi baru dan konfirmasi tidak sama.")
                return
            conn = get_conn()
            try:
                rbac.change_own_password(
                    conn,
                    user["role"],
                    user["id"],
                    current_password,
                    new_password,
                    account_type=user.get("account_type", "staff"),
                )
            except (ValueError, PermissionError) as error:
                st.error(str(error))
            else:
                st.success(
                    "Kata sandi berhasil diganti. Silakan masuk kembali."
                )
                st.session_state.pop("auth_user_id", None)
                st.session_state.pop("customer_account_id", None)
                st.rerun()
            finally:
                conn.close()


def render_customer_access():
    login_tab, register_tab = st.tabs(["Masuk pelanggan", "Daftar akun"])
    with login_tab:
        with st.form("customer_login_form"):
            phone = st.text_input("Nomor telepon terdaftar", key="customer_login_phone")
            password = st.text_input(
                "Kata sandi pelanggan", type="password", key="customer_login_password"
            )
            submitted = st.form_submit_button("Masuk", type="primary")
        if submitted:
            conn = get_conn()
            try:
                customer = rbac.authenticate_customer(
                    conn, normalisasi_telepon(phone), password
                )
            finally:
                conn.close()
            if customer is None:
                st.error("Nomor telepon atau kata sandi salah.")
            else:
                st.session_state.pop("auth_user_id", None)
                st.session_state["customer_account_id"] = customer["id"]
                st.rerun()

    with register_tab:
        st.caption(
            "Pelanggan baru dapat membuat akun. Jika nomor Anda sudah pernah "
            "dicatat di Wash&Co, minta Kepala memverifikasi dan menautkan akun."
        )
        with st.form("customer_registration_form"):
            display_name = st.text_input("Nama lengkap", key="register_customer_name")
            phone = st.text_input(
                "Nomor telepon / WhatsApp",
                key="register_customer_phone",
            )
            address = st.text_area("Alamat", key="register_customer_address")
            customer_type = st.selectbox(
                "Jenis pelanggan",
                JENIS_PELANGGAN,
                key="register_customer_type",
            )
            password = st.text_input(
                "Kata sandi (minimal 12 karakter)",
                type="password",
                key="register_customer_password",
            )
            confirm = st.text_input(
                "Ulangi kata sandi",
                type="password",
                key="register_customer_confirm",
            )
            submitted = st.form_submit_button("Buat akun", type="primary")
        if submitted:
            if password != confirm:
                st.error("Kata sandi dan konfirmasi tidak sama.")
                return
            conn = get_conn()
            try:
                account_id = rbac.create_new_customer_account(
                    conn,
                    display_name,
                    normalisasi_telepon(phone),
                    address,
                    customer_type,
                    password,
                )
            except (ValueError, sqlite3.IntegrityError) as error:
                st.error(
                    str(error)
                    if isinstance(error, ValueError)
                    else "Akun dengan nomor tersebut sudah terdaftar."
                )
            else:
                st.session_state.pop("auth_user_id", None)
                st.session_state["customer_account_id"] = account_id
                st.success("Akun berhasil dibuat.")
                st.rerun()
            finally:
                conn.close()


def render_customer_dashboard(user):
    rbac.require_permission(user["role"], "view_own_history")
    orders = get_customer_orders(user["customer_id"])
    month_prefix = date.today().strftime("%Y-%m")
    current_month = [
        order
        for order in orders
        if str(order["tanggal_masuk"]).startswith(month_prefix)
    ]
    st.markdown("### Dashboard pelanggan")
    st.caption(
        f"Riwayat akun **{user['display_name']}**. Data pesanan ini hanya "
        "dapat dilihat oleh pemilik akun dan staf yang berwenang."
    )
    if st.button("Keluar akun pelanggan", key="customer_logout"):
        st.session_state.pop("customer_account_id", None)
        st.rerun()
    columns = st.columns(2)
    columns[0].metric("Pesanan bulan ini", len(current_month))
    columns[1].metric(
        "Total transaksi bulan ini",
        rupiah(sum(order["total"] for order in current_month)),
    )
    order_tab, history_tab, account_tab = st.tabs(
        ["Pesan laundry", "Riwayat pesanan", "Akun"]
    )
    with order_tab:
        render_pesanan_baru(customer=user)
    with history_tab:
        if not orders:
            st.info("Belum ada riwayat pesanan pada akun ini.")
        else:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Kode": order["kode"],
                            "Tanggal masuk": tanggal_indo(order["tanggal_masuk"]),
                            "Layanan": order["daftar_layanan"],
                            "Berat": f"{float(order['berat']):.1f} kg",
                            "Total": rupiah(order["total"]),
                            "Status pesanan": order["status_pesanan"],
                            "Pembayaran": order["status_bayar"],
                            "Estimasi selesai": tanggal_indo(
                                order["estimasi_selesai"]
                            ),
                        }
                        for order in orders
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
    with account_tab:
        render_change_password(user)


def render_customer_portal():
    user = get_signed_in_user()
    if user and user["role"] == rbac.ROLE_END_USER:
        if user.get("must_change_password"):
            st.warning("Silakan ganti kata sandi sementara pada Dashboard owner.")
        else:
            st.info(
                f"Anda masuk sebagai **{user['display_name']}**. "
                "Riwayat pesanan tersedia pada tab Dashboard owner."
            )
        return
    if user:
        st.info("Sesi dashboard staf aktif. Pesanan pelanggan baru tetap dapat dibuat.")
    guest_tab, account_tab = st.tabs(["Buat pesanan", "Akun pelanggan"])
    with guest_tab:
        render_pesanan_baru()
    with account_tab:
        render_customer_access()


def render_pesanan_baru(customer=None):
    layanan_list = get_layanan()
    if not layanan_list:
        st.warning("Belum ada layanan. Atur layanan dari dashboard owner.")
        return

    peta_layanan = {layanan["id"]: layanan for layanan in layanan_list}

    st.markdown("### Identitas pelanggan")
    kiri, kanan = st.columns(2)
    if customer:
        customer_details = get_customer_details(customer["customer_id"])
        if customer_details is None:
            st.error("Data akun pelanggan tidak ditemukan.")
            return
        name_key = f"customer_order_name_{customer['id']}"
        phone_key = f"customer_order_phone_{customer['id']}"
        address_key = f"customer_order_address_{customer['id']}"
        type_key = f"customer_order_type_{customer['id']}"
        name_value = customer_details["nama"]
        phone_value = customer_details["telepon"]
        address_value = customer_details["alamat"]
        type_value = customer_details["jenis"]
    else:
        name_key, phone_key = "order_nama", "order_telepon"
        address_key, type_key = "order_alamat", "order_jenis"
        name_value = phone_value = address_value = ""
        type_value = JENIS_PELANGGAN[0]
    nama = kiri.text_input(
        "Nama pelanggan",
        placeholder="Nama lengkap",
        value=name_value,
        key=name_key,
        disabled=customer is not None,
    )
    telepon_input = kanan.text_input(
        "Nomor telepon / WhatsApp",
        placeholder="08xxxxxxxxxx",
        value=phone_value,
        key=phone_key,
        disabled=customer is not None,
    )
    alamat = st.text_area(
        "Alamat pelanggan",
        placeholder="Alamat lengkap",
        height=80,
        value=address_value,
        key=address_key,
        disabled=customer is not None,
    )
    jenis = st.selectbox(
        "Jenis pelanggan",
        JENIS_PELANGGAN,
        index=JENIS_PELANGGAN.index(type_value),
        key=type_key,
        disabled=customer is not None,
    )
    st.caption(
        "Nomor telepon yang sudah terdaftar akan otomatis memakai data pelanggan "
        "yang ada."
    )

    st.markdown("### Detail layanan")
    pilihan_layanan = st.selectbox(
        "Paket cuci",
        options=list(peta_layanan.keys()),
        format_func=lambda id_layanan: label_layanan(peta_layanan[id_layanan]),
        key="order_layanan",
    )
    berat = st.number_input(
        "Berat cucian (kg)",
        min_value=0.1,
        max_value=100.0,
        value=1.0,
        step=0.1,
        format="%.1f",
        key="order_berat",
    )
    pengambilan = st.radio(
        "Pengambilan pakaian",
        [
            "Ambil di outlet (gratis)",
            f"Antar ke alamat ({rupiah(TARIF_ANTAR)}/km)",
        ],
        horizontal=True,
        key="order_pengambilan",
    )
    antar = pengambilan.startswith("Antar")
    jarak_antar_km = (
        st.number_input(
            "Jarak dari outlet ke alamat (km)",
            min_value=0.1,
            max_value=500.0,
            value=1.0,
            step=0.1,
            format="%.1f",
            key="order_jarak_antar_km",
        )
        if antar
        else 0.0
    )

    st.markdown("### Pembayaran")
    metode = st.radio(
        "Metode pembayaran",
        METODE_BAYAR,
        horizontal=True,
        key="order_metode",
    )
    sudah_bayar = st.checkbox(
        "Pembayaran sudah diterima (lunas)",
        value=customer is None,
        disabled=customer is not None,
        help=(
            "Pelanggan tidak dapat menandai pembayaran lunas sendiri. "
            "Petugas akan mengonfirmasi pembayaran."
            if customer
            else "Jika belum dibayar, status pembayaran menjadi Belum bayar."
        ),
        key=(
            f"customer_order_paid_{customer['id']}"
            if customer
            else "order_sudah_bayar"
        ),
    )

    if metode == "QRIS":
        _, tengah, _ = st.columns([1, 1, 1])
        with tengah:
            if QRIS_IMAGE.exists():
                st.image(
                    str(QRIS_IMAGE),
                    caption="QRIS Wash&Co - scan untuk membayar",
                    width=280,
                )
            else:
                st.warning("Gambar QRIS belum tersedia.")
        st.caption("Scan QRIS untuk membayar sesuai total pesanan di bawah.")

    layanan_terpilih = [peta_layanan[pilihan_layanan]]
    biaya_layanan = int(
        round(sum(layanan["harga_per_kg"] for layanan in layanan_terpilih) * berat)
    )
    biaya_antar = int(round(TARIF_ANTAR * jarak_antar_km)) if antar else 0
    total = biaya_layanan + biaya_antar

    estimasi = date.today() + timedelta(
        days=max((layanan["durasi_hari"] for layanan in layanan_terpilih), default=1)
    )
    catatan = st.text_input(
        "Catatan (opsional)",
        placeholder="Contoh: pisahkan pakaian putih",
        key="order_catatan",
    )

    with st.container(border=True):
        st.markdown("#### Ringkasan pembayaran")
        kiri, kanan = st.columns([3, 1])
        with kiri:
            if layanan_terpilih:
                for layanan in layanan_terpilih:
                    st.write(
                        f"{layanan['nama']} · {rupiah(layanan['harga_per_kg'])}/kg "
                        f"× {berat:.1f} kg"
                    )
            else:
                st.write("Belum ada paket cuci yang dipilih.")
            if antar:
                st.write(
                    f"Antar ke alamat · {rupiah(TARIF_ANTAR)}/km × "
                    f"{jarak_antar_km:.1f} km"
                )
            st.caption(f"Estimasi selesai: {tanggal_indo(estimasi)}")
        with kanan:
            st.metric("Total", rupiah(total))

    if st.button(
        "Simpan pesanan",
        type="primary",
        width="stretch",
        key="simpan_pesanan",
    ):
        telepon = normalisasi_telepon(telepon_input)
        errors = []
        if len(nama.strip()) < 2:
            errors.append("Nama pelanggan minimal 2 karakter.")
        if not (9 <= len(telepon) <= 15):
            errors.append("Nomor telepon / WhatsApp harus 9-15 digit angka.")
        if not alamat.strip():
            errors.append("Alamat pelanggan wajib diisi.")
        if not layanan_terpilih:
            errors.append("Pilih minimal satu paket cuci.")

        if errors:
            for pesan in errors:
                st.error(pesan)
        else:
            kode = simpan_pesanan(
                nama=nama.strip(),
                telepon=telepon,
                alamat=alamat.strip(),
                jenis=jenis,
                layanan_terpilih=layanan_terpilih,
                berat=berat,
                antar=antar,
                jarak_antar_km=jarak_antar_km,
                metode_bayar=metode,
                sudah_bayar=sudah_bayar,
                catatan=catatan.strip(),
                authenticated_customer_id=customer["id"] if customer else None,
            )
            st.session_state["last_order_kode"] = kode
            st.session_state["thank_you_order_kode"] = kode
            st.rerun()


def render_thank_you(kode):
    st.markdown("### Terima kasih!")
    st.success("Terima kasih telah menggunakan layanan laundry Wash&Co.")
    pesan_komplain = quote(
        f"Halo Wash&Co, saya ingin menyampaikan komplain untuk pesanan {kode}."
    )
    st.link_button(
        "Komplain via WhatsApp",
        f"https://wa.me/6289637760930?text={pesan_komplain}",
    )
    render_struk(kode)
    if st.button("Kembali ke menu utama", type="primary"):
        del st.session_state["thank_you_order_kode"]
        st.rerun()


# ---------------------------------------------------------------------------
# Aplikasi
# ---------------------------------------------------------------------------
init_db()

st.markdown(
    """
    <div class="washco-hero">
        <div class="washco-mark">🧺</div>
        <div class="washco-brand">
            <div class="washco-title">Wash&amp;Co</div>
            <div class="washco-sub">Laundry care · Bersih, segar, dan wangi</div>
        </div>
        <div class="washco-tag">WASH · CARE · REPEAT</div>
    </div>
    """,
    unsafe_allow_html=True,
)

thank_you_order_kode = st.session_state.get("thank_you_order_kode")
if thank_you_order_kode:
    render_thank_you(thank_you_order_kode)
else:
    current_user = get_signed_in_user()
    if current_user and current_user["role"] == rbac.ROLE_END_USER:
        if current_user.get("must_change_password"):
            st.markdown("### Aktivasi akun pelanggan")
            st.warning("Silakan ganti kata sandi sementara untuk melanjutkan.")
            if st.button("Keluar akun pelanggan", key="forced_customer_logout"):
                st.session_state.pop("customer_account_id", None)
                st.rerun()
            render_change_password(current_user)
        else:
            render_customer_dashboard(current_user)
    else:
        tab_dashboard, tab_pelanggan = st.tabs(
            ["Dashboard Owner / Operasional", "Dashboard pelanggan"]
        )

        with tab_dashboard:
            render_dashboard()

        with tab_pelanggan:
            render_customer_portal()

st.markdown(
    '<div class="washco-footer">🫧 Wash&amp;Co · Dirawat dengan bersih, '
    'dikembalikan dengan segar · Layanan laundry untuk setiap hari</div>',
    unsafe_allow_html=True,
)
