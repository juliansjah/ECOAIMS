# Report Tahap 6D — Final Closure Transformer + NWP / Historical Baseline

## 1. Tujuan

Laporan ini menutup Tahap 6D sebagai evaluasi Transformer + NWP readiness dan Transformer historical baseline untuk PV-WT Supply Forecasting.

Tahap ini tidak melakukan promosi model ke production, endpoint, leaderboard, manifest, atau Frontend.

## 2. Tahap yang Diselesaikan

Tahap 6D telah menyelesaikan:

- 6D-A: Transformer + NWP readiness audit
- 6D-B: NWP input contract
- 6D-C: NWP contract validator dry-run
- 6D-D: Transformer + NWP shape dry-run
- 6D-E: Transformer + NWP training design gate
- 6D-F1: Transformer historical shape dry-run
- 6D-F2: Transformer historical candidate training
- 6D-F3: Transformer historical comparison closure

## 3. Commit Terkait

Commit utama Tahap 6D:

- `fd22218 — Add Transformer NWP readiness audit report`
- `93c8b62 — Add NWP input contract for Transformer supply forecasting`
- `ac6f599 — Add NWP contract validator dry-run`
- `433d831 — Add Transformer NWP shape dry-run pipeline`
- `22ad334 — Add Transformer NWP training design gate`
- `9ca8333 — Add Transformer historical shape dry-run pipeline`
- `8f93553 — Add Transformer historical candidate training script and report`
- `2fafcfd — Add Transformer historical comparison closure report`

## 4. Status Transformer + NWP

Transformer + NWP readiness valid secara teknis:

- dependency dasar tersedia
- kontrak NWP ditetapkan
- validator NWP synthetic sample PASS
- shape pipeline Transformer + NWP PASS

Namun training Transformer + real NWP tetap HOLD karena belum ada real NWP forecast artifact resmi.

Synthetic NWP hanya layak untuk smoke/runtime engineering test, bukan klaim performa final.

## 5. Status Transformer Historical Baseline

Transformer historical baseline berhasil:

- shape dry-run PASS
- controlled training PASS
- prediction CSV temporary valid
- metrics JSON temporary valid
- summary JSON menyimpan constraints valid
- tidak memakai future NWP token
- tidak memakai weather actual masa depan sebagai future input

## 6. Metrics Transformer Historical

Hasil controlled training Transformer historical baseline:

| Target | RMSE | R² | Bias | sMAPE |
|---|---:|---:|---:|---:|
| PV | 27.8182 | 0.2883 | 3.8264 | 13.4338 |
| WT | 4.1053 | 0.5187 | -0.6731 | 178.0134 |
| Total | 27.5797 | 0.2656 | 3.1533 | 12.9906 |

## 7. Perbandingan dengan Best Candidate

Bi-LSTM candidate tetap lebih baik:

| Target | Bi-LSTM RMSE | Bi-LSTM R² | Transformer Hist RMSE | Transformer Hist R² |
|---|---:|---:|---:|---:|
| PV | 27.0258 | 0.3282 | 27.8182 | 0.2883 |
| WT | 4.0386 | 0.5342 | 4.1053 | 0.5187 |
| Total | 26.9164 | 0.3005 | 27.5797 | 0.2656 |

## 8. Keputusan Status Model

Status akhir setelah Tahap 6D:

- `EnsembleWeightedAverage`: production model
- `Bi-LSTM`: best sequential/hybrid candidate comparison
- `Transformer Historical`: evaluated, not promoted
- `Transformer + NWP`: readiness complete, training HOLD until real NWP artifact exists
- `CNN-LSTM`: evaluated but not promoted
- `LSTM`: promising candidate
- `TCN`: evaluated but not promoted
- `DLinear`: archived comparison

## 9. Alasan Transformer Tidak Dipromosikan

Transformer Historical tidak dipromosikan karena:

1. Tidak mengungguli Bi-LSTM pada PV, WT, atau Total.
2. Output masih berada pada temporary workflow.
3. Tidak ada artifact resmi production/candidate comparison.
4. Transformer + real NWP belum dapat dilatih karena belum ada real NWP forecast artifact.
5. Production model existing tetap lebih stabil.

## 10. Batasan

Tahap 6D tidak melakukan:

- perubahan production model
- update endpoint
- update leaderboard
- update manifest
- update Frontend
- penghapusan DLinear
- promosi Transformer ke candidate comparison resmi

## 11. Rekomendasi Lanjutan

Tahap berikutnya yang paling aman adalah masuk ke:

`Tahap 7 — Demand Energy Forecasting Advanced Models`

Tahap 7 harus dimulai dari audit data demand, target definition, train/validation/test split, dan baseline readiness sebelum model LSTM/Bi-LSTM/CNN-BiLSTM/Transformer untuk demand dibuat.

Transformer + real NWP dapat dibuka kembali setelah real NWP forecast artifact tersedia.

## 12. Verdict

PASS — Tahap 6D selesai.

Transformer + NWP readiness valid, tetapi training real NWP ditahan. Transformer historical baseline valid secara teknis, tetapi tidak dipromosikan karena belum mengungguli Bi-LSTM.
