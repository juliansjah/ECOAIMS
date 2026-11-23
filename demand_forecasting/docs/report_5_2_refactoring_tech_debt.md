# POLA REFACTORING & TECH DEBT (Sub-prompt 5.2)

> **Peran:** Software Evolution Analyst  
> **Tanggal:** 23 Mei 2026  
> **Data:** 340 file Python, 103 commits, arsitektur 18 komponen backend

---

## Potensi Tech Debt

### TD1 — Registry Builder Hardcoded Raksasa (api/registry_builder.py)
| Item | Detail |
|------|--------|
| **Lokasi** | `api/registry_builder.py` — **753 baris** |
| **Masalah** | Dictionary `contracts` dan `endpoint_map` di-hardcode manual: setiap entri mengulang `contract_manifest_id`, `contract_manifest_version`, `contract_manifest_hash` yang sama berulang kali. Total ~50+ kontrak dan ~60+ endpoint di-hardcode. |
| **Dampak** | Setiap tambah endpoint baru harus edit manual di 2 tempat (contracts + endpoint_map). Rawan human error (copypaste typo). |
| **Severity** | **MEDIUM** — tidak menyebabkan bug sekarang, tetapi menjadi *maintenance bottleneck* |

### TD2 — Dual Implementasi Benchmarking (v1 + v2)
| Item | Detail |
|------|--------|
| **Lokasi** | `api/reports/benchmarking/` (v1) vs `api/reports/benchmarking_v2/` (v2) |
| **Ukuran** | v1: 4 file (~35KB) — v2: 5 file (~52KB) |
| **Masalah** | Dua implementasi paralel dengan fungsi serupa (query model metrics, snapshot). Tidak ada deprecation notice atau migrasi dari v1. Endpoint terpisah: `/api/reports/benchmarking-results` (v1) vs `/api/v2/reports/benchmarking` (v2). |
| **Dampak** | duplikasi logic, double maintenance, ambiguity bagi konsumen API (frontend harus pilih versi mana). |
| **Severity** | **HIGH** — kode membengkak, testing harus mencakup dua versi |

### TD3 — App Factory Monolitik (api/app_factory.py)
| Item | Detail |
|------|--------|
| **Lokasi** | `api/app_factory.py` — **666+ baris** |
| **Masalah** | File ini MENGANDUNG: konfigurasi CORS, auth middleware, request logging, circuit breaker, StreamForecastRegistry, OptimizerDispatchRegistry, health check, e2e pipeline runner, CSV upload, job management. *Setidaknya 7 tanggung jawab berbeda.* |
| **Dampak** | Sulit di-test secara terisolasi. Setiap perubahan registry atau middleware berisiko regresi pada bagian lain. |
| **Severity** | **HIGH** — melanggar *Single Responsibility Principle* |

### TD4 — Cache Service Over-Engineering (api/cache_service.py)
| Item | Detail |
|------|--------|
| **Lokasi** | `api/cache_service.py` — **1013 baris** |
| **Masalah** | Dual-write (DB + Redis) + Filesystem snapshot + gzip + SHA256 integrity + reconciliation + retention policy — *semua dalam satu file*. Mekanisme dual-write tidak menggunakan distributed transaction. |
| **Dampak** | Risiko inkonsistensi DB-Redis jika salah satu write gagal. Kompleksitas tinggi untuk fungsionalitas yang belum tentu dibutuhkan di tahap ini. |
| **Severity** | **MEDIUM** — berfungsi baik, tapi berat untuk di-maintain |

### TD5 — Exception Handling Berlebihan (267 try/except blocks)
| Item | Detail |
|------|--------|
| **Lokasi** | Tersebar di `api/*.py` dan `api/routes/*.py` |
| **Masalah** | Rata-rata **~12 try/except per file**. Banyak blok `except Exception` atau `except:` tanpa spesifikasi tipe exception. |
| **Dampak** | Exception masking: error tersembunyi tidak terdeteksi. Debugging sulit karena stack trace tertelan. |
| **Severity** | **HIGH** — menyembunyikan root cause bug |

### TD6 — File Monolitik Besar (>1000 baris)
| File | Baris | Masalah |
|------|:-----:|---------|
| `optimizer/adaptive_control.py` | **1.791** | Algoritma optimasi hybrid terlalu besar untuk satu file |
| `precooling/optimizer.py` | **1.132** | Logika precooling + optimasi belum dipisah |
| `dashboard/tabs/settings/settings_tab.py` | **1.053** | UI logic bercampur dengan business logic |
| `api/cache_service.py` | **1.012** | Cache + snapshot + integrity dalam satu file |
| `scripts/train_cnn_lstm_candidate.py` | **1.087** | Training script monolitik (seharusnya reusable module) |
| **Total file >1000 baris** | **9 file** | |

### TD7 — Tidak Ada Konvensi Commit yang Konsisten
| Item | Detail |
|------|--------|
| **Temuan** | 71,8% commit menggunakan format `Add <something>` tanpa prefix terstruktur. Tidak ada commit `refactor:`, `migrate`, `ci:`, `test:` (kecuali 1). |
| **Dampak** | Changelog otomatis tidak bisa di-generate. Sulit melacak perubahan refactoring. |

### TD8 — Hardcoded Paths & Magic Strings
| Item | Detail |
|------|--------|
| **Lokasi** | `supply_forecasting/dlinear.py` (line 68): `TEMP_CHECKPOINT_DIR = Path("output/tmp/dlinear")` |
| **Masalah** | Path output di-hardcode sebagai konstanta `TEMP_*` di dalam modul supply forecasting. |
| **Dampak** | Tidak fleksibel untuk deployment multi-instance. |

### TD9 — Test Coverage Terpusat di File Raksasa
| File | Baris | Masalah |
|------|:-----:|---------|
| `tests/test_qa_scorecard_fastapi.py` | **1.665** | Satu file test untuk scorecard API terlalu besar |
| `tests/test_benchmarking.py` | **1.269** | Benchmarking test monolitik |
| `tests/test_aws_aggregator_smoke.py` | **1.059** | Smoke test file besar |

### TD10 — Duplikasi Konfigurasi Lingkungan
| Item | Detail |
|------|--------|
| **Lokasi** | `.env`, `.env.example`, `docker-compose.yml`, `start-be.sh` |
| **Masalah** | Konfigurasi lingkungan tersebar di 4+ file dengan duplikasi nilai. Tidak ada *single source of truth*. |

---

## Tanda Refactoring dari Commit

### Hasil Pencarian di 103 Commit

| Kata Kunci | Hasil |
|------------|-------|
| `refactor` | **0 commit** |
| `migrate` | **0 commit** |
| `rename` | **0 commit** |
| `extract` | **0 commit** |
| `split` | **0 commit** |
| `clean` / `cleanup` | **1 commit**: `Remove backend.log from tracking, add *.log to gitignore` |
| `restruct` | **0 commit** |
| `deprecat` | **0 commit** |

**Kesimpulan:** Tidak ada aktivitas refactoring yang tercatat. Semua commit bersifat *additive* (menambah fitur/dokumentasi) atau *corrective* (fix/hotfix). Tidak ada upaya restrukturisasi atau pengurangan tech debt.

### Hotfix yang Bisa Menandakan Tech Debt
- `fix: perbaiki LSTM fallback` — LSTM butuh fallback mechanism karena training tidak stabil → indikasi model pipeline rapuh
- `Fix API CSRF Token` — CSRF token tidak berfungsi → indikasi auth flow kurang di-test sebelum rilis
- `fix(dashboard): prefer live sensor timestamp` — Bug timestamp → indikasi data pipeline kompleks tanpa integritas waktu

---

## Rekomendasi

### Prioritas Tinggi (Minggu 1-2)

| # | Rekomendasi | Estimasi | Manfaat |
|---|-------------|:--------:|---------|
| R1 | **Pisahkan `app_factory.py`** menjadi modul-modul terpisah: `middleware.py`, `registry.py`, `routes_health.py`, `routes_csv.py` | 1 hari | Memudahkan unit testing, mengurangi risiko regresi |
| R2 | **Deprecate benchmarking v1** — tambahkan header `Deprecation: true` pada response v1, alihkan frontend ke v2, hapus v1 setelah migrasi | 2 hari | Mengurangi duplikasi, menyederhanakan codebase |
| R3 | **Audit 267 try/except blocks** — ganti `except Exception:` dengan exception spesifik, tambahkan logging | 1 hari | Mengungkap hidden bugs |

### Prioritas Menengah (Minggu 3-4)

| # | Rekomendasi | Estimasi | Manfaat |
|---|-------------|:--------:|---------|
| R4 | **Generalisasi registry_builder.py** — gunakan dekorator atau konfigurasi YAML/JSON untuk mendefinisikan kontrak, bukan hardcode dict | 2 hari | Maintenance endpoint lebih cepat, mengurangi human error |
| R5 | **Pisahkan file >1000 baris** — ekstrak class/method ke modul terpisah: `optimizer/core.py`, `optimizer/heuristics.py`, `precooling/core.py` | 3 hari | Kode lebih terorganisir, test coverage lebih granular |
| R6 | **Adopsi Conventional Commits** — pasang commit hook (commitlint + husky atau pre-commit) untuk memvalidasi format pesan commit | 0,5 hari | Changelog otomatis, tracking refactoring lebih mudah |

### Prioritas Rendah (Bulan 2)

| # | Rekomendasi | Estimasi | Manfaat |
|---|-------------|:--------:|---------|
| R7 | **Sentralisasi konfigurasi** — pindahkan semua env vars ke satu file `settings.py` dengan Pydantic Settings, referensi dari satu sumber | 1 hari | Single point of truth untuk konfigurasi |
| R8 | **Konsolidasi cache service** — pertimbangkan apakah Redis benar-benar diperlukan; jika tidak, gunakan filesystem cache saja | 2 hari | Mengurangi ketergantungan external service |
| R9 | **Tambahkan CI pipeline** — GitHub Actions untuk linting + smoke test otomatis setiap commit | 1 hari | Mencegah regression sebelum merge |

### Roadmap Visual

```
Minggu 1-2        Minggu 3-4          Bulan 2
┌──────────┐     ┌──────────┐       ┌──────────┐
│ R1:R3    │ ──► │ R4:R6    │ ──►   │ R7:R9    │
│ (kritis) │     │ (struct) │       │ (improve)│
└──────────┘     └──────────┘       └──────────┘
     │                │                  │
     ▼                ▼                  ▼
 reduce        organisasi           CI/CD &
 hotfix        codebase             monitoring
 risk          modular              maturity
```
