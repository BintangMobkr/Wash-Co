# Wash&Co - Sistem Pencatatan Laundry

Aplikasi sederhana untuk mencatat pesanan laundry Wash&Co. Dibuat dengan
**Streamlit** dan **SQLite**. Dashboard menggunakan tiga role dengan izin yang
berbeda.
Tampilannya menggunakan tema laundry bernuansa biru dan aqua.

## Menjalankan aplikasi

```powershell
.\.venv\Scripts\streamlit.exe run app.py --server.port 8502
```

Buka http://localhost:8502. Pada penggunaan pertama setelah migrasi, masukkan
sandi dashboard owner lama untuk membuat akun Owner dan Kepala. Buat sandi baru
yang berbeda, minimal 12 karakter. Sandi lama yang dibagikan oleh versi
sebelumnya sudah diketahui publik, jadi segera lakukan migrasi dan jangan
gunakan sandi lama setelahnya.

Jika environment belum ada:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Fitur

- **Role Petugas**
  - Melihat data pesanan dan dashboard operasional.
  - Mencatat pesanan baru, memperbarui status cucian/pengambilan dan pembayaran,
    serta melihat atau mencetak nota.
  - Tidak dapat mengubah detail atau membatalkan pesanan, tarif, maupun akun.
- **Role Kepala**
  - Mendapat izin operasional Petugas.
  - Dapat mengubah detail atau membatalkan pesanan dengan alasan yang tercatat.
  - Dapat mengelola tarif layanan dan membuat/menonaktifkan akun Petugas.
- **Role Owner**
  - Hanya melihat ringkasan usaha: jumlah pesanan, pesanan aktif, pendapatan lunas,
    piutang, serta jumlah pesanan per layanan.
  - Tidak dapat melihat daftar/kontak pelanggan atau mengubah data operasional.
- **Akun dan keamanan**
  - Pembuatan awal memerlukan sandi dashboard owner lama dan hanya dapat
    dilakukan sekali; tidak menggunakan token setup.
  - Kepala dapat membuat akun Petugas; setiap pengguna dapat mengganti sandinya.
  - Kata sandi disimpan sebagai hash PBKDF2, bukan teks biasa.
  - Perubahan pesanan, pembayaran, tarif, dan akun dicatat di riwayat aktivitas.
- **Dashboard operasional**
  - Daftar pesanan dengan filter status, metode bayar, dan pencarian.
  - Grafik garis pendapatan lunas per tanggal.
- **Dashboard pelanggan**
  - Identitas pelanggan: nama, nomor telepon/WhatsApp, alamat, jenis pelanggan.
  - Pilih satu paket cuci, berat cucian, ambil di outlet atau
    antar ke alamat (Rp7.000/km dari outlet ke alamat pelanggan).
  - Pembayaran Cash atau QRIS; gambar QRIS muncul saat memilih QRIS.
  - Total biaya dan estimasi selesai dihitung otomatis.
  - Setelah pesanan disimpan, pelanggan mendapat halaman terima kasih dengan
    tautan komplain WhatsApp dan opsi unduh struk PDF.

## Tarif awal

| Layanan | Tarif | Estimasi |
|---|---|---|
| Cuci | Rp7.000/kg | 3 hari |
| Cuci Setrika | Rp10.000/kg | 3-5 hari |
| Cuci Setrika Kilat | Rp15.000/kg | 1 hari |
| Antar ke alamat | Rp7.000/km | - |

Tarif dapat diubah oleh Kepala. Perubahan tarif hanya berlaku untuk pesanan
baru; pesanan lama tetap memakai tarif saat pesanan dibuat.

## Struktur data

- `pelanggan` - data pelanggan unik berdasarkan nomor telepon.
- `layanan` - paket cuci, tarif per kg, dan durasi.
- `pesanan` - header pesanan, pembayaran, status, dan total.
- `detail_pesanan` - rincian layanan per pesanan (mendukung lebih dari satu
  layanan dalam satu transaksi).

Database dibuat otomatis di `washco.db` saat aplikasi pertama dijalankan.

Jalankan pemeriksaan izin dan autentikasi dengan:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```
