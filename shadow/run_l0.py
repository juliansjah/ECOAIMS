"""
shadow/run_l0.py -- satu perintah: logger + cuaca terukur -> MPC -> keluaran L0 (item 3.8).

Alur tanpa intervensi manual:
  1. hash sha256 berkas logger (syarat replay i) dan baca logger;
  2. laporan kualitas (celah, restart) -> disimpan ke ringkasan;
  3. baca cuaca terukur (format NASA POWER, mpc_adapter.load_measured_weather);
  4. tiap jam kerja t0 dalam rentang: MPC memakai HANYA data <= t0 (kondisi awal ruangan = pembacaan
     logger terakhir <= t0; cuaca luar terukur <= t0 + persistensi 24 jam);
  5. tulis CSV L0 (mode=replay/live, tidak boleh campur) dan ringkasan JSON (kualitas + cek keselamatan).

Tidak ada rekomendasi ke operator dan tidak ada perintah: hanya berkas pembanding.

    python -m shadow.run_l0 --logger CHA01001.XLS --weather S_2025_2026_ekstensi.csv \
        --start 2026-11-02 --end 2026-11-05 --out output/l0/replay_nov2026
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shadow import hashing, indoor_logger as il, l0_dataset as l0  # noqa: E402


def run_l0(logger_path, weather_path, start, end, out_dir, zone="floor2_a", backend="mpc", mode="replay",
           first_hour=4, last_hour=16, holidays=(), max_rate_c_per_h=1.5, service=None,
           calibration: str = "manual") -> dict:
    from ai_forecast.mpc_adapter import NON_WORKING_WEEKDAYS, is_working_step, load_measured_weather

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    sha = hashing.sha256_file(logger_path)
    indoor = il.read_logger(logger_path)
    quality = il.quality_report(indoor)
    weather = load_measured_weather(weather_path)

    if not holidays:
        from ai_forecast.features.calendar_id import holiday_dates_2026
        holidays = tuple(d.date() for d in holiday_dates_2026())
    days = pd.date_range(pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize(), freq="D")
    times = [d + pd.Timedelta(hours=h) for d in days if d.dayofweek not in NON_WORKING_WEEKDAYS and d.date() not in set(holidays)
             for h in range(first_hour, last_hour + 1)]
    if not times:
        raise ValueError("rentang tanggal tidak berisi hari kerja")

    rec = l0.make_mpc_recommender(weather, zone=zone, backend=backend, service=service, holidays=holidays)
    calib_log = []
    if calibration == "auto":
        # Kontrol adaptif: setel ulang parameter termal tiap hari dari data SEBELUM hari itu.
        import precooling.config_service as cs
        from control.auto_calibration import calibrate

        svc_cfg = cs._CONFIG_SERVICE
        parts = []
        for day, day_times in pd.Series(times, index=times).groupby(lambda t: t.normalize()):
            cfg = svc_cfg.get_active(zone)
            res = calibrate(indoor["temp_c"], weather, day, cfg.building.model_dump(),
                            capacity_kw=float(cfg.hvac.cooling_capacity_limit_kw))
            calib_log.append(res.as_dict())
            if res.accepted:
                upd = cfg.model_copy(deep=True)
                upd.building = upd.building.model_copy(update=res.params_new)
                ok, errs = svc_cfg.save(upd, zone)
                if ok:
                    svc_cfg.apply(zone)
            parts.append(l0.build_l0_dataset(list(day_times), indoor, rec, zone=zone, mode=mode, source_sha256=sha))
        ds = pd.concat(parts, ignore_index=True)
        (out / f"calibration_history_{mode}.json").write_text(json.dumps(calib_log, indent=2, default=str),
                                                             encoding="utf-8")
    else:
        ds = l0.build_l0_dataset(times, indoor, rec, zone=zone, mode=mode, source_sha256=sha)
    csv_path = l0.save_l0_dataset(ds, out / f"l0_{mode}.csv", append=False)
    safety = l0.check_safety(ds, max_rate_c_per_h=max_rate_c_per_h)
    n_rec = int(ds["setpoint_rekomendasi"].notna().sum())
    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"), "mode": mode, "zone": zone,
        "backend": backend, "logger_file": Path(logger_path).name, "logger_sha256": sha,
        "weather_file": Path(weather_path).name, "n_steps": len(times), "n_recommendations": n_rec,
        "n_without_recommendation": len(times) - n_rec,
        "logger_gap_pct": quality.get("gap_pct"), "safety": safety, "csv": str(csv_path),
        "calibration": calibration, "calibration_accepted_days": sum(1 for c in calib_log if c["accepted"]),
    }
    (out / f"summary_{mode}.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--logger", required=True)
    ap.add_argument("--weather", required=True, help="CSV format NASA POWER (kolom YEAR,MO,DY,HR,T2M,RH2M,...)")
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--zone", default="floor2_a")
    ap.add_argument("--backend", default="mpc")
    ap.add_argument("--mode", default="replay", choices=l0.MODES)
    ap.add_argument("--max-rate", type=float, default=1.5, help="batas laju setpoint °C/jam (pembimbing: 1,0-1,5)")
    ap.add_argument("--params", default="krke", choices=["krke", "krke_aws", "bawaan"],
                    help="krke = parameter KRKE untuk cuaca NASA; krke_aws = untuk cuaca AWS lokal; bawaan = nilai engine lama")
    ap.add_argument("--calibration", default="manual", choices=["manual", "auto"],
                    help="manual = parameter tetap; auto = kalibrasi ulang otomatis tiap hari dari logger (kontrol adaptif)")
    a = ap.parse_args(argv)
    import tempfile

    import precooling.config_service as cs
    from ai_forecast.mpc_adapter import isolated_precooling_config
    from precooling.service import PrecoolingEngineService

    with tempfile.TemporaryDirectory() as tmp, isolated_precooling_config(tmp):
        if a.params in ("krke", "krke_aws"):
            from precooling.krke_params import apply_krke
            apply_krke(cs._CONFIG_SERVICE, a.zone, weather_source="aws" if a.params == "krke_aws" else "nasa")
        svc = PrecoolingEngineService(output_dir=str(Path(tmp) / "engine"))
        s = run_l0(a.logger, a.weather, a.start, a.end, a.out, a.zone, a.backend, a.mode,
                   max_rate_c_per_h=a.max_rate, service=svc, calibration=a.calibration)
    print(json.dumps({k: s[k] for k in ("n_steps", "n_recommendations", "safety", "csv")}, indent=2, default=str))
    return 0 if s["safety"]["passes"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
