"""
shadow/evaluasi_kpi_mpc.py
==========================
KPI MPC yang lebih lengkap dan uji statistiknya (revisi reviewer Des 2026). Tidak mengubah algoritma MPC.

Langkah
1. Uji L0 lanjutan dijalankan ulang persis seperti run_l0 (mode live, kalibrasi otomatis, ramalan MLP,
   jeda cuaca 1 jam). Setiap panggilan MPC dicatat waktu komputasinya.
2. Pada setiap langkah, rencana 8 jam MPC dan rencana dengan setpoint OB tetap (20, 22, 24, 26 °C)
   disimulasikan dengan model ruang yang sama. Dari setiap rencana dihitung energi (kWh), daya puncak (kW),
   biaya (Rp, tarif payload), dan pelanggaran kenyamanan (K·jam di atas 26 °C pada jam kerja).
   Angka ini adalah PREDIKSI model, bukan penghematan terukur.
3. Laju perubahan setpoint (ramp) dari rekomendasi yang berurutan, tingkat persetujuan operator L1
   (selang Wilson 95 %), dan selisih KPI MPC terhadap rencana OB dengan selang bootstrap per hari
   serta uji peringkat bertanda Wilcoxon.
4. Uji lapangan setpoint 26 °C dibandingkan periode OB dengan rata-rata harian (uji t Welch, Mann-Whitney,
   selang kepercayaan selisih).

    python -m shadow.evaluasi_kpi_mpc --logger <XLS> --weather <nasa_l0_live csv> --ac-log <formulir> ^
        --decisions results\\l1\\decisions.csv --uji26 results\\uji26\\per_hari.csv
Keluaran: results/evaluasi/kpi_mpc.json dan kpi_mpc_langkah.csv
"""
from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from ai_forecast import stats_eval as se

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "evaluasi"
OB_SETPOINTS = (20.0, 22.0, 24.0, 26.0)


def plan_kpi(payload, scen) -> dict:
    from precooling.simulator import _infer_dt_hours, working_hour_mask

    ts = [w.timestamp for w in payload.weather]
    dt = _infer_dt_hours(ts)
    # jendela yang adil untuk kedua rencana: dari langkah sekarang sampai pukul 16.00 hari yang sama
    # (OB mematikan AC sekitar pukul 16.00, sehingga jam sesudahnya tidak dibandingkan)
    win = np.array([t.date() == ts[0].date() and t.hour < 16 for t in ts], bool)
    kw = np.asarray(scen.series.get("hvac_electrical_kw") or [], float)
    grid = np.asarray(scen.series.get("grid_import_kw") or kw, float)
    zt = np.asarray(scen.series.get("zone_temp_c") or [], float)
    win = win[:len(kw)]
    kw, grid = kw * win, grid[:len(win)] * win
    mask = working_hour_mask(payload)
    m = np.ones(len(zt), bool) if mask is None else np.asarray(mask[:len(zt)], bool)
    tariff = payload.energy[0].grid_tariff_rp_per_kwh if payload.energy else 1600.0
    over = np.clip(zt - payload.comfort_temp_max_c, 0, None)
    return {"energi_kwh": float(kw.sum() * dt), "puncak_kw": float(kw.max()) if len(kw) else 0.0,
            "biaya_rp": float(grid.sum() * dt * tariff), "langgar_kjam": float((over * m).sum() * dt)}


class RecordingService:
    """Pembungkus PrecoolingEngineService: mencatat waktu komputasi dan KPI rencana MPC vs setpoint tetap."""

    def __init__(self, svc):
        self.svc, self.rows = svc, []

    def run(self, payload):
        from precooling.simulator import simulate_setpoint_schedule

        t = time.perf_counter()
        r = self.svc.run(payload)
        sec = time.perf_counter() - t
        row = {"t": pd.Timestamp(payload.weather[0].timestamp).tz_localize(None), "detik": sec, "status": r.status}
        opt = r.comparison.get("optimized")
        if opt is not None:
            row.update({f"mpc_{k}": v for k, v in plan_kpi(payload, opt).items()})
            sp = [p.temp_setpoint_c for p in r.schedule.temperature_schedule]
            row["mpc_ramp_dalam_rencana"] = float(np.max(np.abs(np.diff(sp)))) if len(sp) > 1 else 0.0
        n = len(payload.weather)
        for s in OB_SETPOINTS:
            sc = simulate_setpoint_schedule(payload, [s] * n, [payload.comfort_rh_max_pct] * n)
            row.update({f"sp{int(s)}_{k}": v for k, v in plan_kpi(payload, sc).items()})
        self.rows.append(row)
        return r


def run_mpc(a) -> pd.DataFrame:
    import precooling.config_service as cs
    from ai_forecast.mpc_adapter import isolated_precooling_config
    from ai_forecast.nasa_forecaster import NASAForecaster
    from precooling.krke_params import apply_krke
    from precooling.service import PrecoolingEngineService
    from shadow.run_l0 import run_l0

    fc = NASAForecaster(a.weather, model_name="model5_mlp")
    with tempfile.TemporaryDirectory() as tmp, isolated_precooling_config(tmp):
        apply_krke(cs._CONFIG_SERVICE, "floor2_a", weather_source="nasa")
        rec = RecordingService(PrecoolingEngineService(output_dir=str(Path(tmp) / "engine")))
        run_l0(a.logger, a.weather, a.start, a.end, str(Path(tmp) / "l0"), mode="live", service=rec,
               calibration="auto", temp_forecaster=fc, ac_log=a.ac_log, weather_delay_h=1.0)
        l0 = pd.read_csv(Path(tmp) / "l0" / "l0_live.csv", parse_dates=["t"])
    df = pd.DataFrame(rec.rows)
    return l0.merge(df, on="t", how="left")


def compare(df: pd.DataFrame) -> dict:
    """Selisih KPI rencana MPC terhadap rencana setpoint OB pada langkah dengan AC menyala (setpoint OB ada)."""
    d = df[df["setpoint_aktual"].notna() & (df["t"].dt.hour < 16)].copy()
    ob = d["setpoint_aktual"].round().clip(20, 26)
    ob = (2 * np.round(ob / 2)).astype(int)
    out = {"n_langkah": int(len(d)), "n_hari": int(d["t"].dt.normalize().nunique())}
    for k in ("energi_kwh", "puncak_kw", "biaya_rp", "langgar_kjam"):
        obv = np.array([d.iloc[i][f"sp{s}_{k}"] for i, s in enumerate(ob)], float)
        mpc = d[f"mpc_{k}"].to_numpy(float)
        diff = mpc - obv
        lo, hi = se.cluster_bootstrap_ci(diff, d["t"].dt.normalize().to_numpy())
        nz = diff[np.abs(diff) > 1e-9]
        w = stats.wilcoxon(nz).pvalue if len(nz) >= 10 else None
        out[k] = {"mpc_rata": float(mpc.mean()), "ob_rata": float(obv.mean()), "selisih_rata": float(diff.mean()),
                  "selisih_ci95": [lo, hi], "wilcoxon_p": None if w is None else float(w)}
    return out


def ramp_stats(df: pd.DataFrame) -> dict:
    d = df.dropna(subset=["setpoint_rekomendasi"]).sort_values("t")
    steps = []
    for _, g in d.groupby(d["t"].dt.normalize()):
        g = g.set_index("t")["setpoint_rekomendasi"]
        dd = g.diff()[g.index.to_series().diff() == pd.Timedelta(hours=1)]
        steps += list(dd.abs().dropna())
    s = np.asarray(steps, float)
    return {"n": int(len(s)), "rata_c_per_jam": float(s.mean()) if len(s) else 0.0,
            "maks_c_per_jam": float(s.max()) if len(s) else 0.0, "batas_c_per_jam": 1.5,
            "pelanggaran": int((s > 1.5 + 1e-9).sum())}


def acceptance(decisions_csv: str) -> dict:
    d = pd.read_csv(decisions_csv)
    n = len(d)
    out = {"n": n}
    for a_ in ("setujui", "ubah", "tolak"):
        k = int((d["aksi"] == a_).sum())
        out[a_] = {"k": k, "pct": 100 * k / n if n else None, "ci95_pct": [100 * x for x in se.wilson_ci(k, n)]}
    on = d[d["aksi"] != "tolak"]
    k = int((on["aksi"] == "setujui").sum())
    out["setujui_saat_ac_menyala"] = {"k": k, "n": int(len(on)), "pct": 100 * k / len(on) if len(on) else None,
                                      "ci95_pct": [100 * x for x in se.wilson_ci(k, len(on))]}
    return out


def uji26_stats(per_hari_csv: str) -> dict:
    d = pd.read_csv(per_hari_csv, parse_dates=["tanggal"])
    d = d[d["dipakai"]]
    base = d[(d.tanggal >= "2026-11-10") & (d.tanggal <= "2026-11-19")]
    uji = d[(d.tanggal >= "2026-11-30") & (d.tanggal <= "2026-12-06")]
    out = {"hari_ob": [str(x.date()) for x in base.tanggal], "hari_uji": [str(x.date()) for x in uji.tanggal]}
    for k in ("t_ruang", "t_ruang_maks", "lebih_kjam", "nyaman_pct", "rh", "co2"):
        w = se.welch_test(uji[k], base[k])
        out[k] = {"uji_rata": float(uji[k].mean()), "ob_rata": float(base[k].mean()), **w}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--logger", required=True)
    ap.add_argument("--weather", required=True)
    ap.add_argument("--ac-log", required=True)
    ap.add_argument("--decisions", required=True)
    ap.add_argument("--uji26", required=True)
    ap.add_argument("--start", default="2026-11-10")
    ap.add_argument("--end", default="2026-11-19")
    a = ap.parse_args(argv)
    df = run_mpc(a)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "kpi_mpc_langkah.csv", index=False)
    sec = df["detik"].dropna().to_numpy()
    res = {"komputasi_detik": {"n": int(len(sec)), "rata": float(sec.mean()), "median": float(np.median(sec)),
                               "p95": float(np.quantile(sec, 0.95)), "maks": float(sec.max())},
           "ramp_setpoint": ramp_stats(df), "mpc_vs_ob": compare(df), "operator_l1": acceptance(a.decisions),
           "uji26": uji26_stats(a.uji26)}
    (OUT / "kpi_mpc.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
