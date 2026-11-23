# Report Tahap 6C-A — CNN-LSTM Candidate Audit and Design

## 1. Tujuan

Tahap ini mengaudit kesiapan dan menetapkan desain awal CNN-LSTM sebagai hybrid advanced model candidate untuk PV-WT Supply Forecasting.

Tahap ini belum melakukan training, belum membuat prediction artifact, belum membuat metrics, dan belum mengubah endpoint/API/Frontend.

## 2. Konteks

Tahap sebelumnya telah menutup evaluasi model sequential:

- DLinear: Archived/Removed comparison
- TCN: evaluated but not promoted
- LSTM: promising sequential candidate
- Bi-LSTM: best sequential experimental candidate sejauh ini
- EnsembleWeightedAverage: tetap production model

CNN-LSTM direncanakan sebagai tahap berikutnya sesuai roadmap advanced AI modeling.

## 3. Hasil Audit Existing Assets

Audit repository menunjukkan belum ada script atau artifact CNN-LSTM existing untuk PV-WT Supply Forecasting.

Tidak ditemukan:

- `cnn_lstm_test_predictions.csv`
- `cnn_lstm_metrics.json`
- script training CNN-LSTM
- checkpoint CNN-LSTM

Referensi Conv1d yang ada berasal dari TCN scripts, bukan CNN-LSTM.

## 4. Dependency

Dependency yang tersedia:

- `torch`
- `numpy`
- `pandas`
- `sklearn`

Dengan demikian CNN-LSTM dapat dibuat menggunakan native PyTorch tanpa menambah dependency baru.

## 5. Sumber Data

CNN-LSTM candidate harus memakai pipeline supply forecasting existing:

- `supply_forecasting/artifacts/canonical_supply_daily.csv`
- `split_train_validation_test`
- `get_pv_feature_columns`
- `get_wt_feature_columns`
- `validate_no_leakage`

Target:

- `pv_physical_kWh_day`
- `wt_physical_kWh_day`

PV dan WT dilatih terpisah.

## 6. Desain Input Shape

Input sequence awal:

`(batch, seq_len, features)`

Dengan konfigurasi:

- `seq_len = 30`
- `features = 35`

Untuk `nn.Conv1d`, input harus diubah menjadi:

`(batch, channels, seq_len)`

Sehingga:

`(batch, 35, 30)`

Setelah Conv1d, output diubah kembali menjadi format LSTM:

`(batch, seq_len, conv_channels)`

## 7. Desain Model CNN-LSTM

Desain awal CNN-LSTM native PyTorch:

1. Input sequence `(batch, 30, 35)`
2. Transpose ke `(batch, 35, 30)`
3. Conv1d layer untuk ekstraksi pola temporal lokal
4. ReLU activation
5. Optional dropout
6. Transpose kembali ke `(batch, seq_len, conv_channels)`
7. LSTM dengan `batch_first=True`
8. Ambil output timestep terakhir
9. Linear regression head
10. Output prediksi satu target: PV atau WT

Total supply dihitung dari:

`pv_cnn_lstm_pred + wt_cnn_lstm_pred`

## 8. Prinsip Implementasi

Tahap implementasi CNN-LSTM wajib mengikuti prinsip aman:

1. Output awal hanya ke `output/tmp/cnn_lstm_candidate/`.
2. Tidak menulis ke `supply_forecasting/artifacts/`.
3. Tidak mengubah leaderboard.
4. Tidak mengubah endpoint comparison.
5. Tidak mengubah manifest.
6. Tidak mengubah Frontend.
7. Tidak menghapus DLinear.
8. Tidak mengganti production model.
9. Tidak promosi sebelum prediction CSV dan metrics JSON valid.

## 9. Artifact Temporary yang Diharapkan

Jika training nanti dilakukan, output temporary minimal:

- `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_predictions.csv`
- `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_metrics.json`
- `output/tmp/cnn_lstm_candidate/cnn_lstm_candidate_summary.json`

Kolom predictions minimal:

- `date`
- `pv_actual`
- `pv_cnn_lstm_pred`
- `wt_actual`
- `wt_cnn_lstm_pred`
- `total_actual`
- `total_cnn_lstm_pred`

## 10. Kriteria Evaluasi

CNN-LSTM harus dibandingkan dengan:

- DLinear
- TCN
- LSTM
- Bi-LSTM
- EnsembleWeightedAverage production

Kandidat CNN-LSTM baru layak dipertimbangkan jika mengungguli Bi-LSTM pada PV, WT, dan Total secara konsisten.

## 11. Rekomendasi Tahap Berikutnya

Tahap berikutnya:

`6C-B — CNN-LSTM sequence and shape dry-run`

Tahap 6C-B harus memvalidasi:

- input shape awal `(1066, 30, 35)` pada test
- Conv1d input shape `(batch, 35, 30)`
- LSTM input setelah Conv1d
- no null/non-finite
- test target date 2022-01-31 s.d. 2024-12-31

## 12. Verdict

PASS — CNN-LSTM belum memiliki artifact existing, tetapi dependency dan data pipeline siap. Desain CNN-LSTM native PyTorch ditetapkan dan siap dilanjutkan ke dry-run shape pipeline.
