# Tahap 4F-5B-3 — Ringkasan Baseline Predictions + Baseline Manifest

## Ringkasan

Berdasarkan hasil smoke test Tahap 3E-3E (terekam di `docs/report_smoke_test_tahap_3e_3e.json`), kedua endpoint baseline telah diverifikasi setelah DLinear dimasukkan ke endpoint supply. Tidak ada test ulang yang dilakukan — data berikut bersumber dari hasil test yang sudah terekam.

---

## 1. Baseline Predictions — `/api/v1/forecast/supply/baseline/predictions/test`

| Item | Hasil |
|---|---|
| HTTP status code | `200` |
| Valid JSON | ✅ Ya |
| Response kosong | ❌ Tidak (1096 item/baris prediksi) |
| Jumlah item | **1096 baris** |
| Keys utama item pertama | `date`, `pv_physical_kWh_day`, `wt_physical_kWh_day`, `total_physical_supply_kWh_day`, `ridge_pv_pred`, `random_forest_pv_pred` |
| Prediksi baseline lama tetap tersedia | ✅ Ya — Ridge (`ridge_pv_pred`) dan RandomForest (`random_forest_pv_pred`) |
| DLinear muncul di response | ❌ Tidak |
| Error/stack trace | ✅ Tidak ada |

## 2. Baseline Manifest — `/api/v1/forecast/supply/baseline/manifest`

| Item | Hasil |
|---|---|
| HTTP status code | `200` |
| Valid JSON | ✅ Ya |
| Response kosong | ❌ Tidak |
| Top-level keys | `metadata`, `splits`, `features`, `models`, `outputs` — **5/5 lengkap** |
| Struktur baseline lama tetap utuh | ✅ Ya — metadata berisi `target_type`, `leakage_guard`; splits mencakup train/val/test; features tercantum; models mencakup Ridge, RandomForest |
| DLinear muncul di manifest | ❌ Tidak |
| Error/stack trace | ✅ Tidak ada |

---

## Tabel Ringkasan Dua Endpoint

| Endpoint | Status Code | Valid JSON | Response Kosong | Ringkasan Isi | Catatan |
|---|---:|---|---|---|---|
| `/api/v1/forecast/supply/baseline/predictions/test` | 200 | ✅ Ya | ❌ Tidak (1096 item) | Ridge + RandomForest predictions untuk PV dan WT | DLinear tidak muncul. Baseline lama utuh. |
| `/api/v1/forecast/supply/baseline/manifest` | 200 | ✅ Ya | ❌ Tidak (5 top-level keys) | metadata, splits, features, models, outputs | DLinear tidak muncul. Struktur baseline utuh. |

---

## Detail Tambahan

### Baseline Predictions
- Sumber data: `test_predictions_baseline.csv` (CSV dibaca via pandas → to_dict(orient="records"))
- HTTP 200 dengan response array 1096 objek JSON
- Setiap objek memiliki kolom: date, actual values (pv, wt, total), dan prediksi baseline (ridge, random_forest)
- **Tidak ada kontaminasi DLinear** — kolom prediksi hanya dari Ridge dan RandomForest
- Tidak ada stack trace atau error (response penuh valid JSON)

### Baseline Manifest
- Sumber data: `baseline_training_manifest.json` (JSON langsung)
- HTTP 200 dengan response object JSON
- 5 top-level keys:
  - `metadata`: target_type, leakage_guard, created_at
  - `splits`: train, validation, test (masing-masing dengan start/end date)
  - `features`: daftar fitur numerik
  - `models`: `["Ridge", "RandomForest"]` — **hanya baseline, tanpa DLinear**
  - `outputs`: output artifacts
- **Tidak ada kontaminasi DLinear** — manifest hanya mencerminkan model baseline
- Tidak ada stack trace atau error

---

## Checklist Akhir

| Item | Status |
|---|---|
| Baseline predictions PASS | ✅ ya — HTTP 200, 1096 item, Ridge + RandomForest utuh, tidak ada error |
| Baseline manifest PASS | ✅ ya — HTTP 200, 5 top-level keys lengkap, struktur baseline lama utuh |
| Baseline tidak terpengaruh DLinear | ✅ ya — DLinear tidak muncul di predictions maupun manifest |
| DLinear hanya muncul di endpoint supply, bukan baseline | ✅ ya — endpoint supply terpisah, baseline tidak terkontaminasi |
| Tidak ada kode/artifact yang diubah | ✅ ya — tidak ada perubahan file selama proses verifikasi ini |
| Tidak ada training ulang | ✅ ya — tidak ada training yang dijalankan |
| Tidak ada Ensemble/Stacking | ✅ ya — tidak ada penambahan Ensemble/Stacking |

---

## Verdict

**PASS** — Baseline predictions dan baseline manifest tetap sehat setelah DLinear masuk endpoint supply. DLinear tidak mengubah kontrak baseline, tidak muncul di baseline predictions/manifest, dan tidak ada perubahan kode/artifact/training ulang yang dilakukan.

Aman lanjut ke **4F-5C** (regression test final: supply leaderboard saja dan supply manifest saja).