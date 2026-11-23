# Final Project Decision — Freeze at 7D

## Ringkasan Keputusan Final
Dokumen ini mencatat keputusan final resmi proyek ECOAIMS pada titik freeze 7D. Keputusan didasarkan pada hasil validasi dan leaderboard demand forecasting yang tersedia, tanpa melakukan retraining model, perubahan source code, atau modifikasi frontend, launcher, artifact, atau komponen lain di luar dokumen ini.

## Keputusan Model Final
- **TFT**: model terbaik untuk demand forecasting pada fase 7D.
- **XGBoost**: baseline tabular terbaik yang menjadi referensi perbandingan.
- **GRU**: sequential lightweight terbaik yang dipilih sebagai kandidat sequential unggulan.

## Model Gagal / Tidak Dipromosikan
- **Hybrid CNN-LSTM**: failed — tidak memenuhi kriteria produksi yang tervalidasi.
- **Seasonal Naive**: failed — tidak layak untuk baseline atau promosi model.
- **TCN** dan **DLinear**: evaluated only / not promoted; keduanya dievaluasi tetapi tidak dipindahkan ke final candidate list.

## Alasan Proyek Dibekukan di 7D
Proyek dibekukan setelah 7D karena TFT telah ditetapkan sebagai top performer advance architecture dengan bukti leaderboard final dan metrics terverifikasi, sementara model-model lain yang dievaluasi tidak dipromosikan ke status produksi baru. Tidak ada perubahan produksi baru yang didokumentasikan setelah gate 7D, dan arsitektur BE/FE tetap dalam kondisi freeze.

## Daftar Dokumen / Artifact Pendukung
- `docs/PROJECT_EXECUTION_HISTORY_UP_TO_7D.md`
- `demand_forecasting/docs/report_7d_advanced_demand_models.md`
- `demand_forecasting/artifacts/demand_model_leaderboard.csv`

## Konsekuensi Operasional
- Tidak ada kelanjutan ke 7E pada saat ini.
- BE dalam status frozen untuk milestone 7D.
- FE dalam status frozen dan hanya menerima validasi endpoint yang sudah tervalidasi.

## Recommended Citation / Usage
Dokumen ini dapat digunakan sebagai referensi resmi untuk:
- Bab 4 disertasi
- Audit teknis
- Final submission proyek

Gunakan dokumen ini sebagai ringkasan keputusan final setelah freeze 7D, dengan merujuk ke file pendukung yang tercantum di atas untuk detail teknis dan hasil validasi.