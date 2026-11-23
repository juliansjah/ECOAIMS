"""
Validasi adaptor AI -> MPC (item 3.2), backtest pada cuaca NASA tahun uji (bawaan 2024).

Jalankan dari folder root BE:
    python precooling/scripts/validate_adapter_3_2.py            # 36 hari x 4 backend
    python precooling/scripts/validate_adapter_3_2.py --quick    # 3 hari x 2 backend (cek cepat)

Untuk tiap hari uji (lihat backtest_common.pick_test_days):
  1. Ramalan terbit 20:00 hari sebelumnya; data terukur dipotong <= t0 (anti-bocor).
  2. Akurasi masukan planner pada jam 04-16: MAE ramalan AI vs MAE placeholder persistensi 24 jam,
     keduanya terhadap suhu luar aktual.
  3. Dampak ke keputusan: engine dijalankan TANPA blok ai_forecast dan DENGAN blok ai_forecast,
     lalu jadwal masing-masing disimulasikan ulang pada cuaca aktual (kenyamanan jam operasional,
     energi).
Konfigurasi precooling terisolasi (bawaan Permenkes 23-26 °C), tidak membaca output/ maupun DB.
Keluaran: output/precooling/validate_adapter_3_2.json
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ai_forecast.mpc_adapter import (  # noqa: E402
    AdapterConfig,
    actual_temperature,
    build_payload,
    isolated_precooling_config,
    load_measured_weather,
)
from precooling.scripts.backtest_common import (  # noqa: E402
    BACKENDS,
    comfort_under_actual,
    mae,
    pick_test_days,
    summarize,
)


def run(year: int, backends: tuple[str, ...], per_month: int, out: Path, max_days: int | None = None) -> dict:
    from precooling.service import PrecoolingEngineService

    measured = load_measured_weather()
    days = pick_test_days(year, per_month)[:max_days]
    rows = []
    with tempfile.TemporaryDirectory() as tmp, isolated_precooling_config(tmp):
        svc = PrecoolingEngineService(output_dir=tmp)
        for day in days:
            cfg = AdapterConfig()
            p_ai, prov = build_payload(day, cfg, measured, use_ai=True)
            p_no, _ = build_payload(day, cfg, measured, use_ai=False)
            p_act, _ = build_payload(day, cfg, measured, use_ai=False, oracle_weather=True)
            actual = actual_temperature(measured, p_ai)
            ai_temp = {pt.timestamp: pt.outdoor_temp_c for pt in p_ai.ai_forecast.points}
            ai_series = [ai_temp.get(w.timestamp) for w in p_ai.weather]
            pers_series = [w.outdoor_temp_c for w in p_no.weather]
            row = {"day": str(day), "issue_time": prov["issue_time"],
                   "mae_ai_c": mae(ai_series, actual), "mae_persistence_c": mae(pers_series, actual),
                   "n_ai_points": prov["n_ai_temp_points"], "backends": {}}
            for be in backends:
                r_no = svc.run(p_no.model_copy(update={"optimizer_backend": be}))
                r_ai = svc.run(p_ai.model_copy(update={"optimizer_backend": be}))
                c_no = comfort_under_actual(p_act, r_no)
                c_ai = comfort_under_actual(p_act, r_ai)
                row["backends"][be] = {
                    "no_ai": c_no, "with_ai": c_ai,
                    "delta_temp_ok_pct": c_ai["temp_ok_pct"] - c_no["temp_ok_pct"],
                    "delta_energy_kwh": c_ai["energy_kwh"] - c_no["energy_kwh"],
                }
            rows.append(row)
            print(f"{day}  MAE AI {row['mae_ai_c']:.2f} °C | persistensi {row['mae_persistence_c']:.2f} °C")

    ai_better = sum(r["mae_ai_c"] < r["mae_persistence_c"] for r in rows)
    per_backend = {}
    for be in backends:
        per_backend[be] = {
            "abs_delta_energy_kwh": summarize([abs(r["backends"][be]["delta_energy_kwh"]) for r in rows]),
            "abs_delta_temp_ok_pct": summarize([abs(r["backends"][be]["delta_temp_ok_pct"]) for r in rows]),
            "with_ai_temp_ok_pct": summarize([r["backends"][be]["with_ai"]["temp_ok_pct"] for r in rows]),
            "with_ai_rh_ok_pct": summarize([r["backends"][be]["with_ai"]["rh_ok_pct"] for r in rows]),
        }
    result = {
        "item": "3.2",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "setup": {"year": year, "n_days": len(rows), "backends": list(backends), "steps": "04:00-16:00 WIB",
                  "issue": "20:00 hari sebelumnya", "weather_source": "NASA POWER S_2006_2024.csv (dibaca sebagai WIB)",
                  "comfort": "Permenkes 48/2016 23-26 °C, RH 40-60 %, jam operasional 07.30-16.00",
                  "indoor_initial": "28,5 °C / 69 % (placeholder CHA01001, AC mati)",
                  "limitations": ["libur nasional 2024 tidak dikeluarkan",
                                  "parameter bangunan bawaan engine (belum dikalibrasi)",
                                  "model laten belum mereproduksi dehumidifikasi AC (3.20)"]},
        "forecast_accuracy": {"mae_ai_mean_c": summarize([r["mae_ai_c"] for r in rows])["mean"],
                              "mae_persistence_mean_c": summarize([r["mae_persistence_c"] for r in rows])["mean"],
                              "days_ai_better": ai_better, "n_days": len(rows)},
        "decision_impact": per_backend,
        "days": rows,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    fa = result["forecast_accuracy"]
    print(f"\nMAE rata-rata: AI {fa['mae_ai_mean_c']:.2f} °C vs persistensi {fa['mae_persistence_mean_c']:.2f} °C; "
          f"AI lebih baik {ai_better}/{len(rows)} hari")
    for be, s in per_backend.items():
        print(f"  {be:<4} |Δenergi| rata-rata {s['abs_delta_energy_kwh']['mean']:.2f} kWh, "
              f"|Δsuhu-ok| {s['abs_delta_temp_ok_pct']['mean']:.1f} poin %")
    print(f"Disimpan: {out}")
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Validasi adaptor 3.2")
    ap.add_argument("--year", type=int, default=2024)
    ap.add_argument("--quick", action="store_true", help="3 hari x grid,mpc")
    ap.add_argument("--out", default=str(ROOT / "output" / "precooling" / "validate_adapter_3_2.json"))
    a = ap.parse_args(argv)
    if a.quick:
        run(a.year, ("grid", "mpc"), 1, Path(a.out), max_days=3)
    else:
        run(a.year, BACKENDS, 3, Path(a.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
