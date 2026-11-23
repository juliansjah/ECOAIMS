# CELAH KEPATUHAN/KEAMANAN — ECOAIMS Backend v4

**Peran:** Security Engineer  
**Tanggal:** 23 Mei 2026  
**Tujuan:** Analisis gap implementasi 9 lapis keamanan, potensi celah kepatuhan, dan rekomendasi perbaikan prioritas.

---

## 1. Gap Implementasi 9 Lapis Keamanan

### 🔴 SEC-1: Tidak Ada Enkripsi Data di Rest (At Rest)

- **Deskripsi:**  
  Semua data persisten (SQLite `.run/ecoaims.db`, snapshot files, artifacts) disimpan dalam bentuk **plaintext** tanpa enkripsi.
  - `ecoaims.db` — file SQLite berisi password hash, user data, indoor readings, weather observations, audit log — semuanya tidak dienkripsi.
  - `cache_snapshots/` — snapshot JSON berisi data sensor dalam plaintext.
  - `supply_forecasting/artifacts/` — model artifacts, predictions CSV, metadata JSON — semua plaintext.
  - Backup di `output/backups/` — juga plaintext.
  - Satu-satunya perlindungan adalah file permissions OS.

- **Dampak:**  
  - Jika attacker mendapatkan akses ke filesystem (misal via container escape, compromised volume), **semua data bisa dibaca langsung**.
  - Pelanggaran kepatuhan jika data termasuk PII (Personal Identifiable Information) — misal username, IP address di audit log.

- **Rekomendasi:**  
  - **Segera:** Gunakan SQLite encryption extension (`sqlcipher`) untuk database.
  - **Segera:** Enkripsi backup files dengan GPG atau `openssl enc -aes-256-cbc`.
  - **Jangka menengah:** Evaluasi kebutuhan enkripsi untuk data indoor & weather (apakah termasuk data sensitif?).

---

### 🔴 SEC-2: Demo Users dengan Password Hardcoded

- **Deskripsi:**  
  `api/routes/auth.py` baris 86-107 — 4 demo users dengan password **hardcoded** dan identik:

  ```python
  DEMO_USERS: dict[str, dict[str, str]] = {
      "energy_manager": {"password": "EnergyMan123", ...},
      "facility_operator": {"password": "EnergyMan123", ...},
      "researcher": {"password": "EnergyMan123", ...},
      "auditor": {"password": "EnergyMan123", ...},
  }
  ```

  - Verifikasi dilakukan dengan `hmac.compare_digest()`, bukan hashing (tidak menggunakan `pwd_context.verify()` seperti database user).
  - Demo users di-check **sebelum** database users (line 314) — lebih cepat, tapi password dalam plaintext di source code.
  - Password "EnergyMan123" bisa ditebak, dan jika repository publik (GitHub), password ter-ekspos.

- **Dampak:**  
  - Attacker bisa login sebagai `auditor` atau `energy_manager` tanpa brute force — cukup lihat source code.
  - Role `auditor` memiliki akses ke laporan sensitif.
  - `hmac.compare_digest()` lebih aman dari `==`, tapi masih lebih lemah dari PBKDF2-SHA256 (yang digunakan untuk database user).

- **Rekomendasi:**  
  - **Segera:** Hapus demo users di production. Ganti dengan seed script (`scripts/seed_auth_users.py`) yang menggunakan password hash.
  - **Segera:** Set `ECOAIMS_AUTH_ENABLED=true` di production untuk mengaktifkan autentikasi.
  - **Jangka menengah:** Hanya izinkan login via database users — nonaktifkan DEMO_USERS ketika `ECOAIMS_ENV=prod`.

---

### 🔴 SEC-3: Audit Trail Tidak Lengkap untuk Data Sensitif

- **Deskripsi:**  
  Audit trail diimplementasikan via:
  1. `AuditLog` model (SQLite) — mencatat `CSV_UPLOAD` events (file `api/routes/ingest.py`).
  2. `audit_logger` (logging) — mencatat login attempt di `api/routes/auth.py`.
  3. JSON logger — mencatat HTTP request dengan `masked_headers` di `api/app_factory.py`.

  **Gap yang teridentifikasi:**
  - **Tidak ada audit untuk:**
    - Login gagal (brute force attempt) — hanya di-log ke `audit_logger`, tidak ke database AuditLog.
    - Perubahan data sensitif (update/delete indoor readings, weather observations).
    - Admin actions (misal menjalankan training, reset data, export data).
    - Token refresh events.
    - Data access events (siapa membaca data apa).
  - **AuditLog hanya mencakup CSV upload** — tidak mencakup operasi CRUD lainnya.
  - **Non-blocking design** (`api/routes/ingest.py` baris 108-115): jika DB write gagal, audit event **hilang tanpa notifikasi** — return 200 dengan `audit_id=-1`.

- **Dampak:**  
  - Tidak bisa melakukan forensik jika terjadi insiden keamanan — tidak ada log siapa melakukan apa dan kapan.
  - Pelanggaran kepatuhan (misal GDPR, ISO 27001) yang mewajibkan audit trail lengkap.
  - Attacker bisa melakukan eksfiltrasi data tanpa jejak audit.

- **Rekomendasi:**  
  - **Segera:** Tambahkan audit logging untuk semua operasi write (POST/PUT/DELETE) di endpoint sensitif.
  - **Segera:** Simpan audit events juga ke Redis queue (buffer) agar tidak hilang jika DB gagal.
  - **Jangka menengah:** Implementasikan **immutable audit log** (append-only table atau external service) yang tidak bisa di-delete.
  - **Jangka menengah:** Buat dashboard audit untuk review oleh security officer.

---

### 🟡 SEC-4: Rate Limiter Tidak Mencakup Semua Endpoint

- **Deskripsi:**  
  Rate limiter (`api/rate_limit.py`) menggunakan `slowapi.Limiter` dengan `get_remote_address` sebagai key function:

  ```python
  limiter = Limiter(key_func=get_remote_address)
  if "pytest" in sys.modules or os.getenv("PYTEST_CURRENT_TEST"):
      limiter.enabled = False
  ```

  - Hanya **satu endpoint** yang memiliki rate limit: `POST /api/auth/login` dengan `@limiter.limit("10/15minute")` (10 attempts per 15 menit).
  - Semua endpoint lain (indoor data, weather, forecasting, predictions, benchmarking) **tidak dilindungi rate limiter**.
  - `SlowAPIMiddleware` diaktifkan di `app_factory.py` baris 283, tapi hanya endpoint yang didekorasi `@limiter.limit()` yang terpengaruh.

- **Dampak:**  
  - Brute force login dengan dictionary attack: meski login di-rate-limit 10/15min, attacker bisa langsung bypass dengan menggunakan **endpoint lain** yang tidak di-rate-limit (misal `/api/indoor/*`).
  - **DDoS pada endpoint heavy** (misal `/api/v1/forecast/supply/predictions/comparison/test` yang load file CSV besar) tanpa perlindungan.
  - **Data scraping:** endpoint `/api/v1/forecast/supply/leaderboard` dan `/manifest` bisa dipanggil ribuan kali untuk scraping data.

- **Rekomendasi:**  
  - **Segera:** Terapkan default rate limit untuk semua `/api/*` endpoint (misal 60 requests/min per IP).
  - **Segera:** Rate limit khusus untuk endpoint heavy (predictions, comparison) dengan batas lebih rendah (misal 10 requests/min).
  - **Jangka menengah:** Implementasikan **per-route rate limit tier** berdasarkan resource cost (ringan: 100/min, sedang: 30/min, berat: 5/min).

---

### 🟡 SEC-5: Token Revocation Tidak Ada

- **Deskripsi:**  
  JWT token (`api/routes/auth.py`) memiliki mekanisme:
  - **Create:** `_create_jwt()` baris 152 — HMAC-SHA256 signed, dengan `iat`, `exp`, `jti` (token ID).
  - **Logout:** `auth_logout()` baris 382-385 — hanya menghapus cookie client-side. **Token tetap valid sampai expired.**
  - **Refresh:** `auth_refresh()` baris 369 — membuat token baru tanpa mem-blacklist token lama.

  **Tidak ada token blacklist.** Token bisa digunakan sampai `exp` (default 86400 detik = 24 jam) meskipun user sudah logout.

- **Dampak:**  
  - Jika token JWT dicuri (via XSS, MITM, atau compromised client), attacker bisa menggunakan token selama 24 jam meskipun user sudah logout.
  - Tidak ada mekanisme "logout all devices" atau force invalidate token saat ada suspicious activity.
  - Tidak ada mekanisme token revocation jika akun di-compromise.

- **Rekomendasi:**  
  - **Segera:** Implementasikan JWT blacklist di Redis (gunakan `jti` sebagai key). Cek blacklist di `_decode_jwt()`.
  - **Segera:** Kurangi default TTL dari 86400s (24 jam) ke 3600s (1 jam) untuk mengurangi window of exposure.
  - **Jangka menengah:** Implementasikan refresh token rotation (access token short-lived 15 menit, refresh token 7 hari dengan rotation).

---

### 🟡 SEC-6: Log Exposure — Informasi Sensitif di Log

- **Deskripsi:**  
  JSON logger (`api/json_logger.py`) + request logging middleware (`api/app_factory.py` baris 434-474) mencatat:

  ```python
  masked_headers = mask_sensitive_headers(dict(request.headers))
  logger.info(
      "http_request method=%s path=%s status=%s duration_ms=%s request_id=%s ... headers=%s",
      ..., masked_headers,
  )
  ```

  - `mask_sensitive_headers()` di `security/redaction.py` hanya mem-mask header **tertentu** (authorization, cookie, api-key, dll).
  - **Tidak mem-mask sensitive fields di request body** (misal password di login attempt, token di refresh).
  - `audit_logger.warning()` di `auth.py` baris 325 mencatat username yang gagal login dalam plaintext: `audit_logger.warning("... user=%s", ...)`.
  - Exception traceback di JSON logger (`record.exc_info`) bisa berisi data sensitif (query parameters, request body, dll).

- **Dampak:**  
  - Log file bisa menjadi source of information leakage jika diakses oleh pihak tidak berwenang.
  - Username yang gagal login di-log → attacker bisa memvalidasi keberadaan user (enumeration attack).
  - Compliance issue: GDPR/PII regulations mungkin melarang logging username gagal login tanpa anonimisasi.

- **Rekomendasi:**  
  - **Segera:** Mask username gagal login di audit_logger (misal hash atau first/last character only).
  - **Segera:** Tambahkan filtering untuk exception messages — pastikan PII tidak masuk ke log.
  - **Jangka menengah:** Implementasikan structured logging dengan field classification (public, internal, sensitive).
  - **Jangka menengah:** Tambahkan log pipeline dengan auto-redaction untuk known patterns (email, IP, token, password).

---

### 🟡 SEC-7: CORS Mode Dev — Allow All Origins

- **Deskripsi:**  
  `api/app_factory.py` baris 96-105:

  ```python
  def _cors_config_from_env() -> tuple[list[str], bool]:
      mode = os.getenv("ECOAIMS_CORS_MODE", os.getenv("ECOAIMS_ENV", "dev")).strip().lower()
      origins = _parse_csv_list(os.getenv("ECOAIMS_ALLOWED_ORIGINS", ""))
      if mode in {"prod", "production"}:
          if not origins:
              raise RuntimeError(...)
          return origins, True
      if origins:
          return origins, True
      return ["*"], True  # <-- SEMUA origin diizinkan di dev
  ```

  - Di mode dev (default), CORS mengizinkan **semua origin** (`["*"]`).
  - `allow_credentials=True` dengan `allow_origins=["*"]` adalah **konfigurasi invalid** menurut spesifikasi CORS — browser akan menolak credentials.
  - Jika deployment lupa set `ECOAIMS_CORS_MODE=prod`, CORS tetap `*`.

- **Dampak:**  
  - Di production, jika config tidak benar, **semua website bisa memanggil API** dari browser (Cross-Origin attack).
  - Cookie `ecoaims_session` dengan `httponly=True` dan `samesite="strict"` memberi perlindungan, tapi header `Authorization` tetap bisa diakses oleh malicious site via JavaScript if CORS terlalu permisif.
  - **Invalid CORS config** (`*` + credentials) bisa menyebabkan browser error yang membingungkan.

- **Rekomendasi:**  
  - **Segera:** Di `app_factory.py`, validasi bahwa `allow_origins != ["*"]` saat `allow_credentials=True`.
  - **Segera:** Implementasikan startup check yang mewajibkan `ECOAIMS_CORS_MODE=prod` di production.
  - **Jangka menengah:** Gunakan whitelist CORS yang eksplisit (domain frontend) — jangan pernah `*` untuk production.

---

### 🟢 SEC-8: Tidak Ada Pemisahan Environment Variable (Env-Specific Config)

- **Deskripsi:**  
  - File `.env` tunggal untuk semua environment (dev, staging, production).
  - `.env.example` hanya berisi 11 baris untuk indoor sensor — tidak mendokumentasikan 30+ environment variable.
  - Default secret `dev-insecure-ecoaims-auth-secret` digunakan di dev — jika production lupa override, security lemah.
  - Tidak ada mekanisme `.env.production`, `.env.staging`, `.env.development`.

- **Dampak:**  
  - Risiko menggunakan development secret di production.
  - Tidak ada pemisahan akses — developer dengan akses ke `.env` production bisa melihat production secrets.
  - Compliance issue: secrets management tidak sesuai dengan praktik minimal privilege.

- **Rekomendasi:**  
  - **Segera:** Buat `.env.production.example` terpisah dengan nilai default kosong.
  - **Segera:** Implementasikan validasi startup: `ECOAIMS_AUTH_SECRET` harus di-set dan tidak boleh default di production.
  - **Jangka menengah:** Gunakan secrets manager (HashiCorp Vault, AWS Secrets Manager, atau docker secrets).

---

### 🟢 SEC-9: Tidak Ada Mekanisme HTTPS Enforcement di Level Aplikasi

- **Deskripsi:**  
  - `_assert_secure_auth_config()` di `app_factory.py` baris 122 memeriksa `ECOAIMS_ENFORCE_HTTPS` — tapi hanya raise error jika di production.
  - Tidak ada redirect HTTP→HTTPS di level aplikasi atau middleware.
  - `secure_cookie` di auth.py baris 335 di-set berdasarkan `x-forwarded-proto`, bukan di-enforce.
  - Tidak ada HSTS header.

- **Dampak:**  
  - Di production tanpa reverse proxy/load balancer, traffic bisa dalam plaintext HTTP.
  - Cookie `ecoaims_session` bisa dikirim via HTTP jika reverse proxy tidak di-konfigurasi benar.
  - MITM attack bisa mencuri token dan session.

- **Rekomendasi:**  
  - **Segera:** Implementasikan middleware yang me-redirect HTTP→HTTPS di production.
  - **Segera:** Tambahkan `Strict-Transport-Security` header dengan `max-age=31536000; includeSubDomains`.
  - **Segera:** Pastikan cookie `Secure` flag selalu true di production (tidak tergantung header).

---

## 2. Ringkasan Gap Keamanan

| ID | Celah | Level | Dampak | Mitigasi Segera |
|----|-------|-------|--------|-----------------|
| **SEC-1** | Tidak ada enkripsi data at rest | 🔴 HIGH | Data exposure jika filesystem compromised | SQLCipher / enkripsi backup |
| **SEC-2** | Demo users hardcoded dengan password sama | 🔴 HIGH | Unauthorized access via known credentials | Nonaktifkan di production |
| **SEC-3** | Audit trail tidak lengkap | 🔴 HIGH | Tidak bisa forensic, compliance violation | Audit logging untuk semua write |
| **SEC-4** | Rate limiter hanya untuk 1 endpoint | 🟡 MEDIUM | Brute force, DDoS, data scraping | Default rate limit semua /api/* |
| **SEC-5** | Tidak ada token revocation | 🟡 MEDIUM | Stolen token valid 24 jam | Redis blacklist + kurangi TTL |
| **SEC-6** | Log exposure (sensitive info in logs) | 🟡 MEDIUM | Information leakage, user enumeration | Mask username, filter exceptions |
| **SEC-7** | CORS allow all origins di dev | 🟡 MEDIUM | Cross-origin attack di production | Validasi `*` + credentials conflict |
| **SEC-8** | .env tunggal tanpa pemisahan env | 🟢 LOW | Secret leakage antar environment | .env.production terpisah |
| **SEC-9** | Tidak ada HTTPS enforcement | 🟢 LOW | MITM attack | HTTP→HTTPS redirect + HSTS |

---

## 3. Rekomendasi Prioritas

### Immediate (Next 24-48 jam)
1. **SEC-2:** Nonaktifkan DEMO_USERS saat `ECOAIMS_ENV=prod` — set flag `ECOAIMS_AUTH_ENABLED=true`.
2. **SEC-5:** Kurangi JWT TTL dari 86400s ke 3600s + implementasi Redis blacklist.
3. **SEC-4:** Tambahkan default rate limit (60/min/IP) untuk semua `/api/*` endpoint.

### Short-term (Minggu 1-2)
4. **SEC-3:** Implementasikan audit trail untuk semua operasi CRUD pada data sensitif.
5. **SEC-7:** Validasi CORS config — `["*"]` + credentials harus raise error.
6. **SEC-6:** Mask username gagal login di audit_logger + sanitasi exception traceback.

### Medium-term (Minggu 3-4)
7. **SEC-1:** Enkripsi data at rest (SQLCipher + encrypted backups).
8. **SEC-8:** Secrets manager untuk production credentials.
9. **SEC-9:** Middleware HTTPS redirect + HSTS header.

---

## 4. Kepatuhan Compliance

### Gap Kepatuhan Teridentifikasi

| Area | Standar | Gap | Severity |
|------|---------|-----|----------|
| **Audit Trail** | ISO 27001 A.12.4.1 — Event logging | Hanya CSV upload yang di-audit, tidak ada audit untuk data access | HIGH |
| **Retensi Log** | ISO 27001 A.12.4.2 — Protection of log information | Tidak ada kebijakan retensi formal; `scripts/rotate_logs.sh` ada tapi hanya untuk ukuran file >100MB | MEDIUM |
| **Enkripsi Data Rest** | ISO 27001 A.10.1.1 — Policy on use of cryptographic controls | Tidak ada enkripsi untuk database, snapshot, artifacts, backup | HIGH |
| **Access Control** | ISO 27001 A.9.1.2 — Access to networks and network services | Demo users bypass database authentication; tidak ada MFA | HIGH |
| **Pemisahan Environment** | ISO 27001 A.9.1.1 — Access control policy | .env tunggal untuk semua environment; dev secret bisa ke production | MEDIUM |
| **Log Protection** | GDPR Art. 32 — Security of processing | Log berisi username gagal login (PII) tanpa anonimisasi | MEDIUM |

### Rekomendasi Compliance

1. **Buat kebijakan retensi log formal** — Simpan log minimal 90 hari (sesuai rotation compliance yang sudah ada di ARCHITECTURE.md), hapus otomatis setelahnya.
2. **Implementasikan PII detection di log pipeline** — Auto-redact email, IP address, username dari log sebelum persistence.
3. **Buat Data Protection Impact Assessment (DPIA)** — Evaluasi apakah data indoor/weather termasuk PII dan risiko eksposurnya.
4. **Implementasikan access control tiers** — Bedakan akses read-only, read-write, admin berdasarkan role (sudah ada role `energy_manager`, `facility_operator`, `researcher`, `auditor` — tapi belum di-enforce di endpoint level).
