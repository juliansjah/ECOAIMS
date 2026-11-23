# ECOAIMS – Final Report
## Emission & Consumption Optimization using AI-based Monitoring System

**Versi:** 1.0.0
**Tanggal:** 26 April 2026
**Status:** Production Ready

## Ringkasan Proyek
ECOAIMS adalah platform manajemen energi berbasis AI yang mengoptimalkan HVAC (precooling) dan bauran energi terbarukan dengan perlindungan aset baterai yang ketat.

## Arsitektur Sistem
- **Backend:** FastAPI (Python 3.12), LSTM dengan TensorFlow
- **Frontend:** Dash (Plotly)
- **Deployment:** Docker + Colima (macOS)
- **Autentikasi:** JWT + RBAC (4 role)
- **Database:** SQLite (audit trail)
- **CAPTCHA:** Frontend-only (6 karakter) + Flask SVG

## Fitur Utama
- ✅ LSTM forecasting (indikator hijau)
- ✅ Upload CSV dengan validasi (ukuran, baris, numerik)
- ✅ Audit trail (login, upload CSV)
- ✅ Reports download (weather, demand, forecast, dispatch, scenario)
- ✅ Autentikasi role-based (Energy Manager, Facility Operator, Researcher, Auditor)

## Cara Menjalankan
```bash
# Clone repositori
git clone <repo_backend>
git clone <repo_frontend>

# Jalankan Colima dengan alokasi memory 4GB
colima start --cpu 4 --memory 4 --disk 60

# Build dan jalankan containers
cd ECOAIMS_Adv_FE_v-4
docker-compose up --build
```

## Akses Aplikasi
- **Frontend:** http://localhost:8050
- **Backend API docs:** http://localhost:8008/docs

### Kredensial Login (Demo)
| Username | Password | Role |
|---|---|---|
| energy_manager | password123 | Energy Manager |
| facility_operator | password123 | Facility Operator |
| researcher | password123 | Researcher |
| auditor | password123 | Auditor |

## Perbaikan Kunci yang Dilakukan
1. **LSTM subprocess** – perbaikan `.dockerignore` (scripts/ disalin) dan path resolver dinamis dengan `get_project_root()`.
2. **Autentikasi** – JWT, middleware, CAPTCHA lokal (Flask + Dash).
3. **Logout ganda** – perbaikan layout dinamis dengan `_resolve_layout()`.
4. **NumPy/TensorFlow/SciPy compatibility + precooling engine** – Dua bug berturut-turut yang saling terkait:
   - **Bug 1 (Precooling tab):** `module 'numpy' has no attribute 'trapezoid'` – SciPy ≥1.13 memanggil `np.trapezoid` yang hanya ada di NumPy 2.x.
   - **Bug 2 (Forecasting tab):** `A module that was compiled using NumPy 1.x cannot be run in NumPy 2.x` – TensorFlow 2.16/2.17 di-compile dengan NumPy 1.x ABI, crash total saat import dengan NumPy 2.x.
   - **Root cause:** NumPy 2.x memperkenalkan ABI breaking change; TensorFlow belum mendukungnya. Solusi naik-versi NumPy memperbaiki precooling tapi merusak forecasting.
   - **Solusi final:** Downgrade SciPy ke `<1.13` (masih menggunakan `np.trapz`) + tambahan `_integrate` shim di `precooling/simulator.py` (otomatis fallback `np.trapezoid` → `np.trapz`). NumPy tetap di `<2.0.0`. Dependencies akhir: `numpy>=1.26.0,<2.0.0`, `scipy>=1.12.0,<1.13.0`, `tensorflow>=2.16.1,<2.18.0`.
   - **Verifikasi:** NumPy 1.26.4, SciPy 1.12.0, TensorFlow 2.17.1. LSTM model build + forward pass sukses. API health `100%`. Circuit breaker `closed`.

## Monitoring Resource
Gunakan Activity Monitor (macOS) atau `psutil` (terintegrasi) untuk memantau memory saat training LSTM.

## Catatan Deployment
- Pastikan Docker/Colima dialokasikan minimal 4GB RAM.
- LSTM training memiliki timeout 300 detik.
- Untuk produksi, gunakan PostgreSQL dan HTTPS (Nginx).

## Lisensi & Kontributor
Proyek untuk keperluan disertasi.
