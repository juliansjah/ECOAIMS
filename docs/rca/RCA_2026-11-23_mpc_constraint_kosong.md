# RCA 2026-11-23 — `_mpc_select` mengembalikan ConstraintCheck kosong

**Gejala:** backend MPC selalu melaporkan semua constraint "pass" walau tidak pernah diperiksa.
**Penyebab:** `constraint = ConstraintCheck()` di `precooling/optimizer.py::_mpc_select` tidak pernah diisi (default pass).
**Perbaikan:** fungsi baru `precooling.constraints.check_schedule_constraints` (rentang setpoint suhu/RH HVAC, daya listrik HVAC puncak <= kapasitas/COP, jadwal kosong = gagal) dipanggil pada jadwal penuh MPC.
**Tes:** `tests/test_mpc_schedule_constraints.py` (6), `tests/test_ai_input_robustness.py` (5: ramalan AI ngaco/NaN/inf tidak menembus batas).
**Perubahan terkait:** default kenyamanan `PrecoolingEngineInput` 21–25 °C -> 23–26 °C (Permenkes 48/2016, keputusan 30 Okt); `fastapi==0.135.1`, `starlette==0.52.1` dipin; `.env` dan berkas `=*` masuk `.gitignore`; berkas sampah `=5.9.0` dihapus.
**Belum:** kondisi awal ruangan MPC masih dari simulasi sendiri (bukan sensor logger); batas laju setpoint belum ada angkanya; 4 berkas tes tidak bisa dimuat karena modul `scripts/` dan `api.reports.benchmarking.models` tidak ada di zip (1 lagi karena pyarrow di sandbox).
