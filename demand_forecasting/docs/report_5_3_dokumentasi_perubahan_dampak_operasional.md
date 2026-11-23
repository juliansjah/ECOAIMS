# DOKUMENTASI PERUBAHAN & DAMPAK OPERASIONAL (Sub-prompt 5.3)

> **Peran:** Software Evolution Analyst  
> **Tanggal:** 23 Mei 2026  
> **Data:** 103 commits, 340 file Python, arsitektur 18 komponen backend

---

## Dokumentasi Tersedia

### CHANGELOG / Release Notes

| Dokumen | Status | Lokasi |
|---------|--------|--------|
| `CHANGELOG.md` | ❌ **Tidak ada** | — |
| `RELEASE_NOTES.md` | ❌ **Tidak ada** | — |
| `HISTORY.md` | ❌ **Tidak ada** | — |
| `docs/` versi apa pun | ❌ **Tidak ada** | — |

**Kesimpulan:** Tidak ada CHANGELOG atau release notes formal. Satu-satunya sumber riwayat perubahan adalah **git log** (103 commit). Tidak ada versi rilis yang ditandai (*tagged releases*).

### Architecture Decision Records (ADR)

| Dokumen | Status | Keterangan |
|---------|--------|------------|
| Direktori `docs/adr/` | ❌ **Tidak ada** | — |
| Decision gate files | ⚠️ **Ada 3 file** | `docs/report_6c_final_closure_decision_gate.md`, `docs/report_6b_final_closure_decision_gate.md`, `docs/report_ensemble_row_count_decision_5c3e.md` |
| Format formal ADR | ❌ **Tidak** | Decision gate bersifat *ad-hoc report*, bukan ADR terstruktur (tidak ada template: Context → Decision → Consequences) |

**Kesimpulan:** Tidak ada ADR formal. Keputusan arsitektur dicatat sebagai laporan *closure* di docs/, tetapi tidak mengikuti standar ADR (ADR-0001, ADR-0002, dst).

### Dokumentasi Arsitektur

| Dokumen | Status | Format |
|---------|--------|--------|
| `docs/ARCHITECTURE.md` | ✅ **Ada (1.327 baris)** | Markdown, superb detail (18 komponen, stack, pola komunikasi, flowchart) |
| `docs/AUTO_ANALYSIS_REPORT.md` | ✅ **Ada (489 baris)** | Analisis otomatis komprehensif |
| `DEVELOPMENT_WORKFLOW.md` | ✅ **Ada** | Workflow development |
| Diagram PlantUML | ✅ **Ada (4 file .puml)** | `figure_3_1_architecture.puml` s.d. `figure_3_4_rl_qlearning.puml` |

### Dokumentasi API & Operasional

| Dokumen | Status | Lokasi |
|---------|--------|--------|
| `docs/weather_aws_api.md` | ✅ Ada | Weather API spesifik |
| `docs/BENCHMARKING_RESULTS_GUIDE.md` | ✅ Ada | Benchmarking API guide |
| `docs/report_*` | ✅ **~60+ file** | Laporan audit, smoke test, promotion, dsb. |
| `README_BE.md` | ✅ Ada | Ringkasan backend |
| `README_FE.md` | ✅ Ada | Ringkasan frontend |

---

## Gap Dokumentasi

| Gap | Severity | Detail |
|-----|----------|--------|
| **G1 — Tidak ada CHANGELOG** | **HIGH** | Tidak mungkin melacak versi rilis, breaking changes, atau fitur baru antar *release* |
| **G2 — Tidak ada ADR formal** | **HIGH** | Keputusan arsitektur besar (misal: mengapa pilih EnsembleWeightedAverage daripada single model? mengapa dual-write?) tidak tercatat secara terstruktur |
| **G3 — Tidak ada semantic versioning** | **MEDIUM** | Tidak ada `v1.0.0`, `v2.0.0`, dsb. Benchmarking v1 vs v2 tidak memiliki versi yang jelas dalam dokumentasi |
| **G4 — Tidak ada migration guide** | **MEDIUM** | Tidak ada dokumen yang menjelaskan cara migrasi dari v1 ke v2 untuk benchmarking atau API lain |
| **G5 — Dependency update tidak tercatat** | **LOW** | Tidak ada catatan perubahan dependency di luar `requirements.txt` |

---

## Dampak Operasional

### Migrasi Database

#### Database: SQLite via SQLAlchemy

| Item | Temuan |
|------|--------|
| Migration tool | ❌ **Tidak ada (Alembic)** — Tidak ada framework migrasi database |
| Schema management | `Base.metadata.create_all(bind=engine)` di `initialize_db.py` dan `scripts/indoor_db_migrate.py` |
| Migration script | `scripts/indoor_db_migrate.py` — hanya `apply` (create_all) dan `rollback` (DROP TABLE). **Tidak ada versioning.** |
| Versioned migrations | ❌ **Tidak ada** — Tidak ada tabel `alembic_version` atau mekanisme tracking migrasi |

#### Risiko yang Teridentifikasi

| Risiko | Dampak | Contoh Skenario |
|--------|--------|-----------------|
| **Schema drift** — Tabel berubah tanpa migrasi | **DATA LOSS** | Jika ada perubahan kolom di `api/models.py`, `create_all` hanya membuat tabel baru jika belum ada — tidak ada alter/migrasi otomatis |
| **Rollback destructive** — Rollback = DROP TABLE | **DATA LOSS** | `scripts/indoor_db_migrate.py` menggunakan `DROP TABLE` tanpa backup |
| **Multi-environment inconsistency** | **BUG PRODUKSI** | Dev, staging, production bisa memiliki skema berbeda karena migrasi manual |

### Backward Compatibility

#### Endpoint API

| Endpoint | Versi | Status Kompatibilitas |
|----------|-------|----------------------|
| `/api/reports/benchmarking-results` | v1 | ❌ Tidak ada deprecation header |
| `/api/v2/reports/benchmarking` | v2 | ✅ Masih aktif |
| `/api/v1/reports/benchmarking-results/{target}` | v1 | ❌ Tidak ada deprecation header |
| `/api/reports/precooling-impact` | v1 | Tidak ada versi lebih baru |
| `/api/precooling/status` | v1 | ✅ v2 tersedia (`/api/precooling/status_v2`) tanpa deprecation v1 |
| `/api/precooling/status_v2` | v2 | ✅ Status_v2 memiliki field tambahan (comfort_risk_pct, exergy_efficiency_avg) |

#### Model Artifacts (Supply Forecasting)

| Item | Temuan |
|------|--------|
| DLinear archived | DLinear di-*archive* tapi masih ada di leaderboard (`supply_model_leaderboard.csv`) |
| Ensemble artifacts | File-based CSV/JSON di `supply_forecasting/artifacts/` — format berubah seiring waktu |
| Candidate models | TCN, LSTM, BiLSTM, CNN-LSTM, Transformer, GRU — semuanya dalam status *candidate* (belum dipromosikan ke production) |
| Rollback plan | Ada di `docs/report_6f_promotion_safety_checklist_rollback_plan.md` — git revert + DB restore + artifact restore |

### Potensi Masalah

#### 1. Perubahan Skema Tabel Tanpa Migrasi (Critical)
Jika ada perubahan pada `api/models.py` (misal: menambah kolom ke `IndoorReading` atau `DailyMetrics`), SQLite `create_all` **tidak akan** menambahkan kolom ke tabel yang sudah ada. Ini menyebabkan:
- Aplikasi crash saat mencoba INSERT dengan kolom baru
- Silent data loss jika kolom lama dihapus
- Tidak ada cara untuk melakukan *rolling upgrade*

#### 2. Dual API Versioning Tanpa Deprecation Policy (High)
Benchmarking v1 dan v2 berjalan paralel tanpa:
- Header `Deprecation: true` pada response v1
- Header `Sunset: <date>` untuk menginformasikan kapan v1 akan dihapus
- Dokumentasi migrasi untuk konsumen API (frontend)

#### 3. Backup & Restore Tidak Terotomatisasi (Medium)
Rollback plan untuk model artifacts terdokumentasi, tetapi:
- Tidak ada cron job backup database
- Tidak ada backup artifacts sebelum perubahan
- Tidak ada *disaster recovery drill*

---

## Rekomendasi

| # | Rekomendasi | Prioritas | Detail |
|---|-------------|-----------|--------|
| D1 | **Buat CHANGELOG.md** | **HIGH** | Gunakan format Keep a Changelog. Rekap dari git log untuk setiap fase: Baseline (Mar), Auth (Apr), Supply (Mei 13-16), Advanced AI (Mei 17-18), Benchmarking (Mei 22) |
| D2 | **Integrasi Alembic** | **HIGH** | Ganti `Base.metadata.create_all()` dengan Alembic migration. Buat migration untuk setiap perubahan skema. Tambahkan ke startup script. |
| D3 | **Adopsi ADR formal** | **HIGH** | Buat direktori `docs/adr/` dengan template: **Context → Decision → Consequences**. Prioritaskan ADR untuk: (1) EnsembleWeightedAverage, (2) Dual-write cache, (3) Benchmarking v2 |
| D4 | **Tambahkan deprecation policy** | **MEDIUM** | Setiap endpoint yang memiliki versi baru harus menyertakan header `Deprecation: true` + `Sunset: <date>`. Minimal 1 bulan grace period sebelum penghapusan. |
| D5 | **Semantic versioning** | **MEDIUM** | Tambahkan tag git (`v1.0.0`, `v2.0.0`) untuk setiap rilis besar. Hubungkan dengan CHANGELOG. |
| D6 | **Otomatisasi backup** | **MEDIUM** | Cron job harian untuk backup SQLite + artifacts. Dokumentasikan prosedur restore. |

### Roadmap

```
HIGH (Minggu 1-2):      CHANGELOG.md + Alembic migration + ADR pertama
MEDIUM (Minggu 3-4):    Deprecation policy + Semantic versioning + Backup automation
LOW (Bulan 2):          Migration guides + Disaster recovery drill
```
