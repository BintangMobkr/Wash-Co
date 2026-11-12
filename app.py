"""Wash&Co - aplikasi pencatatan laundry (Streamlit + SQLite)."""

import re
import sqlite3
from datetime import date, datetime, timedelta
from io import BytesIO
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

import pandas as pd
import streamlit as st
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
STATUS_PESANAN = ["Baru", "Dicuci", "Siap diambil", "Sudah diambil"]
STATUS_BAYAR = ["Belum bayar", "Lunas"]
METODE_BAYAR = ["Cash", "QRIS"]
JENIS_PELANGGAN = ["Umum", "Mahasiswa", "Pelajar", "Karyawan"]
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
        conn.commit()
    finally:
        conn.close()


def get_layanan():
    conn = get_conn()
    try:
        return conn.execute("SELECT * FROM layanan ORDER BY id").fetchall()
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
        pelanggan = cur.execute(
            "SELECT id FROM pelanggan WHERE telepon = ?", (telepon,)
        ).fetchone()

        if pelanggan:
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
    if not st.session_state.get("owner_authenticated"):
        st.markdown("### Dashboard owner")
        with st.form("owner_login"):
            sandi = st.text_input("Sandi dashboard owner", type="password")
            masuk = st.form_submit_button("Masuk", type="primary")
        if masuk:
            if sandi == "1234567890":
                st.session_state["owner_authenticated"] = True
                st.rerun()
            st.error("Sandi salah. Silakan coba lagi.")
        return

    if st.button("Keluar dari dashboard owner", key="owner_logout"):
        st.session_state["owner_authenticated"] = False
        st.rerun()

    if st.session_state.get("owner_flash"):
        st.success(st.session_state.pop("owner_flash"))

    orders = get_orders()
    total_pesanan = len(orders)
    aktif = sum(1 for o in orders if o["status_pesanan"] != "Sudah diambil")
    pendapatan = sum(o["total"] for o in orders if o["status_bayar"] == "Lunas")
    belum_bayar = sum(o["total"] for o in orders if o["status_bayar"] != "Lunas")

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

        with st.expander("Ubah status pesanan"):
            peta_pesanan = {
                f"{o['kode']} - {o['nama']}": o for o in orders
            }
            label = st.selectbox(
                "Pilih pesanan",
                list(peta_pesanan.keys()),
                key="ubah_pesanan",
            )
            pesanan = peta_pesanan[label]

            kiri, kanan = st.columns(2)
            status_sekarang = (
                STATUS_PESANAN.index(pesanan["status_pesanan"])
                if pesanan["status_pesanan"] in STATUS_PESANAN
                else 0
            )
            bayar_sekarang = (
                STATUS_BAYAR.index(pesanan["status_bayar"])
                if pesanan["status_bayar"] in STATUS_BAYAR
                else 0
            )
            status_baru = kiri.selectbox(
                "Status pesanan",
                STATUS_PESANAN,
                index=status_sekarang,
                key=f"status_{pesanan['id']}",
            )
            bayar_baru = kanan.selectbox(
                "Status pembayaran",
                STATUS_BAYAR,
                index=bayar_sekarang,
                key=f"bayar_{pesanan['id']}",
            )

            if st.button(
                "Simpan perubahan",
                type="primary",
                key="ubah_status",
            ):
                conn = get_conn()
                try:
                    conn.execute(
                        """
                        UPDATE pesanan
                        SET status_pesanan = ?, status_bayar = ?
                        WHERE id = ?
                        """,
                        (status_baru, bayar_baru, pesanan["id"]),
                    )
                    conn.commit()
                finally:
                    conn.close()
                st.session_state["owner_flash"] = (
                    f"Pesanan {pesanan['kode']} berhasil diperbarui."
                )
                st.rerun()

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
                conn = get_conn()
                try:
                    conn.executemany(
                        """
                        UPDATE layanan
                        SET harga_per_kg = ?, durasi_hari = ?
                        WHERE id = ?
                        """,
                        perubahan,
                    )
                    conn.commit()
                finally:
                    conn.close()
                st.session_state["owner_flash"] = "Tarif layanan berhasil diperbarui."
                st.rerun()


def render_pesanan_baru():
    layanan_list = get_layanan()
    if not layanan_list:
        st.warning("Belum ada layanan. Atur layanan dari dashboard owner.")
        return

    peta_layanan = {layanan["id"]: layanan for layanan in layanan_list}

    st.markdown("### Identitas pelanggan")
    kiri, kanan = st.columns(2)
    nama = kiri.text_input(
        "Nama pelanggan",
        placeholder="Nama lengkap",
        key="order_nama",
    )
    telepon_input = kanan.text_input(
        "Nomor telepon / WhatsApp",
        placeholder="08xxxxxxxxxx",
        key="order_telepon",
    )
    alamat = st.text_area(
        "Alamat pelanggan",
        placeholder="Alamat lengkap",
        height=80,
        key="order_alamat",
    )
    jenis = st.selectbox(
        "Jenis pelanggan",
        JENIS_PELANGGAN,
        key="order_jenis",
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
        value=True,
        help=(
            "Jika belum dibayar, status pembayaran menjadi Belum bayar dan dapat "
            "diubah dari dashboard owner."
        ),
        key="order_sudah_bayar",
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
    tab_owner, tab_pelanggan = st.tabs(
        ["Dashboard owner", "Dashboard pelanggan"]
    )

    with tab_owner:
        render_dashboard()

    with tab_pelanggan:
        render_pesanan_baru()

st.markdown(
    '<div class="washco-footer">🫧 Wash&amp;Co · Dirawat dengan bersih, '
    'dikembalikan dengan segar · Layanan laundry untuk setiap hari</div>',
    unsafe_allow_html=True,
)
