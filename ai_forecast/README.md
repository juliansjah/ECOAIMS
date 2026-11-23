# ai_forecast/ — Proyek 5 Model AI Forecasting (Precooling, Mahasiswa A)

Struktur folder (item 2.1 tracker):

- `data/`      -> CSV sumber data historis (S_2006_2024.csv sudah disalin ke sini).
- `features/`  -> script feature engineering (reusable, dipakai semua 5 model). Item 2.6.
- `models/`    -> satu script training PER MODEL. Konvensi nama file:
                    - model1_xgboost.py
                    - model2_lightgbm.py   (atau model2_random_forest.py)
                    - model3_lstm.py       (atau model3_gru.py)
                    - model4_prophet.py    (atau model4_arima.py)
                    - model5_mlp.py
- `artifacts/` -> hasil training: file model (.joblib/.h5/.pt) + metrics_model<N>_<nama>.json.
                    Setiap model WAJIB simpan metriknya sendiri di sini (item 2.10, 2.12, dst)
                    supaya script compare/ (2.20) bisa baca semuanya tanpa tabrakan nama.
- `compare/`   -> script pembanding akhir (compare_forecast_models.py, item 2.20).

## Aturan penting (biar 5 model gak saling timpa file)
1. Setiap model training script HARUS baca fitur & split data dari `features/` yang SAMA
   (jangan bikin ulang feature engineering di tiap model -- item 2.6 & 2.8 bilang reusable).
2. Setiap model WAJIB simpan metrik ke `artifacts/metrics_model<N>_<nama>.json` dengan
   nama file yang konsisten, karena `compare/compare_forecast_models.py` akan membaca
   SEMUA file `metrics_model*.json` sekaligus.
3. JANGAN taruh script training di root ai_forecast/ -- selalu di dalam models/.

## Catatan data (temuan awal, sebelum item 2.3 dikerjakan formal)
`data/S_2006_2024.csv` (166,561 baris, per jam, 2006-2024) berisi data cuaca
(T2M, RH2M, radiasi matahari, dll) TAPI TIDAK ADA kolom beban listrik (kW).
Item 2.4 minta forecast suhu DAN beban listrik -> perlu digabung dengan sumber
data beban terpisah (kemungkinan dari demand_forecasting/, kolom kWh_per_jam)
saat mengerjakan item 2.3 (import & inspeksi data mentah).

## Skema fitur & target (item 2.4 & 2.5) -- SELESAI
Sumber kebenaran: `features/forecast_schema.py` (penjelasan: `SKEMA_FORECAST_2.4_2.5.md`).
- Target: `outdoor_temp_c` (NASA T2M) dan `load_kw` (HIOKI lt2, dari `WP+_INTVL[Wh]_1`).
- 2.4 nowcast h=1..6 jam; 2.5 day-ahead h=1..24 jam. Kolom target `y_<var>_hHH`.
- Model 2.9-2.19 WAJIB ambil daftar fitur dari `feature_columns(task, var)` dan target dari
  `target_columns(task, var)`, jangan menulis daftar sendiri.
- Validasi ke data asli: `python ai_forecast/features/check_forecast_schema.py`.

## Sumber RH untuk MPC (item 2.5A) -- SELESAI
`features/rh_source.py`. RH BUKAN keluaran model AI; diambil dari data aktual / prakiraan resmi:
- `load_rh_series("nasa" | "aws_brin")` -> seri RH jam-an (RH 100-105% dipotong ke 100, sisanya NaN).
- `rh_for_timestamps(obs, timestamps, official_forecast=None, allow_persistence=False)`:
  observasi -> interpolasi celah <= 2 jam -> prakiraan resmi -> (opsional, eksplisit) RH jam yang
  sama 24 jam lalu. Tidak ada nilai default; kalau RH tidak ada -> `RhUnavailableError`.
  Setiap nilai diberi label `rh_provenance` untuk audit.
- `build_weather_points(temp, rh, ...)` -> list WeatherPoint (divalidasi ke precooling/contracts.py).

## Feature engineering (item 2.6) -- SELESAI
`features/engineer_features.py`:
```python
from ai_forecast.features.forecast_schema import load_temp_series_nasa
from ai_forecast.features.engineer_features import engineer_features, fit_imputer, apply_imputer
X = engineer_features(load_temp_series_nasa("ai_forecast/data/S_2006_2024.csv"), "dayahead", "temp")
# data beban 2026: engineer_features(lt2_df, "nowcast", "load", holiday_dates=[...libur resmi 2026...])
```
- Kolom keluaran = `feature_columns(task, var)` (urutan tetap), index jam-an kontinu.
- Semua fitur hanya dari data <= t0 (diuji: mengubah data masa depan tidak mengubah fitur masa lalu).
- NaN dibiarkan (XGBoost/LightGBM). Untuk MLP/LSTM/Prophet: `fit_imputer(train)` SETELAH split 2.8,
  lalu `apply_imputer()` ke train/val/test.
- Rolling butuh minimal separuh jendela berisi data (agar beban lt2 yang selalu kosong jam 04-05 tetap punya roll24).

## Target forecast (2.7), perbaikan leakage label (2.7A), split kronologis (2.8) -- SELESAI
```python
from ai_forecast.features.targets import build_dataset, horizon_mask
from ai_forecast.features.split import split_data
data = build_dataset(nasa_df, "dayahead", "temp")        # fitur 2.6 + target y_*_h01..h24
train, val, test = split_data(data, task="dayahead")     # kronologis + embargo 24 jam
# per horizon: m = horizon_mask(train, "temp", h); model.fit(train.loc[m, X_cols], train.loc[m, y_col])
```
- `features/targets.py` (2.7): `build_forecast_targets()` = nilai AKTUAL di t0+1..t0+H, NaN tidak diisi.
- `features/split.py` (2.8): NASA -> train <=2018, val 2019-2021, test 2022-2024 (sama dgn split lama);
  data pendek (lt2) -> 70/15/15 rentang waktu. Embargo = horizon maks (6/24 jam) supaya target train
  tidak jatuh di periode val/test.
- 2.7A: `precooling/scripts/train_precooling_ai.py` -> `fit_setpoint_thresholds(train)` menghitung P30/P70
  hanya dari train; `generate_labels(df, thresholds)` wajib menerima ambang itu; split dipindah SEBELUM label.

## Model #1 XGBoost -- training (item 2.9) -- SELESAI
- `features/datasets.py`: `prepare_splits(task, variable)` = sumber -> fitur 2.6 -> target 2.7 -> split 2.8.
  Model #2-#5 WAJIB memakai fungsi ini juga supaya datanya identik.
- `models/model1_xgboost.py`: satu `XGBRegressor` per horizon (direct), per variabel. Target NaN di-mask
  per horizon; fold val hanya untuk early stopping; fold test TIDAK disentuh (evaluasi test = item 2.10).
- Jalankan: `python -m ai_forecast.models.model1_xgboost` (semua) atau
  `python -m ai_forecast.models.model1_xgboost --task nowcast --variable load`.
- Hasil: `artifacts/model1_xgboost/<task>_<variable>.joblib` + `artifacts/model1_xgboost/train_summary.json`
  (metrik VAL per horizon). Libur 2026 opsional: `--holidays libur_2026.txt` (YYYY-MM-DD per baris).

## Model #1 XGBoost -- evaluasi TEST (item 2.10) -- SELESAI
- `models/evaluation.py`: cara hitung MAE/RMSE/R2 yang SAMA untuk kelima model (dipakai lagi di 2.12, 2.15,
  2.17, 2.19 dan dibandingkan di 2.20). "pooled" = semua pasangan (t0, h) valid digabung; juga per horizon,
  dan baseline tanpa ML (persistence, seasonal-naive = jam yang sama kemarin) di pasangan yang sama.
- `models/evaluate_model1_xgboost.py`: muat `.joblib` hasil 2.9, susun ulang data via `prepare_splits`,
  prediksi fold TEST saja. Untuk dayahead juga dihitung subset terbit 20:00 (jadwal operasional MPC).
- Jalankan (setelah 2.9): `python -m ai_forecast.models.evaluate_model1_xgboost`
- Hasil: `artifacts/metrics_model1_xgboost.json`. `headline` = 6 angka (MAE/RMSE/R2 x suhu/beban) task
  dayahead; detail nowcast, per horizon, subset 20:00 dan baseline ada di `results`.

## Model #2 LightGBM -- training (item 2.11) -- SELESAI
- `models/model2_lightgbm.py`: satu `LGBMRegressor` per horizon per variabel (60 model), persis seperti 2.9:
  data dari `prepare_splits` (fitur/target/split identik Model #1), val hanya untuk early stopping,
  test tidak disentuh (evaluasi test = item 2.12). LightGBM dipilih (bukan RandomForest) karena sudah ada di
  requirements.txt utama dan menangani fitur NaN sendiri, jadi fiturnya benar-benar sama dengan Model #1.
- Jalankan: `python -m ai_forecast.models.model2_lightgbm`
- Hasil: `artifacts/model2_lightgbm/<task>_<variable>.joblib` + `train_summary.json` (metrik VAL).

## Format prediksi TEST bersama (sejak 2.11, untuk grafik/tabel perbandingan di frontend)
- Setiap evaluasi model menyimpan `artifacts/predictions/predictions_<model>.csv.gz` dengan kolom
  `model_name, task, variable, unit, t0, target_time, horizon, actual, predicted`
  (t0 = jam ramalan dibuat, target_time = t0 + horizon). Baca dengan `evaluation.read_predictions(path)`.
- Model #1: jalankan ulang `python -m ai_forecast.models.evaluate_model1_xgboost` untuk membuat
  `predictions_model1_xgboost.csv.gz` (metrik tidak berubah).

## Model #2 LightGBM -- evaluasi TEST (item 2.12) -- SELESAI
- `models/evaluate_test.py`: `run_evaluation(modul_model, model_number, ...)` = evaluasi fold TEST yang sama
  dengan 2.10 (evaluation.py), dipakai ulang untuk Model #3-#5. Juga mencetak headline model sebelumnya.
- `models/evaluate_model2_lightgbm.py`: jalankan `python -m ai_forecast.models.evaluate_model2_lightgbm`.
- Hasil: `artifacts/metrics_model2_lightgbm.json` + `artifacts/predictions/predictions_model2_lightgbm.csv.gz`.

## Model #3 LSTM/GRU -- windowing time-series (item 2.13) -- SELESAI
`features/sequences.py` mengubah DataFrame hasil `prepare_splits` (fitur 2.6 + target 2.7 + split 2.8,
data yang IDENTIK dengan Model #1/#2) menjadi jendela 3D **(samples, timesteps, fitur)** untuk model sequence:
```python
from ai_forecast.features.sequences import fit_sequence_scaler, build_sequences, build_all_sequences
scaler = fit_sequence_scaler(ds.train, ds.feature_cols, ds.target_cols)       # train SAJA
seq = build_sequences(ds.val, ds.feature_cols, ds.target_cols, window=24, scaler=scaler, history=ds.train)
seq.X.shape          # (n_sampel, 24, n_fitur)   seq.Y (n_sampel, n_horizon)   seq.mask   seq.batch(idx)
scaler, seqs = build_all_sequences(ds, window=24)   # train / val (history=train) / test (history=train+val)
```
- `buat_sequence` = alias `build_sequences` (nama di tracker). Timestep = JAM, bukan baris: jendela disusun di
  index jam-an kontinu (lt2 nowcast punya jam hilang), jam hilang -> imputer 2.6 (`fit_imputer`, train saja).
- Fitur & target distandardisasi (z-score) dengan mean/std fold TRAIN; target NaN tetap NaN -> `mask` per horizon
  (TARGET_NAN_POLICY). `scaler.inverse_transform_targets()` mengembalikan ke °C / kW.
- Anti-leakage: jendela hanya berisi jam <= t0 (diuji: mengubah data setelah t0 tidak mengubah jendela t0).
  `history` = fold sebelumnya (observasi masa LALU) untuk sampel awal fold; history yang tumpang-tindih ditolak.
- Hemat memori: matriks kontinu (T, fitur) disimpan sekali, jendela diambil per batch (`batch(idx)`) --
  NASA dayahead train 113.928 x 24 x 46 hanya ~21 MB, bukan ~500 MB bila dimaterialisasi.
- Diuji ke data asli (13 Okt 2026): suhu NASA dayahead train (113.928, 24, 46), val (26.280, 24, 46),
  test (26.303, 24, 46); beban lt2 dayahead train (1.134, 24, 41), test (248, 24, 41); semua tanpa NaN.
- Test: `tests/test_ai_forecast_sequences.py` (12 test, tidak butuh torch).

## Model #3 LSTM/GRU -- training (item 2.14) -- KODE SELESAI, training dijalankan di laptop
`models/model3_lstm.py` (PyTorch, sesuai keputusan di `ai_forecast/requirements.txt`; tensorflow tidak dipakai):
- Arsitektur: `LSTM`/`GRU(hidden, num_layers, batch_first)` -> Dropout -> `Linear(n_horizon)`; output
  = SEMUA horizon sekaligus (H+1..H+6 nowcast / H+1..H+24 dayahead) dalam skala z-score -> 1 model per
  (task, variabel) = 4 model (beda dgn Model #1/#2 yang 60 model direct). Bukan sigmoid/binary.
- Data persis Model #1/#2: `prepare_splits` -> `build_all_sequences` (2.13). Loss MSE ter-mask per horizon;
  VAL hanya untuk early stopping (MAE val satuan asli, `patience`); TEST tidak disentuh.
- Jalankan: `python -m ai_forecast.models.model3_lstm` (semua) / `--task nowcast --variable load` /
  `--cell gru` / `--epochs N --threads 4` (coba cepat). Perkiraan waktu CPU: beban lt2 < 1 menit per kombinasi,
  suhu NASA (114 ribu jendela) ~5-15 menit per kombinasi.
- Hasil: `artifacts/model3_lstm/<task>_<variable>.joblib` (bundle: bobot numpy + scaler + metadata + riwayat
  epoch) + `<task>_<variable>.pt` (state_dict torch) + `train_summary.json` (metrik VAL per horizon, format sama).
- Test: `tests/test_ai_forecast_model3_lstm.py` (9 test; di-skip otomatis bila torch tidak ada).

## Model #3 LSTM/GRU -- evaluasi TEST (item 2.15) -- KODE SELESAI, dijalankan setelah 2.14
- `models/evaluate_model3_lstm.py`: `python -m ai_forecast.models.evaluate_model3_lstm` -> evaluasi fold TEST
  yang sama dgn 2.10/2.12 lewat `evaluate_test.run_evaluation` (metrik identik `evaluation.py`).
- `evaluate_test.py` kini mendukung model jendela: modul boleh mendeklarasikan `USES_HISTORY = True`
  (predict menerima `history=train+val` untuk sampel awal test), `BUNDLE_EXT`, dan `load_bundle`.
  Model #1/#2 tidak berubah (default lama).
- Hasil: `artifacts/metrics_model3_lstm.json` (headline 6 angka dayahead) +
  `artifacts/predictions/predictions_model3_lstm.csv.gz` (format bersama untuk grafik FE).
- Test: `tests/test_ai_forecast_model3_eval.py` (5 test; di-skip bila torch tidak ada).

## Model #4 Prophet -- training (item 2.16) -- KODE SELESAI, training dijalankan di laptop
`models/model4_prophet.py` (Prophet, sesuai keputusan di `ai_forecast/requirements.txt`; `pip install prophet`):
- Prophet di-fit HANYA pada seri aktual jam-an fold TRAIN (tren + musiman harian; + mingguan utk beban;
  + tahunan utk suhu NASA). Satu model per (task, variabel) = 4 model, disimpan sebagai JSON Prophet
  (`<task>_<variable>_prophet.json`) + bundle `.joblib`.
- Ramalan bergulir TANPA refit: `yhat(t0+h) + r(t0) * phi^h`, r(t0) = residual observasi terakhir (kolom
  `<var>_lag0` fitur 2.6), phi = autokorelasi lag-1 residual di train (koreksi AR(1)). Tanpa koreksi =
  Prophet murni (metrik VAL-nya ikut disimpan sbg pembanding: `val_metrics_pure_prophet`). y(t0) NaN -> koreksi 0.
- Anti-leakage: hanya data <= t0 (diuji: merusak baris lain tidak mengubah prediksi baris t0).
- Jalankan: `python -m ai_forecast.models.model4_prophet` (semua) / `--task dayahead --variable load` /
  `--no-residual-ar` (Prophet murni). Perkiraan: beban < 1 menit, suhu NASA (114 ribu jam) beberapa menit per kombinasi.
- Hasil: `artifacts/model4_prophet/<task>_<variable>.joblib` + `_prophet.json` + `train_summary.json`.
- Test: `tests/test_ai_forecast_model4_prophet.py` (10 test; di-skip bila prophet tidak ada).

## Model #4 Prophet -- evaluasi TEST (item 2.17) -- KODE SELESAI, dijalankan setelah 2.16
- `python -m ai_forecast.models.evaluate_model4_prophet` -> fold TEST yang sama (evaluate_test.run_evaluation).
- Hasil: `artifacts/metrics_model4_prophet.json` + `artifacts/predictions/predictions_model4_prophet.csv.gz`.
- Test: `tests/test_ai_forecast_model4_eval.py` (4 test; di-skip bila prophet tidak ada).

## Model #5 MLP -- training (item 2.18) -- SELESAI
`models/model5_mlp.py` (MLPRegressor scikit-learn, pembanding neural network paling sederhana):
- Strategi direct seperti Model #1/#2: satu MLPRegressor per horizon per variabel (60 model); target NaN
  di-mask per horizon (MLP tidak menerima NaN di y; beban lt2 tidak punya t0 dgn 24 target lengkap).
- Fitur: imputer 2.6 (median per jam) + z-score, di-fit HANYA dari fold train (`FeatureScaler`); target
  di-z-score dari train. Early stopping MANUAL di fold VAL kronologis (`partial_fit` per epoch, simpan bobot
  terbaik, patience) -- bukan `validation_fraction` acak bawaan sklearn -- supaya VAL dipakai persis seperti
  Model #1-#3. TEST tidak disentuh.
- Hiperparameter awal: suhu (64,32) alpha 1e-4; beban (32,16) alpha 1e-2.
- Jalankan: `python -m ai_forecast.models.model5_mlp` (semua, ~10 menit CPU) / `--epochs 5` (coba cepat).
- Hasil: `artifacts/model5_mlp/<task>_<variable>.joblib` + `train_summary.json`.
- Test: `tests/test_ai_forecast_model5_mlp.py` (9 test, tanpa dependensi tambahan).

## Model #5 MLP -- evaluasi TEST (item 2.19) -- SELESAI
- `python -m ai_forecast.models.evaluate_model5_mlp` -> fold TEST yang sama (evaluate_test.run_evaluation).
- Hasil: `artifacts/metrics_model5_mlp.json` + `artifacts/predictions/predictions_model5_mlp.csv.gz`.
- Test: `tests/test_ai_forecast_model5_eval.py` (4 test).

## Pembanding 5 model (item 2.20) -- SELESAI
`compare/compare_forecast_models.py` membaca SEMUA `artifacts/metrics_model*.json` dan mencetak SATU tabel:
baris = model (5 berdampingan), kolom = MAE/RMSE/R2 suhu & beban. Tabel utama = dayahead (ramalan utk MPC),
lalu nowcast, subset terbit 20:00, baseline tanpa ML, dan MAE per horizon. `*` = terbaik per kolom.
Tidak ada angka yang dihitung ulang (semua dibaca dari file metrics = sumber kebenaran tunggal).
- Jalankan: `python -m ai_forecast.compare.compare_forecast_models` (`--strict` -> exit 2 bila belum 5 model).
- Hasil: `artifacts/compare/compare_forecast_models.md` (siap tempel ke laporan), `.json` (ringkasan + peringkat,
  dipakai 2.21/frontend), `compare_<task>.csv`, `per_horizon_<task>_<var>.csv`.
- Test: `tests/test_ai_forecast_compare.py` (7 test).

## Pemilihan model otomatis (item 2.21) + dashboard 5 model -- SELESAI
Arahan pembimbing 14 Okt 2026: pemilihan model otomatis, grafik 5 model ditampilkan di frontend.
- `compare/select_best_model.py`: aturan tetap -- per variabel, peringkat MAE (asc), RMSE (asc), R2 (desc) di TEST
  dayahead pooled; skor = rata-rata peringkat; seri -> MAE terkecil. Cek baseline seasonal-naive di pasangan sama.
  Strategi `single` = satu model untuk semua (rata-rata MAE/MAE baseline). Hasil 16 Okt: suhu = MLP, beban = Prophet
  (belum mengalahkan baseline), tunggal = LightGBM. `python -m ai_forecast.compare.select_best_model --strict`.
- `dashboard_data.py` + `api/routes/ai_forecast_dashboard.py` (read-only, butuh login):
  `GET /api/v1/ai-forecast/summary`, `/selection?strategy=`, `/per-horizon?task=&variable=&metric=`,
  `/predictions?task=&variable=&horizon=&models=&start=&end=`. Folder artefak bisa diganti dengan env
  `ECOAIMS_AI_FORECAST_ARTIFACTS`.
- FE: tab "AI Forecast (5 Model)".
- Test: `tests/test_ai_forecast_select.py`, `tests/test_ai_forecast_dashboard.py`.

## Adaptor AI -> MPC v2 (item 3.2) + verifikasi constraint (3.3) -- dibuat ulang 24 Okt 2026
Keputusan pembimbing D1/D2 (19 Okt): ramalan AI TIDAK menggantikan cuaca terukur.
- `mpc_adapter.py`: `build_payload(day, AdapterConfig(), load_measured_weather())` -> `(PrecoolingEngineInput, provenance)`.
  `weather[]` = terukur s.d. t0 (20:00 hari sebelumnya) + placeholder persistensi 24 jam berlabel; ramalan masuk blok
  `ai_forecast` (suhu dari model terpilih 2.21; beban di-clip >= 0 kW; RH kosong). Hanya ramalan dengan `t0 == issue_time`.
  Jam operasional: langkah jam 07 (50 % terisi) s.d. 15, Senin-Jumat, daftar libur opsional. Timestamp `+07:00`.
- Engine: `precooling/forecast_context.py` (jam > t0 memakai ramalan; titik terukur tidak ditimpa), hook di
  `PrecoolingEngineService.run()/selector_preview()` + catatan audit `apply_ai_forecast`; `simulator.py` menghitung
  KPI kenyamanan hanya di jam operasional; bawaan kenyamanan 23-26 °C (Permenkes 48/2016).
- Skrip (jalankan dari root BE, dengan path file):
  `python precooling/scripts/validate_adapter_3_2.py` dan `python precooling/scripts/verify_constraints_3_3.py`
  (`--quick` untuk 3 hari). Keluaran di `output/precooling/*.json`. Konfigurasi precooling terisolasi.
- Hasil 24 Okt 2026 (36 hari kerja 2024, 3 hari kerja pertama tiap bulan): MAE suhu AI 0,63 °C vs persistensi
  0,71 °C (AI lebih baik 24/36 hari); constraint keras 432/432 lolos; MPC selalu mengembalikan `ConstraintCheck()`
  kosong (108/108) -> status 'pass' MPC bukan bukti (3.19).
- Test: `tests/test_ai_forecast_mpc_adapter.py` (16).
- Keterbatasan: NASA dibaca sebagai WIB (belum diverifikasi); ramalan dari file TEST (backtest, bukan live);
  parameter bangunan bawaan engine; model laten belum mereproduksi dehumidifikasi AC (3.20).
