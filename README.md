# Sistem Deteksi Kerusakan Jalan
**Tugas Proyek Kelompok – Pengolahan Data Tidak Terstruktur (Kasus 3)**

## Anggota Kelompok
1. Dadang Irawan (240030443) – Pengolahan Data, Preprocessing & Integrasi Sistem
2. Komang Putri Sinta (240030219) – Backend FastAPI, Database MongoDB & Pengujian API
3. Lucky Krisna Aditya (240030148) – Antarmuka Web, Dashboard PUPR & Dokumentasi Laporan

## Struktur Berkas
- `app.py` : Backend REST API FastAPI & integrasi database MongoDB
- `templates/` : Halaman pelaporan warga (`index.html`) dan dashboard (`dashboard.html`)
- `PROYEK_PDTT_Kasus3_Deteksi_Jalan_Bali.ipynb` : Notebook eksperimen Colab
- `requirements.txt` : Daftar pustaka Python

## Cara Menjalankan Aplikasi
1. Instal pustaka: `pip install -r requirements.txt`
2. Jalankan server: `python -m uvicorn app:app --reload`
3. Akses halaman publik di `http://127.0.0.1:8000/` dan dashboard di `http://127.0.0.1:8000/dashboard`
