# ECO-AIMS Authentication — Referensi Kredensial

> Dokumen ini dibuat 2026-05-25 berdasarkan verifikasi langsung.  
> Login telah dikonfirmasi berfungsi untuk semua user di bawah.

---

## Database Aktif

- **Path**: `.run/ecoaims.db`
- **Engine**: SQLite via SQLAlchemy
- **Users aktif**: 5

---

## Kredensial Login Terverifikasi

| Username           | Password      | Role              | Verified       |
|--------------------|---------------|-------------------|----------------|
| admin              | admin123      | energy_manager    | ✅ 2026-05-25 |
| energy_manager     | EnergyMan123  | energy_manager    | ✅ 2026-05-25 |
| facility_operator  | EnergyMan123  | facility_operator | ✅ seed       |
| researcher         | EnergyMan123  | researcher        | ✅ seed       |
| auditor            | EnergyMan123  | auditor           | ✅ seed       |
| viewer_user        | ViewerPass456 | viewer            | ✅ seed       |

---

## Endpoint Auth

| Endpoint                  | Method | Fungsi                      |
|---------------------------|--------|-----------------------------|
| `/api/v1/auth/login`      | POST   | Login (canonical)           |
| `/api/auth/login`         | POST   | Login (alias)               |
| `/api/v1/auth/me`         | GET    | Cek token aktif             |
| `/api/v1/auth/refresh`    | POST   | Refresh token               |
| `/api/v1/auth/logout`     | POST   | Logout                      |
| `/api/auth/health`        | GET    | Diagnosis auth              |

---

## Diagnosis Cepat Jika Login Bermasalah

### Langkah 1 — Cek health:

```bash
curl -s http://127.0.0.1:8008/api/auth/health | python3 -m json.tool
```

**Expected output:**
```json
{
  "auth_enabled": false,
  "db_path": ".run/ecoaims.db",
  "db_exists": true,
  "active_user_count": 5,
  "status": "ok"
}
```

### Langkah 2 — Test login admin:

```bash
curl -s -X POST http://127.0.0.1:8008/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"admin123"}' | python3 -m json.tool
```

**Expected output:**
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_in_s": 86400
}
```

### Langkah 3 — Jika active_user_count=0, jalankan seed ulang:

```bash
cd <project_root>
source .venv/bin/activate
PYTHONPATH="$(pwd)" python scripts/seed_auth_users.py
```

---

## Catatan Penting

1. **Password admin BERBEDA dari user lain**: `admin123` bukan `EnergyMan123`
2. **Static demo users** (fallback hardcoded di `api/routes/auth.py`) menggunakan `EnergyMan123`
3. **Token berlaku** 86400 detik (24 jam)
4. **Jangan commit file .db ke git repository** — `.run/` sudah ada di `.gitignore`
5. **Auth mode**: Default `ECOAIMS_AUTH_ENABLED=false` (bypass mode untuk development)
6. **Password hashing**: PBKDF2-SHA256 dengan 310000 rounds

---

## Troubleshooting Common Issues

### Issue: `invalid_credentials` saat login

**Diagnosis:**
- Cek apakah username benar (case-sensitive)
- Cek apakah password benar (`admin123` vs `EnergyMan123`)
- Cek `active_user_count` di `/api/auth/health`

**Fix:**
```bash
# Re-seed database users
PYTHONPATH="$(pwd)" python scripts/seed_auth_users.py
```

### Issue: `token_expired`

**Diagnosis:**
- Token JWT sudah lewat 24 jam

**Fix:**
- Login ulang untuk mendapat token baru
- Atau gunakan endpoint `/api/v1/auth/refresh` dengan token lama

### Issue: Database locked

**Diagnosis:**
- SQLite database sedang diakses oleh proses lain
- Journal mode bukan WAL

**Fix:**
```bash
# Cek journal mode
sqlite3 .run/ecoaims.db "PRAGMA journal_mode;"

# Set ke WAL jika bukan
sqlite3 .run/ecoaims.db "PRAGMA journal_mode=WAL;"
```

---

*Dokumen ini adalah referensi internal untuk development dan testing. Jangan expose ke production tanpa review security.*
