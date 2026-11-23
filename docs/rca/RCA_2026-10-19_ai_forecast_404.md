# RCA: tab "AI Forecast (5 Model)" menampilkan 404 (19 Okt 2026)

**Gejala.** FE menampilkan "Endpoint /api/v1/ai-forecast/... tidak ditemukan di BE (404)".

**Akar masalah.** `api/routes/ai_forecast_dashboard.py` dan baris pendaftarannya di `api/app_factory.py`
tidak ikut di `BE_NEW.zip`. `ai_forecast/dashboard_data.py` (logika) sudah ada, tetapi tanpa router FastAPI
tidak ada endpoint yang terdaftar.

**Perbaikan.** Router dibuat (ulang, 24 Okt 2026) dan didaftarkan di `create_app()`.
`tests/test_ai_forecast_dashboard.py::test_router_registered_in_create_app` memastikan keempat endpoint
ada di OpenAPI aplikasi; bila router atau pendaftarannya hilang lagi, test ini gagal.

**Pencegahan.** Paket perubahan dikirim beserta daftar berkas dan patch terhadap versi dasar; setelah
memasang, jalankan `pytest` penuh sebelum commit.
