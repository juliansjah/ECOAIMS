# Report Tahap 6D-E — Transformer + NWP Training Design Gate

## 1. Tujuan

Tahap ini menetapkan decision gate sebelum melakukan training Transformer + NWP untuk PV-WT Supply Forecasting.

Tahap ini tidak melakukan training model, tidak membuat prediction artifact, tidak membuat metrics model, dan tidak mengubah endpoint, leaderboard, manifest, atau Frontend.

## 2. Status Tahap Sebelumnya

Tahap 6D sejauh ini telah menyelesaikan:

- 6D-A: Transformer + NWP readiness audit
- 6D-B: NWP input contract
- 6D-C: NWP contract validator dry-run
- 6D-D: Transformer + NWP shape dry-run

Semua tahap tersebut PASS secara teknis.

## 3. Status Data NWP

Saat ini belum ada real NWP forecast artifact resmi.

Yang tersedia:

- kontrak NWP daily
- validator kontrak NWP
- synthetic NWP sample
- shape dry-run Transformer + NWP

Synthetic NWP hanya valid untuk validasi teknis dan smoke/runtime, bukan untuk klaim performa final.

## 4. Risiko Leakage

Transformer + NWP memiliki risiko leakage tinggi jika memakai weather actual masa depan sebagai input forecast.

Prinsip yang harus dijaga:

- weather actual masa depan tidak boleh dipakai sebagai future input
- NWP future input harus berasal dari forecast/scenario yang tersedia sebelum target date
- synthetic forecast harus diberi label eksplisit
- evaluasi performa dengan synthetic NWP tidak boleh dibandingkan langsung sebagai model production-grade

## 5. Pilihan Jalur Training

Ada tiga jalur yang mungkin:

### Jalur A — Training Transformer dengan Synthetic NWP

Jalur ini hanya boleh dianggap sebagai smoke/engineering test.

Kelebihan:

- menguji training loop
- menguji shape pipeline end-to-end
- menguji artifact generation
- menguji metrics generation

Keterbatasan:

- tidak valid sebagai evaluasi ilmiah final
- tidak boleh dipromosikan ke production
- tidak boleh mengklaim keunggulan model karena NWP bukan forecast nyata

### Jalur B — Training Transformer Historical Lag-only

Jalur ini memakai historical sequence tanpa future NWP token.

Kelebihan:

- bebas dari risiko future weather leakage
- dapat dibandingkan lebih adil dengan LSTM/Bi-LSTM/CNN-LSTM

Keterbatasan:

- bukan Transformer + NWP penuh
- lebih tepat disebut Transformer historical baseline

### Jalur C — Menunggu Real NWP Forecast Artifact

Jalur ini paling kuat secara metodologis.

Kelebihan:

- sesuai tujuan Transformer + NWP
- evaluasi lebih valid untuk forecasting deployment

Keterbatasan:

- perlu sumber NWP nyata
- perlu file forecast dengan issue time dan horizon yang benar
- perlu validasi kontrak lebih ketat

## 6. Rekomendasi

Rekomendasi utama:

1. Jangan melakukan training Transformer + NWP final sebelum ada real NWP forecast artifact.
2. Jika ingin melanjutkan engineering, buat Transformer historical baseline terlebih dahulu.
3. Synthetic NWP hanya boleh digunakan untuk smoke run dan bukan comparison final.
4. Bi-LSTM tetap menjadi best sequential/hybrid candidate comparison saat ini.
5. Production tetap `EnsembleWeightedAverage`.

## 7. Keputusan Design Gate

Keputusan tahap ini:

- Training Transformer + real NWP: HOLD
- Training Transformer + synthetic NWP final: REJECT untuk klaim performa
- Transformer historical baseline: ALLOWED sebagai eksperimen aman
- Transformer + synthetic NWP smoke: ALLOWED sebagai engineering test
- Production promotion: NOT ALLOWED

## 8. Tahap Lanjutan yang Direkomendasikan

Tahap berikutnya yang paling aman:

`6D-F — Transformer Historical Baseline Shape/Training Plan`

Tujuannya membuat baseline Transformer tanpa future NWP terlebih dahulu, agar dapat dibandingkan secara adil dengan Bi-LSTM tanpa risiko leakage.

Alternatif:

`6D-F-smoke — Transformer + Synthetic NWP Training Smoke`

Hanya jika tujuan langsungnya adalah menguji training loop, bukan performa final.

## 9. Batasan

Tahap ini tidak melakukan:

- training Transformer
- pembuatan prediction artifact
- pembuatan metrics model
- perubahan production model
- perubahan endpoint
- perubahan leaderboard
- perubahan manifest
- perubahan Frontend

## 10. Verdict

PASS — decision gate ditetapkan.

Transformer + NWP training final ditahan sampai real NWP forecast artifact tersedia. Jalur aman berikutnya adalah Transformer historical baseline atau synthetic NWP smoke engineering test.
