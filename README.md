# Dashboard Akademik ITB

Versi Streamlit dari laporan Power BI **Dashboard Akademik ITB** untuk evaluasi proyek IF6140. Dashboard memuat empat halaman dan menggunakan data sintetis dari CSV proyek.

| Halaman | Visual yang dipakai dalam evaluasi |
| --- | --- |
| Overview | Scorecard lintas fakultas dan KPI Masuk, Belajar, Lulus |
| Pendaftar | Perkembangan penerimaan dengan indeks 2020 = 100 dan Top 10 provinsi asal daftar ulang |
| Aktif | IPK dan kesenjangan SKS menurut fakultas, serta tabel Monitoring Mahasiswa Prioritas |
| Lulus | Distribusi lama studi mahasiswa |

Filter di atas setiap halaman mengubah data yang ditampilkan. Arahkan kursor ke grafik untuk melihat rincian nilai. Pada halaman Aktif, kartu, scatter plot, heatmap, dan tabel monitoring memakai semester terpilih. Grafik tren tetap memperlihatkan seluruh riwayat semester dengan filter angkatan, fakultas, dan prodi yang sama. Tabel monitoring mengurutkan mahasiswa aktif dari selisih SKS terendah. Pada halaman Lulus, filter tahun tidak diterapkan pada grafik tren kelulusan dan komposisi predikat, sesuai interaksi di laporan Power BI.

## Jalankan di komputer

Buka terminal pada folder yang berisi `app.py`. Gunakan Python 3.11 atau 3.12.

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## Bagikan lewat Streamlit Community Cloud

1. Buat repositori GitHub dan masukkan `app.py`, `requirements.txt`, `logo-itb.png`, `dashboard.css`, `chart-tooltip.js`, `monitoring.html`, dan basis data (`dashboard.sqlite3.gz` atau `dashboard.sqlite3`) di direktori utamanya.
2. Buka [Streamlit Community Cloud](https://share.streamlit.io/) dan hubungkan akun GitHub. Pilih **Create app**, lalu pilih repositori, branch, dan `app.py` sebagai **Main file path**.
3. Uji empat halaman lewat URL aplikasi. Jika akses dibuat publik, buka tautan lewat jendela privat untuk memastikan evaluator dapat masuk tanpa akun.

## Perbarui paket data

`dashboard.sqlite3` sudah berisi data yang diperlukan. Untuk memperbaruinya dari ekspor CSV proyek, jalankan:

```powershell
python prepare_data.py "C:\Users\USER\Documents\IF6140 - VISDAT\Proyek_Dashboard_ITB"
```

Jumlah pendaftaran dihitung sebagai aplikasi. Tahun dasar indeks selalu 2020 dengan kombinasi fakultas, prodi, jalur, dan provinsi yang dipilih. Jika tidak ada pembanding 2020, seri yang bersangkutan tidak ditampilkan. Persentase di bawah target SKS memakai mahasiswa aktif pada semester yang sama sebagai penyebut. Pembanding ketepatan waktu ITB mencakup semua fakultas dan program studi pada tahun dan angkatan terpilih.
