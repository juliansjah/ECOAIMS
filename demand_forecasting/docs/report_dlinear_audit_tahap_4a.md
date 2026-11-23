# Laporan Audit Kesiapan DLinear — Tahap 4A

**Tanggal**: 2026-05-14  
**Proyek**: ECOAIMS_Adv_BE v-4  
**Tujuan**: Audit kesiapan implementasi DLinear sebagai model ke-4 tanpa training dan tanpa ubah kode production.

---

## 1. Status Kode DLinear

| Item | Status |
|------|--------|
| File/folder `dlinear` di project | ❌ **Belum ada** |
| Direktori `test_dlinear/` | ✅ Ada tapi **kosong** |
| Kode DLinear di `supply_forecasting/` | ❌ Tidak ditemukan |
| Kode DLinear di manapun | ❌ Tidak ditemukan |

**Kesimpulan**: Implementasi DLinear harus dibuat dari awal. Tidak ada kode DLinear yang sudah ada.

---

## 2. Ketersediaan PyTorch & Dependency

| Dependency | Status | Versi |
|-----------|--------|-------|
| `torch` di `requirements.txt` | ✅ Ada (`torch>=2.4.0`) | 2.10.0 (terinstall) |
| `numpy` | ✅ Ada | 1.26.4 |
| `pandas` | ✅ Ada | 3.0.1 |
| `scikit-learn` | ✅ Ada | 1.8.0 |
| `joblib` | ✅ Ada | 1.5.3 |
| CUDA / GPU | ❌ Tidak tersedia | CPU only |

**Kesimpulan**: PyTorch **sudah tersedia** dan terinstall. Semua dependency lain juga siap.  
**Catatan**: DLinear akan berjalan di CPU (CUDA tidak tersedia), tapi untuk data harian (~4748 train samples) dengan feature 35, training CPU masih feasible.

---

## 3. File/Fungsi Training Supply yang Relevan

Semua kode training supply berada di `supply_forecasting/`.

| File | Fungsi | Relevansi untuk DLinear |
|------|--------|------------------------|
| `training_data.py` | `load_canonical_supply_dataset()` | ✅ Load dataset harian 2006-2024 |
| `training_data.py` | `add_temporary_targets()` | ✅ Tambah target `pv_target_kWh_day`, `wt_target_kWh_day` |
| `training_data.py` | `split_train_validation_test()` | ✅ Split kronologis (train 2006-2018, val 2019-2021, test 2022-2024) |
| `training_data.py` | `get_pv_feature_columns()` / `get_wt_feature_columns()` | ✅ Feature selection dengan leakage guard |
| `training_data.py` | `validate_no_leakage()` | ✅ Validasi anti-leakage |
| `features.py` | (fungsi feature engineering) | ✅ Rolling features, dll. |
| `metrics.py` | (metrik evaluasi) | ✅ MAE, RMSE, NRMSE, SMAPE, R², Bias |
| `config.py` | `SupplyConfig` | ✅ Konfigurasi path, kolom, parameter fisik |
| `train_random_forest.py` | Training RF | 📝 **Pola yang bisa ditiru** untuk train DLinear |
| `train_xgboost.py` | Training XGBoost | 📝 **Pola yang bisa ditiru** untuk train DLinear |
| `compare_models.py` | Bandingkan model + update leaderboard | 📝 **Pola yang bisa ditiru** |

**Kesimpulan**: Semua fungsi untuk memuat data training sudah siap dan bisa digunakan ulang oleh DLinear tanpa modifikasi.

---

## 4. Format Data yang Cocok untuk DLinear

### Data mentah

| Atribut | Nilai |
|---------|-------|
| Frekuensi data | **Harian (daily)** |
| Rentang | 2006-01-01 s.d. 2024-12-31 |
| Total baris | ~6940 hari |
| Train | 4748 hari (2006-2018) |
| Validation | 1096 hari (2019-2021) |
| Test | 1096 hari (2022-2024) |
| Jumlah fitur PV | 35 kolom numerik |
| Jumlah fitur WT | 35 kolom numerik |
| Target PV | `pv_target_kWh_day` (float) |
| Target WT | `wt_target_kWh_day` (float) |

### Kesesuaian dengan DLinear

DLinear membutuhkan **sliding window** dari time series. Data harian sangat cocok karena:

- **Window size 7–90 hari**: Train set 4748 hari cukup untuk window size berapapun.
- **Forecast horizon 1 hari (next-step)**: Paling sederhana dan cocok dengan format evaluasi existing.
- **Multi-horizon (7/30 hari)**: Juga dimungkinkan dengan struktur sequence-to-sequence.

### Struktur tensor yang diharapkan

```
X_pv: (num_samples, window_size, num_features_pv)   → float32
y_pv: (num_samples, 1)                                → float32
X_wt: (num_samples, window_size, num_features_wt)   → float32
y_wt: (num_samples, 1)                                → float32
```

---

## 5. Rancangan Artifacts DLinear yang Paling Aman

### 5.1 Artifacts baru yang perlu dibuat

| Artifact | Path | Format | Keterangan |
|----------|------|--------|------------|
| Metrics | `supply_forecasting/artifacts/dlinear_metrics.json` | JSON | Sama seperti `ridge_metrics.json` |
| Test predictions | `supply_forecasting/artifacts/dlinear_test_predictions.csv` | CSV | Sama format seperti `ridge_test_predictions.csv` |
| Model PV | `supply_forecasting/artifacts/model_artifacts/pv/dlinear.pt` | `.pt` (PyTorch) | State dict + config |
| Model WT | `supply_forecasting/artifacts/model_artifacts/wt/dlinear.pt` | `.pt` (PyTorch) | State dict + config |
| Scaler PV | `supply_forecasting/artifacts/model_artifacts/pv/dlinear_scaler.joblib` | `.joblib` | StandardScaler untuk fitur PV |
| Scaler WT | `supply_forecasting/artifacts/model_artifacts/wt/dlinear_scaler.joblib` | `.joblib` | StandardScaler untuk fitur WT |
| Config | `supply_forecasting/artifacts/dlinear_config.json` | JSON | Hyperparams: window_size, learning_rate, dll. |

### 5.2 Update artifacts existing

| Artifact | Perubahan |
|----------|-----------|
| `supply_model_leaderboard.csv` | Tambah baris model `DLinear` |
| `AVAILABLE_MODELS` di `loader_manifest.py` | Tambah `"DLinear"` |
| `MODEL_NAME_MAP` di `loader_manifest.py` | Tambah `"dlinear": "DLinear"` |
| `METRICS_ARTIFACTS` di `loader_manifest.py` | Tambah entry DLinear |
| `PREDICTION_ARTIFACTS` di `loader_manifest.py` | Tambah entry DLinear |
| `MODEL_ARTIFACTS` di `loader_manifest.py` | Tambah entry DLinear (pv + wt) dengan ekstensi `.pt` |

### 5.3 Strategi aman

1. **Gunakan pola yang sudah ada**: Copy pola `train_xgboost.py` → rename jadi `train_dlinear.py`.
2. **Gunakan fungsi existing**: `load_canonical_supply_dataset()`, `add_temporary_targets()`, `split_train_validation_test()`, `get_pv_feature_columns()`, `get_wt_feature_columns()`, `compute_all_metrics()` dari `metrics.py`.
3. **StandardScaler terpisah**: DLinear butuh feature scaling (beda dengan tree-based model). Buat scaler baru, jangan pakai scaler model lain.
4. **Save PyTorch model**: Gunakan `torch.save(model.state_dict(), path)` + simpan juga config sebagai JSON terpisah.

---

## 6. Risiko Teknis Sebelum Implementasi

| Risiko | Tingkat | Penjelasan | Mitigasi |
|--------|---------|------------|----------|
| **Feature scaling** | 🟡 Sedang | DLinear sensitif terhadap skala fitur. Model existing (RF, XGB) tidak pakai scaling. | Tambah `StandardScaler` khusus untuk DLinear. Scaler disimpan sebagai `.joblib` terpisah. |
| **Window size optimal** | 🟡 Sedang | Perlu eksperimen untuk menentukan window size terbaik (7, 14, 30, 90 hari). | Default window=30 hari, evaluasi dengan validasi set. |
| **Data leakage via lookback** | 🟢 Rendah | DLinear bisa akses target hari sebelumnya jika tidak hati-hati. | Gunakan feature columns yang sudah difilter oleh `get_pv_feature_columns()` / `get_wt_feature_columns()`. Jangan sertakan target lag. |
| **Overfitting (neural net)** | 🟡 Sedang | DLinear lebih kompleks dari Ridge, rentan overfit pada 4748 samples. | Early stopping, dropout kecil (0.1), weight decay. |
| **CPU training speed** | 🟡 Sedang | DLinear di CPU untuk 4748 samples × 35 features × epochs ~200. | Estimasi training < 5 menit (cukup cepat untuk data harian). |
| **Output format mismatch** | 🟢 Rendah | Predictions format harus konsisten. | Ikuti format `ridge_test_predictions.csv` yang sudah established. |
| **PyTorch version** | 🟢 Rendah | v2.10.0 sangat baru. Semua API DLinear compatible. | Gunakan `nn.Module` dasar, hindari API eksperimental. |
| **NaN/Inf predictions** | 🟢 Rendah | DLinear bisa menghasilkan NaN jika learning rate terlalu besar. | Gradient clipping, validasi output post-training. |
| **Loader manifest hardcoded** | 🟡 Sedang | `AVAILABLE_MODELS` dan `MODEL_ARTIFACTS` di `loader_manifest.py` hardcoded. | Perlu update manual setelah implementasi DLinear. |
| **Docker image size** | 🟢 Rendah | PyTorch sudah di requirements, image size sudah termasuk PyTorch. | Tidak ada tambahan dependency baru. |

---

## 7. Rekomendasi

### ✅ **LANJUT ke Tahap 4B — Implementasi DLinear**

**Alasan**:

1. **Kesiapan data**: Data harian 2006-2024 (6940 hari) sangat cukup untuk DLinear dengan windowing.
2. **PyTorch tersedia**: Sudah terinstall di environment (`torch 2.10.0`).
3. **Pola jelas**: Ada 3 model existing (Ridge, RF, XGB) yang bisa ditiru struktur kodenya.
4. **Fungsi reuse**: `training_data.py` menyediakan semua fungsi load/split/feature selection yang langsung bisa dipakai.
5. **Risiko rendah**: Risiko utama (scaling, window size) ringan dan ada mitigasi jelas.
6. **Tidak ada blokir**: Tidak ada dependency baru yang perlu ditambahkan.

### Rencana implementasi Tahap 4B (proposal)

```
1. Buat supply_forecasting/train_dlinear.py
   - Implementasi DLinear (nn.Module)
   - Sliding window dataset
   - StandardScaler
   - Training loop dengan early stopping
   - Evaluasi + simpan metrics

2. Buat supply_forecasting/predict_dlinear.py
   - Load model + scaler
   - Predict test set
   - Simpan test_predictions.csv

3. Update supply_forecasting/compare_models.py
   - Deteksi dan bandingkan DLinear

4. Update supply_forecasting/loader_manifest.py
   - Tambah DLinear ke AVAILABLE_MODELS
   - Tambah artifacts DLinear

5. Update supply_forecasting/loader.py
   - Tambah loader untuk DLinear .pt
```

---

## Lampiran: Detail Audit

### A. File yang diperiksa

| File | Status |
|------|--------|
| `requirements.txt` | ✅ PyTorch tersedia (`torch>=2.4.0`) |
| `supply_forecasting/training_data.py` | ✅ Fungsi load, split, feature selection lengkap |
| `supply_forecasting/config.py` | ✅ Konfigurasi path dan parameter |
| `supply_forecasting/metrics.py` | ✅ Fungsi evaluasi lengkap |
| `supply_forecasting/train_random_forest.py` | ✅ Pola training bisa ditiru |
| `supply_forecasting/train_xgboost.py` | ✅ Pola training bisa ditiru |
| `supply_forecasting/compare_models.py` | ✅ Pola leaderboard update |
| `supply_forecasting/loader_manifest.py` | ✅ Format artifacts hardcoded (perlu update) |
| `supply_forecasting/loader_leaderboard.py` | ✅ Loader leaderboard |
| `supply_forecasting/artifacts/ridge_metrics.json` | ✅ Format metrics reference |
| `supply_forecasting/artifacts/supply_model_leaderboard.csv` | ✅ Format leaderboard reference |
| `data/dlinear_validation_plot.png` | File exists (mungkin dari percobaan sebelumnya) |
| `test_dlinear/` | ✅ Folder kosong, siap diisi |

### B. Artifacts existing yang jadi reference

```
supply_forecasting/artifacts/
├── ridge_metrics.json                          ← REFERENCE format
├── random_forest_metrics.json
├── xgboost_metrics.json
├── ridge_test_predictions.csv                  ← REFERENCE format
├── random_forest_test_predictions.csv
├── xgboost_test_predictions.csv
├── supply_model_leaderboard.csv                ← REFERENCE format
├── model_artifacts/
│   ├── pv/ridge.joblib                         ← REFERENCE naming
│   ├── pv/random_forest.joblib
│   ├── pv/xgboost.joblib
│   ├── wt/ridge.joblib
│   ├── wt/random_forest.joblib
│   └── wt/xgboost.joblib
└── canonical_supply_daily.parquet              ← DATA SOURCE