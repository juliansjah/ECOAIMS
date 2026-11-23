"""
Uji sensitivitas item 3.1: field input mana yang benar-benar mengubah keputusan grid/MPC/CEM/GA.

Jalankan dari folder BE:
    python precooling/scripts/sensitivity_input_3_1.py
(jangan pakai `python -m`: paket precooling langsung mengimpor api/redis/DB sebelum skrip sempat
memasang tiruan; lewat path file, DB/redis tidak diperlukan.)

Memakai cuaca NASA aktual (ai_forecast/data/S_2006_2024.csv) satu hari, kondisi awal ruangan dari logger,
lalu menggeser satu input per skenario dan membandingkan dua batas kenyamanan (default kode vs SNI).
Hasil: output/precooling/sensitivity_3_1.json + tabel ringkas di terminal. Tidak menulis ke DB:
konfigurasi aktif diganti di memori saja.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import types

sys.path.insert(0, os.getcwd())


def _stub_api_db_if_unavailable() -> None:
    """config_store mengimpor api.database/api.models (perlu DB). Bila tidak bisa, pakai tiruan kecil."""
    try:
        import api.database  # noqa: F401
        import api.models  # noqa: F401
        return
    except Exception:  # noqa: BLE001
        pass
    api = types.ModuleType("api"); api.__path__ = []
    db = types.ModuleType("api.database")

    class _NoDB:
        def __enter__(self):
            raise RuntimeError("no db")

        def __exit__(self, *a):
            return False

    db.SessionLocal = lambda: _NoDB()
    models = types.ModuleType("api.models")
    models.AppConfig = type("AppConfig", (), {"key": None})
    sys.modules.update({"api": api, "api.database": db, "api.models": models})


COMFORTS = {"default_21-25": (21.0, 25.0, 40.0, 60.0), "SNI_25-27": (25.0, 27.0, 50.0, 60.0)}
CASES = {"base": {}, "outdoor_+3C": {"dT": 3.0}, "outdoor_RH_+10": {"dRH": 10.0},
         "indoor_start_26C": {"zone_t": 26.0, "zone_rh": 49.0}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2024-10-15", help="hari cuaca NASA yang dipakai (YYYY-MM-DD)")
    ap.add_argument("--zone-temp", type=float, default=28.5, help="suhu awal ruangan (C), mis. logger CHA01001")
    ap.add_argument("--zone-rh", type=float, default=69.0, help="RH awal ruangan (%%)")
    ap.add_argument("--out", default="output/precooling/sensitivity_3_1.json")
    a = ap.parse_args(argv)

    _stub_api_db_if_unavailable()
    import pandas as pd

    from precooling import config_service as cs
    from precooling.contracts import PrecoolingEngineInput
    from precooling.service import get_precooling_service

    y, m, d = (int(x) for x in a.date.split("-"))
    nasa = pd.read_csv("ai_forecast/data/S_2006_2024.csv", usecols=["YEAR", "MO", "DY", "HR", "T2M", "RH2M"])
    day = nasa[(nasa.YEAR == y) & (nasa.MO == m) & (nasa.DY == d) & (nasa.HR.between(4, 16))]
    hours = [int(h) for h in day.HR]
    T = [float(x) for x in day.T2M]
    RH = [min(100.0, float(x)) for x in day.RH2M]

    def payload(backend, dT=0.0, dRH=0.0, zone_t=a.zone_temp, zone_rh=a.zone_rh):
        ts = [f"{a.date}T{h:02d}:00:00+07:00" for h in hours]  # engine butuh timestamp ber-zona waktu
        work = [8 <= h < 16 for h in hours]
        return {
            "zone_id": "floor1_a", "scenario": "optimized", "optimizer_backend": backend,
            "weather": [{"timestamp": t, "outdoor_temp_c": v + dT, "outdoor_rh_pct": min(100.0, r + dRH)}
                        for t, v, r in zip(ts, T, RH)],
            "indoor": [{"timestamp": ts[0], "zone_temp_c": zone_t, "zone_rh_pct": zone_rh}],
            "occupancy": [{"timestamp": t, "occupancy_level": 1.0 if w else 0.0, "working_hour": w}
                          for t, w in zip(ts, work)],
            "energy": [{"timestamp": t, "pv_forecast_kw": 0.0, "wt_forecast_kw": 0.0, "battery_soc": 0.6} for t in ts],
        }

    def set_comfort(tmin, tmax, rhmin, rhmax):
        s = cs.default_settings()
        s.comfort.minimum_indoor_temperature_c = tmin
        s.comfort.maximum_indoor_temperature_c = tmax
        s.comfort.minimum_rh_pct = rhmin
        s.comfort.maximum_rh_pct = rhmax
        cs.get_precooling_config_service().get_active = lambda zone_id=None: s

    def summarize(res, c):
        sp = [p.temp_setpoint_c for p in res.schedule.temperature_schedule]
        opt = res.comparison.get("optimized") or next(iter(res.comparison.values()), None)
        ser = opt.series if opt else {}
        zt, zr, hv = ser.get("zone_temp_c", []), ser.get("zone_rh_pct", []), ser.get("hvac_electrical_kw", [])
        occ = [i for i, h in enumerate(hours) if 8 <= h < 16 and i < len(zt)]
        return {"status": res.status, "setpoint_min": round(min(sp), 2) if sp else None,
                "setpoint_by_hour": [round(x, 1) for x in sp],
                "energy_kwh": round(sum(hv), 2), "peak_kw": round(max(hv), 2) if hv else None,
                "comfort_pct_all_hours": round(res.kpi.comfort_compliance_pct, 1),
                "work_hours_temp_ok": f"{sum(c[0] <= zt[i] <= c[1] for i in occ)}/{len(occ)}",
                "work_hours_rh_ok": f"{sum(c[2] <= zr[i] <= c[3] for i in occ)}/{len(occ)}",
                "zone_temp_08": round(zt[hours.index(8)], 2) if zt and 8 in hours else None,
                "fallback": res.explainability.fallback_used}

    svc = get_precooling_service()
    out = {"date": a.date, "hours": hours, "outdoor_temp": T, "outdoor_rh": RH,
           "indoor_start": [a.zone_temp, a.zone_rh], "runs": {}}
    for cname, c in COMFORTS.items():
        set_comfort(*c)
        for backend in ("grid", "mpc", "cem", "ga"):
            for name, kw in CASES.items():
                key = f"{cname}|{backend}|{name}"
                try:
                    out["runs"][key] = summarize(svc.run(PrecoolingEngineInput.model_validate(payload(backend, **kw))), c)
                except Exception as e:  # noqa: BLE001
                    out["runs"][key] = {"error": repr(e)[:200]}
                r = out["runs"][key]
                print(key.ljust(38), r if "error" in r else
                      {k: r[k] for k in ("status", "setpoint_min", "energy_kwh", "peak_kw",
                                         "comfort_pct_all_hours", "work_hours_temp_ok", "work_hours_rh_ok")})
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(out, f, indent=1, default=str)
    print("Tersimpan:", a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
