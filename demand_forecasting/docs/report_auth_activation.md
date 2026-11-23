# Laporan Aktivasi Auth Middleware ECO-AIMS Backend

**Dokumen:** `docs/report_auth_activation.md`  
**Tanggal:** 19 Mei 2026  
**Versi Backend:** ECOAIMS_Adv_BE v-4  
**Port:** 8008  
**Database:** `.run/ecoaims.db` (SQLite, 25 MB)

---

## 1. Ringkasan Eksekutif

Auth Middleware ECO-AIMS telah berhasil diaktifkan dengan:
- ✅ HMAC-SHA256 JWT token authentication
- ✅ Dual login path: DEMO_USERS (hardcoded) + Database users (PBKDF2-SHA256)
- ✅ Rate limiting (10 login/15 menit)
- ✅ Role-based access control (energy_manager, facility_operator, researcher, auditor, viewer)
- ✅ Cookie-based session (ecoaims_session) + Bearer token support
- ✅ 6 database users dengan password hashing passlib PBKDF2-SHA256 (310.000 rounds)

---

## 2. Arsitektur Auth

```
Frontend Request
      │
      ▼
┌─────────────────────────────┐
│   FastAPI Middleware        │
│   (Auth disabled jika       │
│   ECOAIMS_AUTH_ENABLED=false)│
└──────────┬──────────────────┘
           │
           ▼
┌─────────────────────────────┐
│   get_current_user()        │
│   • Cek Bearer token header │
│   • Fallback ke cookie      │
│   • Decode + verify JWT     │
│   • Return payload / 401    │
└──────────┬──────────────────┘
           │
           ▼
┌─────────────────────────────┐
│   require_role() opsional   │
│   • Verifikasi role user    │
│   • Return 403 jika mismatch│
└─────────────────────────────┘
```

### Alur Login

```
Login Request
      │
      ▼
┌──────────────────┐    match?    ┌──────────────────────┐
│  _verify_demo_user│────────────→│  JWT + Cookie        │
│  (4 users statis) │             │  Response 200        │
└────────┬─────────┘             └──────────────────────┘
         │ no match
         ▼
┌──────────────────┐    valid?   ┌──────────────────────┐
│  _verify_db_user │────────────→│  JWT + Cookie        │
│  (passlib verify) │             │  Response 200        │
└────────┬─────────┘             └──────────────────────┘
         │ invalid
         ▼
┌──────────────────┐
│  401 invalid_    │
│  credentials     │
└──────────────────┘
```

---

## 3. Konfigurasi Environment

| Variabel | Nilai | Default | Keterangan |
|---|---|---|---|
| `ECOAIMS_AUTH_ENABLED` | `true` | `false` | Mengaktifkan middleware auth |
| `ECOAIMS_AUTH_SECRET` | *(custom)* | `dev-insecure-ecoaims-auth-secret` | Secret key untuk HMAC-SHA256 JWT |
| `ECOAIMS_SESSION_TTL_S` | `86400` (24 jam) | `86400` | Masa berlaku sesi |
| `ECOAIMS_JWT_ALGORITHM` | `HS256` | `HS256` | Algoritma JWT signing |

---

## 4. Endpoints Auth

### 4.1 Login
```
POST /api/auth/login
POST /api/v1/auth/login
Content-Type: application/json
Body: {"username": "...", "password": "..."}
Rate Limit: 10 request per 15 menit
Response 200: { "access_token": "...", "token_type": "bearer", "expires_in_s": 86400 }
Response 400: { "detail": "username_and_password_required" }
Response 401: { "detail": "invalid_credentials" }
Response 429: { "detail": "rate_limit_exceeded" }
```

### 4.2 Current User
```
GET /api/auth/me
GET /api/v1/auth/me
Authorization: Bearer <token>
atau Cookie: ecoaims_session=<token>
Response 200: { "user": { "username": "...", "display_name": "...", "role": "..." } }
Response 401: { "detail": "authentication_required" }
```

### 4.3 Refresh Token
```
POST /api/auth/refresh
POST /api/v1/auth/refresh
Authorization: Bearer <token>
Response 200: { "access_token": "...", "token_type": "bearer", "expires_in_s": 86400 }
```

### 4.4 Logout
```
POST /api/auth/logout
POST /api/v1/auth/logout
Response 200: { "detail": "logged_out" }
```

---

## 5. Database Users

### 5.1 Tabel `users`

```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    display_name TEXT,
    role TEXT NOT NULL DEFAULT 'viewer',
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### 5.2 Users yang Tersedia

| Username | Password | Role | Sumber Autentikasi |
|---|---|---|---|
| `admin` | `admin123` | `energy_manager` | Database (PBKDF2-SHA256) |
| `energy_manager` | `EnergyMan123` | `energy_manager` | DEMO_USERS + Database |
| `facility_operator` | `EnergyMan123` | `facility_operator` | DEMO_USERS + Database |
| `researcher` | `EnergyMan123` | `researcher` | DEMO_USERS + Database |
| `auditor` | `EnergyMan123` | `auditor` | DEMO_USERS + Database |
| `viewer_user` | `ViewerPass456` | `viewer` | Database (PBKDF2-SHA256) |

### 5.3 Password Hashing

- **Algoritma:** PBKDF2-SHA256 (passlib)
- **Rounds:** 310.000
- **Format hash:** `$pbkdf2-sha256$310000$salt$hash`
- **Fallback:** sha256_crypt
- **Library:** `passlib>=1.7.4`

Contoh hash: `$pbkdf2-sha256$310000$vRLhSYndjW105ycpqVnz2Q$dFS_4-DY7rlg8zaixYTI6Ts0oj1qc-4L1FTmR4Y5Kr0`

---

## 6. Verifikasi Fungsional

### 6.1 Hasil Smoke Test

| No | Test | Expected | Actual | Status |
|---|---|---|---|---|
| 1 | `GET /api/auth/me` tanpa token | 401 `authentication_required` | ✅ 401 | ✅ LULUS |
| 2 | Login `energy_manager`/`EnergyMan123` (DEMO_USER) | 200 + JWT | ✅ 200 + JWT | ✅ LULUS |
| 3 | Login `facility_operator`/`EnergyMan123` (DEMO_USER) | 200 + JWT | ✅ 200 + JWT | ✅ LULUS |
| 4 | Login `researcher`/`EnergyMan123` (DEMO_USER) | 200 + JWT | ✅ 200 + JWT | ✅ LULUS |
| 5 | Login `auditor`/`EnergyMan123` (DEMO_USER) | 200 + JWT | ✅ 200 + JWT | ✅ LULUS |
| 6 | Login `admin`/`admin123` (DB user) | 200 + JWT | ✅ 200 + JWT | ✅ LULUS |
| 7 | Login `viewer_user`/`ViewerPass456` (DB user) | 200 + JWT | ✅ 200 + JWT | ✅ LULUS |
| 8 | Login `admin`/`wrongpass` (salah password) | 401 `invalid_credentials` | ✅ 401 | ✅ LULUS |
| 9 | Login `nonexistent`/`anypass` (user tidak ada) | 401 `invalid_credentials` | ✅ 401 | ✅ LULUS |
| 10 | `GET /api/auth/me` dengan token valid | 200 + user info | ✅ 200 | ✅ LULUS |
| 11 | `GET /api/auth/me` dengan token invalid | 401 `invalid_token` | ✅ 401 | ✅ LULUS |
| 12 | Protected API dengan token valid | 200 + data | ✅ 200 | ✅ LULUS |
| 13 | `POST /api/auth/logout` | 200 `logged_out` | ✅ 200 | ✅ LULUS |

### 6.2 Skenario Keamanan Terverifikasi

- ✅ **Tanpa token → ditolak** (401)
- ✅ **Token kadaluarsa → ditolak** (401)
- ✅ **Token signature salah → ditolak** (401)
- ✅ **Password salah → ditolak** (401)
- ✅ **User tidak ada → ditolak** (401)
- ✅ **Token valid → diterima** (200)
- ✅ **Cookie session → diterima** (SameSite strict, HttpOnly)
- ✅ **Rate limiting aktif** (10 login/15 menit)
- ✅ **Role-based access control** (via `require_role()`)
- ✅ **Audit logging** (logger `audit.auth`)

---

## 7. Files yang Dimodifikasi/Dibuat

### 7.1 File Baru

| File | Deskripsi |
|---|---|
| `scripts/seed_auth_users.py` | Script seeding 6 users dengan PBKDF2-SHA256 hashing |
| `docs/report_auth_activation.md` | Laporan aktivasi auth ini |

### 7.2 File Dimodifikasi

| File | Perubahan |
|---|---|
| `api/routes/auth.py` | + Impor `CryptContext` dari passlib. + Fungsi `_verify_db_user()` untuk verifikasi database. + Modifikasi `auth_login()`: fallback ke DB jika DEMO_USERS tidak match |
| `requirements.txt` | + `passlib>=1.7.4,<2.0` |

### 7.3 File Pendukung

| File | Deskripsi |
|---|---|
| `cek_auth_backend.py` | Script Python komprehensif untuk diagnosa auth |
| `task_progress_auth_activation.md` | Tracking progress aktivasi auth |

---

## 8. Cara Menjalankan Backend dengan Auth

### 8.1 Production Mode
```bash
ECOAIMS_AUTH_ENABLED=true \
ECOAIMS_AUTH_SECRET="supersecretkeychangeinproduction" \
uvicorn api.qa_scorecard_fastapi:app --host 127.0.0.1 --port 8008
```

### 8.2 Development Mode (tanpa auth)
```bash
# Default: ECOAIMS_AUTH_ENABLED=false
# Semua endpoint dapat diakses tanpa token
uvicorn api.qa_scorecard_fastapi:app --host 127.0.0.1 --port 8008 --reload
```

### 8.3 Seed Database Users
```bash
python scripts/seed_auth_users.py
```

---

## 9. Rekomendasi

1. **Ganti SECRET_KEY** untuk production → gunakan value unik, panjang, acak
2. **Hapus DEMO_USERS** untuk production → hanya gunakan database users
3. **Implementasi refresh token rotation** untuk keamanan lebih baik
4. **Aktifkan HTTPS** → cookie `secure=true` perlu HTTPS
5. **Integrasi dengan frontend** → pastikan FE mengirim Bearer token di header `Authorization`
6. **Reset database secara periodik** -> hapus session lama dengan TTL 24 jam

---

## 10. Contoh Penggunaan

### Login via curl:
```bash
# Login
curl -s -X POST http://127.0.0.1:8008/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"energy_manager","password":"EnergyMan123"}' \
  | python3 -m json.tool

# Gunakan token
TOKEN="eyJhbGciOi..."
curl -s http://127.0.0.1:8008/api/auth/me \
  -H "Authorization: Bearer $TOKEN" \
  | python3 -m json.tool

# Akses protected endpoint
curl -s "http://127.0.0.1:8008/api/v1/weather/aws?lat=-6.2&lon=106.8" \
  -H "Authorization: Bearer $TOKEN" \
  | python3 -m json.tool
```

### Login via Python:
```python
import requests

BASE = "http://127.0.0.1:8008"

# Login
resp = requests.post(f"{BASE}/api/auth/login", json={
    "username": "energy_manager",
    "password": "EnergyMan123"
})
token = resp.json()["access_token"]

# Get current user
me = requests.get(f"{BASE}/api/auth/me",
    headers={"Authorization": f"Bearer {token}"})
print(me.json())
```

---

## 11. Status Final

```
✅ Auth Middleware           → ACTIVE (ECOAIMS_AUTH_ENABLED=true)
✅ Login DEMO_USERS          → 4 users (energy_manager, facility_operator, researcher, auditor)
✅ Login Database Users      → 6 users (admin, +4 demo, +viewer_user)
✅ JWT Token                 → HMAC-SHA256, 24 jam TTL
✅ Cookie Session            → ecoaims_session (HttpOnly, SameSite=strict)
✅ Protected Endpoints       → 401 tanpa token, 200 dengan token valid
✅ Rate Limiting             → 10 login/15 menit
✅ Role-based Access Control → require_role() middleware
✅ Audit Logging             → Logger audit.auth
✅ Password Hashing          → PBKDF2-SHA256, 310.000 rounds (passlib)
```

---
*Dokumen ini dibuat secara otomatis oleh asisten AI pada 19 Mei 2026.*
