"""
Verifikasi constraint keamanan MPC/CEM/GA/grid dengan input dari AI (item 3.3).

Jalankan dari folder root BE:
    python precooling/scripts/verify_constraints_3_3.py           # 36 hari x 4 backend x 3 varian = 432 run
    python precooling/scripts/verify_constraints_3_3.py --quick   # 3 hari

Tiga varian masukan per hari dan backend:
    actual_weather  cuaca aktual hari itu di weather[] (pembanding "cuaca diketahui sempurna")
    no_ai           placeholder persistensi 24 jam, tanpa blok ai_forecast
    with_ai         placeholder + blok ai_forecast (operasional yang dirancang di 3.2)

Constraint KERAS diperiksa INDEPENDEN atas jadwal keluaran (backtest_common.hard_constraints):
setpoint suhu dalam batas HVAC (18-28 °C), setpoint RH dalam batas HVAC (40-65 %), daya listrik HVAC
<= kapasitas/COP, dan hasil bukan fallback. Status constraint_check dari engine TIDAK dipakai sebagai
bukti karena _mpc_select mengembalikan ConstraintCheck() kosong (dicatat di keluaran).
Kenyamanan (lunak) = jadwal disimulasikan ulang pada cuaca aktual, jam operasional saja.
Keluaran: output/precooling/verify_constraints_3_3.json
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
    build_payload,
    isolated_precooling_config,
    load_measured_weather,
)
from precooling.scripts.backtest_common import (  # noqa: E402
    BACKENDS,
    comfort_under_actual,
    hard_constraints,
    pick_test_days,
    summarize,
)

VARIANTS = ("actual_weather", "no_ai", "with_ai")


def run(year: int, per_month: int, out: Path, max_days: int | None = None) -> dict:
    from precooling.contracts import PrecoolingEngineInput
    from precooling.service import PrecoolingEngineService

    measured = load_measured_weather()
    days = pick_test_days(year, per_month)[:max_days]
    runs = []
    mpc_empty_check = 0
    with tempfile.TemporaryDirectory() as tmp, isolated_precooling_config(tmp):
        svc = PrecoolingEngineService(output_dir=tmp)
        for day in days:
            cfg = AdapterConfig()
            payloads = {
                "actual_weather": build_payload(day, cfg, measured, use_ai=False, oracle_weather=True)[0],
                "no_ai": build_payload(day, cfg, measured, use_ai=False)[0],
                "with_ai": build_payload(day, cfg, measured, use_ai=True)[0],
            }
            for be in BACKENDS:
                for var in VARIANTS:
                    p = payloads[var].model_copy(update={"optimizer_backend": be})
                    r = svc.run(p)
                    # batas HVAC yang benar-benar dipakai engine (setelah konfigurasi diterapkan)
                    used = PrecoolingEngineInput.model_validate(svc._last_payload[p.zone_id])
                    hc = hard_constraints(used, r)
                    if be == "mpc" and not r.constraint_check.notes:
                        mpc_empty_check += 1
                    comfort = comfort_under_actual(payloads["actual_weather"], r)
                    runs.append({"day": str(day), "backend": be, "variant": var, "status": r.status,
                                 "hard": hc, "comfort_actual": comfort})
            print(f"{day}: {sum(x['hard']['all_pass'] for x in runs if x['day'] == str(day))}/12 lolos constraint keras")

    n_pass = sum(x["hard"]["all_pass"] for x in runs)
    by = {}
    for be in BACKENDS:
        for var in VARIANTS:
            sub = [x for x in runs if x["backend"] == be and x["variant"] == var]
            by[f"{be}/{var}"] = {
                "hard_pass": f"{sum(x['hard']['all_pass'] for x in sub)}/{len(sub)}",
                "temp_ok_pct": summarize([x["comfort_actual"]["temp_ok_pct"] for x in sub]),
                "rh_ok_pct": summarize([x["comfort_actual"]["rh_ok_pct"] for x in sub]),
                "rh_le_65_pct": summarize([x["comfort_actual"]["rh_le_65_pct"] for x in sub]),
            }
    result = {
        "item": "3.3",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "setup": {"year": year, "n_days": len(days), "backends": list(BACKENDS), "variants": list(VARIANTS),
                  "n_runs": len(runs), "comfort": "Permenkes 48/2016 23-26 °C, RH 40-60 %, jam operasional",
                  "indoor_initial": "28,5 °C / 69 % (placeholder, AC mati)"},
        "hard_constraints_pass": f"{n_pass}/{len(runs)}",
        "finding_mpc_constraint_check_empty": (
            f"{mpc_empty_check} dari {len(days) * len(VARIANTS)} run MPC mengembalikan ConstraintCheck() tanpa catatan; "
            "status 'pass' MPC bukan bukti (lihat 3.19)."),
        "summary": by,
        "notes": ["kenyamanan RH bertumpu pada RH awal 69 % dan model laten yang belum mereproduksi "
                  "dehumidifikasi AC; jangan dibaca sebagai masalah target RH (lihat 3.20)"],
        "runs": runs,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"\nConstraint keras lolos: {n_pass}/{len(runs)}")
    for k, v in by.items():
        if k.endswith("/with_ai"):
            print(f"  {k:<14} keras {v['hard_pass']}, suhu 23-26 °C {v['temp_ok_pct']['mean']:.0f} %, "
                  f"RH 40-60 % {v['rh_ok_pct']['mean']:.0f} %, RH<=65 % {v['rh_le_65_pct']['mean']:.0f} %")
    print(f"Disimpan: {out}")
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Verifikasi constraint 3.3")
    ap.add_argument("--year", type=int, default=2024)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "output" / "precooling" / "verify_constraints_3_3.json"))
    a = ap.parse_args(argv)
    run(a.year, 1 if a.quick else 3, Path(a.out), max_days=3 if a.quick else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
