# RCA 2026-11-23 — `_mpc_select` mengembalikan ConstraintCheck kosong

**Gejala:** backend MPC selalu melaporkan semua constraint "pass" walau tidak pernah diperiksa.
**Penyebab:** `constraint = ConstraintCheck()` di `precooling/optimizer.py::_mpc_select` tidak pernah diisi (default pass).
**Perbaikan:** fungsi baru `precooling.constraints.check_schedule_constraints` (rentang setpoint suhu/RH HVAC, daya listrik HVAC puncak <= kapasitas/COP, jadwal kosong = gagal) dipanggil pada jadwal penuh MPC.
**Tes:** `tests/test_mpc_schedule_constraints.py` (6), `tests/test_ai_input_robustness.py` (5: ramalan AI ngaco/NaN/inf tidak menembus batas).
**Perubahan terkait:** default kenyamanan `PrecoolingEngineInput` 21–25 °C -> 23–26 °C (Permenkes 48/2016, keputusan 30 Okt); `fastapi==0.135.1`, `starlette==0.52.1` dipin; `.env` dan berkas `=*` masuk `.gitignore`; berkas sampah `=5.9.0` dihapus.
**Belum:** kondisi awal ruangan MPC masih dari simulasi sendiri (bukan sensor logger); batas laju setpoint belum ada angkanya; 4 berkas tes tidak bisa dimuat karena modul `scripts/` dan `api.reports.benchmarking.models` tidak ada di zip (1 lagi karena pyarrow di sandbox).

## Tambahan 23 Nov 2026
- Ramalan beban di-clip >= 0 kW (adaptor) diverifikasi dari berkas prediksi: Prophet dayahead MAE 1,6416 -> 1,5668 kW (399 dari 3639 prediksi negatif), RMSE 2,1181 -> 2,0585, R2 0,823 -> 0,833. Pilihan model per variabel TIDAK berubah (Prophet tetap terbaik untuk beban). Pada pasangan yang punya baseline jam-yang-sama-kemarin (n=3072): Prophet clip 1,5454 kW vs baseline 1,389 kW, jadi MASIH kalah dari baseline (gerbang b belum lolos untuk beban).
- Rekonsiliasi item 2.10 vs 2.20 selesai: angka berkas metrics JSON berlaku (RMSE beban 2,366; R2 0,779; nowcast beban MAE 1,121, R2 0,898), terverifikasi dari predictions_model1_xgboost.csv.gz.
- Uji end-to-end: `python -m shadow.run_l0 ...`; replay 2-5 Nov 2026 dengan logger nyata + NASA: 52/52 rekomendasi, 0 pelanggaran batas 18-28 °C.
