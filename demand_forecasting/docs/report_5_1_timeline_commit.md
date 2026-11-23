# TIMELINE COMMIT/RELEASE (Sub-prompt 5.1)

> **Peran:** Software Evolution Analyst  
> **Tanggal:** 23 Mei 2026  
> **Data:** 103 commits dari 2026-03-12 s.d. 2026-05-22 (72 hari)

---

## Ringkasan Aktivitas

| Metrik | Nilai |
|--------|-------|
| Total commits | **103** |
| Rentang waktu | **72 hari** (12 Mar – 22 Mei 2026) |
| Hari aktif (dengan commit) | **16 hari** |
| Rata-rata commit/hari aktif | **6,4 commit** |
| Median commit/hari aktif | **3 commit** |
| Hari paling produktif | **17 Mei** (31 commit) |
| Gap terpanjang tanpa commit | **28 hari** (13 Mar – 9 Apr) |

### Periode Aktivitas

```
Mar 12   ■■■ (3)          ← Freeze baseline
        ═══ 28 hari GAP ═══
Apr 10   ■■■■■■ (6)       ← Auth + Captcha + Dashboard
Apr 11   ■■■■ (4)
Apr 12   ■ (1)
Apr 14   ■ (1)            ← gitlab_brin
        ═══ 12 hari GAP ═══
Apr 26   ■■ (2)           ← FINAL_REPORT, Docker cleanup
        ═══ 5 hari GAP ═══
May 02   ■ (1)            ← Fix
May 03   ■■ (2)           ← LSTM fix
        ═══ 8 hari GAP ═══
May 12   ■■ (2)           ← Data pipeline, gitignore
May 13   ■■■■■■■■■■■■■■■■ (16)  ← Supply forecasting FOUNDATION
May 14   ■■■■■■■■ (8)     ← Estimator, Baseline, Physical API
May 15   ■■■■■■ (6)       ← Ensemble, Audit reports
May 16   ■■■■ (4)         ← Weather upload, Predictions endpoint
May 17   ■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■ (31)  ← Semua advanced AI models!
May 18   ■■■■■■■■■■■■■■■ (15)  ← GRU, Promotion, Closure reports
        ═══ 4 hari GAP ═══
May 22   ■ (1)            ← Benchmarking endpoint
```

---

## Distribusi Jenis Commit

Klasifikasi berdasarkan pola pesan commit:

| Jenis | Jumlah | % | Contoh |
|-------|--------|---|--------|
| **feat** (fitur baru) | ~14 | 13,6% | `feat(auth)`, `feat: add … endpoints` |
| **fix** (perbaikan) | ~5 | 4,9% | `fix: perbaiki LSTM`, `Fix API CSRF Token` |
| **docs** (dokumentasi) | ~7 | 6,8% | `docs: add … documentation`, `docs(fpa): …` |
| **chore** (maintenance) | ~2 | 1,9% | `chore: ignore …`, `chore: hapus …` |
| **test** | ~1 | 1,0% | `test: verifikasi LSTM …` |
| **Add** (penambahan feature/docs) | ~74 | **71,8%** | Semua commit `Add …` (campuran feat + docs) |
| **Total** | **103** | **100%** | |

> **Catatan:** Mayoritas commit menggunakan format `Add <feature/report>` tanpa prefix terstruktur.  
> Ini menunjukkan proyek tidak menerapkan konvensi *Conventional Commits* secara ketat.

### Pola Berdasarkan Fase

| Fase | Tanggal | Jumlah Commit | Dominasi |
|------|---------|:------------:|----------|
| **Fase 0 — Baseline** | 12 Mar | 3 | Freeze + Quickstart |
| **Fase 1 — Auth & Dashboard** | 10–12 Apr | 12 | `feat(auth)`, `fix(dashboard)`, `docs(fpa)` |
| **Fase 2 — LSTM & Cleanup** | 26 Apr – 3 Mei | 5 | `fix: LSTM`, `docs: FINAL_REPORT` |
| **Fase 3 — Supply Foundation** | 12–16 Mei | 36 | Ridge, RF, XGBoost, DLinear, Ensemble |
| **Fase 4 — Advanced AI** | 17–18 Mei | 46 | TCN, LSTM, BiLSTM, CNN-LSTM, Transformer, GRU |
| **Fase 5 — Benchmarking** | 22 Mei | 1 | Benchmarking endpoint |

---

## Hotfix / Breaking Change

### Hotfix Teridentifikasi

| Hash (perkiraan) | Pesan | Analisis |
|------------------|-------|----------|
| `fix: perbaiki LSTM fallback …` | **Hotfix LSTM** — memperbaiki mekanisme fallback model, menambah endpoint status model, meningkatkan logging peringatan. Ditandai `test:` terpisah untuk verifikasi. |
| `Fix API CSRF Token` | **Hotfix Keamanan** — memperbaiki CSRF token yang tidak berfungsi pada API auth. |
| `fix(dashboard): prefer live sensor timestamp` | **Hotfix Dashboard** — preferensi timestamp sensor langsung agar KPI window akurat. |
| `Fix` (1 commit, 2 Mei) | **Hotfix tidak terdokumentasi** — tidak ada deskripsi. Perlu investigasi lebih lanjut. |

### Breaking Change Potensial

| Pesan | Analisis Risiko |
|-------|-----------------|
| `gitlab_brin` | Commit side-branch atau merge dari repo GitLab BRIN. Berpotensi mengubah struktur kode atau konfigurasi. Perlu dicek isi perubahan. |
| `Harden AWS daily weather aggregation` | Perubahan pada logika aggregasi cuaca AWS. Berpotensi mengubah output jika ada perubahan algoritma. |
| `Remove backend.log from tracking, add *.log to gitignore` | Perubahan konfigurasi git — tidak mengubah kode, tapi bisa memengaruhi environment development. |

### Kesimpulan Hotfix/Breaking Change

- **Hotfix:** Minimal 4 commit perbaikan (LSTM fallback, CSRF token, dashboard timestamp, +1 misterius)
- **Breaking change:** Tidak ada yang eksplisit; `gitlab_brin` perlu diverifikasi
- **Risiko laten:** Semua `Add` commit pada fase 4 (46 commit) dilakukan tanpa pengujian regresi otomatis (tidak ada CI/CD), sehingga potensi *silent breaking change* tinggi

---

## Pola Perubahan (Insight)

### 1. Lonjakan Ekstrem (17–18 Mei: **46 commit / 2 hari**)
- Fase paling agresif: implementasi 6 arsitektur AI berbeda (TCN, LSTM, BiLSTM, CNN-LSTM, Transformer, GRU)
- Risiko: *Code review* tidak memungkinkan dalam volume sebesar itu; kemungkinan *tech debt* tinggi

### 2. Gap Panjang (28 + 12 + 10 hari tanpa aktivitas)
- Total **62%** dari rentang waktu proyek adalah hari tanpa commit
- Pola *burst-based development*: kerja intensif 2–3 hari, lalu jeda panjang

### 3. Tidak Ada CI/CD Pipeline Terintegrasi
- Tidak ada commit `ci:` atau `build:` — tidak terlihat ada GitHub Actions atau Jenkins
- Semua pengujian dilakukan manual (`test: verifikasi`, `smoke_test_*`)

### 4. Dokumentasi vs Kode
- Dari 103 commit, sekitar **40–50%** adalah laporan dokumentasi (format `docs/` atau `docs:`)
- Rasio dokumentasi terhadap kode fungsional tergolong tinggi — menandakan pendekatan *documentation-driven development*

### 5. Evolusi Arsitektur
```
Precooling ──> Auth ──> AWS Weather ──> Supply Estimator ──> Supply Forecasting ──> Advanced AI Models ──> Benchmarking
(Mar)        (Apr)       (Mei 13)          (Mei 14)              (Mei 13-15)              (Mei 17-18)           (Mei 22)
```
- Proyek berkembang dari sistem kontrol (precooling) ke prediksi energi (supply forecasting)
- *Demand forecasting* belum disentuh — HOLD karena data tidak tersedia

---

## Rekomendasi

1. **Adopsi Conventional Commits** secara ketat (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `ci:`) untuk memudahkan *changelog generation*
2. **Batasi ukuran commit burst** — maksimal 10–15 commit per hari untuk menjaga kualitas
3. **Kurangi gap panjang** dengan *continuous integration* ringan (commits setiap 1–2 hari)
4. **Integrasi CI/CD** agar setiap commit otomatis di-*smoke test* — mengurangi risiko *silent regression*
5. **Audit commit `gitlab_brin`** untuk memastikan tidak ada *unintended side effect*
