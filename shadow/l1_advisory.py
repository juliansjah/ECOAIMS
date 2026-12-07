"""
shadow/l1_advisory.py -- tahap L1 dan L2 simulasi (tracker 3.4, 3.6, 3.8, 4.39).

Keputusan pembimbing:
  L0  bayangan murni, rekomendasi hanya dicatat;
  L1  rekomendasi ditampilkan ke operator, operator menyetujui, menolak, atau mengubahnya;
  L2  simulasi: rekomendasi MPC langsung menjadi keputusan otomatis setelah lolos pemeriksaan keselamatan,
      lalu ditampilkan di web. Perintah ke AC nyata tetap DI LUAR lingkup magang (belum ada alat pengendali AC).

Modul ini TIDAK mengirim perintah ke AC. Operator tetap mengatur AC sendiri dengan remote. Yang disimpan
hanya keputusan operator, sebagai bukti jalur override untuk gerbang (c).

Berkas (di folder results/l1/ BE):
  mode.json      mode aktif (L0, L1, atau L2), siapa dan kapan mengubah
  decisions.csv  satu baris per keputusan operator, hanya ditambah (append-only)
  ../l2/auto_<run>.csv  keputusan otomatis L2 simulasi untuk satu run (ditulis ulang setiap dihitung)

Aturan:
  - pindah ke L1 hanya bila gerbang (a), (b), (c) dan audit kebocoran lolos; kembali ke L0 selalu boleh;
  - pindah ke L2 simulasi butuh syarat L1 ditambah jalur override operator yang sudah teruji;
  - keputusan otomatis L2 ditahan bila rekomendasi kosong atau data logger lebih tua dari 1 jam,
    dibatasi ke 18-28 °C, dan perubahannya dibatasi 1,5 °C per jam;
  - keputusan "ubah" wajib setpoint 18-28 °C (batas keras sama dengan MPC);
  - keputusan di mode L0 diberi label "L0-uji" (uji jalur override sebelum L1), di mode L1 berlabel "L1".
"""

from __future__ import annotations

import csv
import json
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

from shadow.l0_dataset import SETPOINT_LIMITS

MODES = ("L0", "L1", "L2")
MODE_NOTE = {"L2": "simulasi, tidak dikirim ke AC"}
MAX_RATE_C_PER_H = 1.5
MAX_OBS_AGE_H = 1.0
AUTO_COLUMNS = ["t", "zone", "setpoint_rekomendasi", "setpoint_otomatis", "status", "setpoint_ob", "ac_status_ob",
                "suhu_ruang_terukur_c", "selisih_dengan_ob_c"]
ACTIONS = ("setujui", "tolak", "ubah")
DECISION_COLUMNS = ["decided_at", "run", "t", "zone", "setpoint_rekomendasi", "aksi", "setpoint_final",
                    "operator", "alasan", "mode"]
GATES_FOR_L1 = ("a", "b", "c", "audit")      # b2 (beban) tidak menghalangi keputusan AC
_NAME_RE = re.compile(r"^[\w .,'\-]{2,60}$", re.UNICODE)


class L1Error(ValueError):
    """Permintaan L1 tidak sah (mode, aksi, setpoint, atau operator)."""


def _l1_dir(results_dir: Path) -> Path:
    d = Path(results_dir) / "l1"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _clean_name(name: str, field: str) -> str:
    name = (name or "").strip()
    if not _NAME_RE.match(name):
        raise L1Error(f"{field} wajib diisi (2-60 huruf/angka)")
    return name


# ---------------------------------------------------------------- mode
def get_mode(results_dir: Path) -> dict:
    p = _l1_dir(results_dir) / "mode.json"
    if not p.exists():
        return {"mode": "L0", "changed_at": None, "by": None, "note": "bawaan"}
    try:
        js = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"mode": "L0", "changed_at": None, "by": None, "note": "mode.json rusak, kembali ke L0"}
    if js.get("mode") not in MODES:
        js["mode"] = "L0"
    return js


def blocking_gates(gates: list[dict]) -> list[str]:
    """Gerbang wajib yang belum lolos untuk naik ke L1."""
    st = {g.get("id"): g.get("status") for g in gates}
    return [g for g in GATES_FOR_L1 if st.get(g) != "lolos"]


def set_mode(mode: str, by: str, results_dir: Path, gates_fn: Callable[[], dict]) -> dict:
    mode = (mode or "").strip().upper()
    if mode not in MODES:
        raise L1Error("mode harus L0, L1, atau L2")
    by = _clean_name(by, "nama yang mengubah mode")
    if mode in ("L1", "L2"):
        block = blocking_gates(gates_fn().get("gates", []))
        if block:
            raise L1Error(f"belum boleh naik ke {mode}, gerbang belum lolos: " + ", ".join(block))
    if mode == "L2" and not override_summary(results_dir)["tested"]:
        raise L1Error("belum boleh naik ke L2, jalur override operator L1 belum teruji")
    js = {"mode": mode, "changed_at": _now(), "by": by}
    if mode in MODE_NOTE:
        js["note"] = MODE_NOTE[mode]
    (_l1_dir(results_dir) / "mode.json").write_text(json.dumps(js, indent=2), encoding="utf-8")
    return js


# ---------------------------------------------------------------- keputusan
def read_decisions(results_dir: Path) -> pd.DataFrame:
    p = _l1_dir(results_dir) / "decisions.csv"
    if not p.exists():
        return pd.DataFrame(columns=DECISION_COLUMNS)
    return pd.read_csv(p, dtype={"run": str, "t": str, "aksi": str, "operator": str, "alasan": str, "mode": str})


def _float(v) -> Optional[float]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def advice(run_csv: Path, results_dir: Path, run: str) -> list[dict]:
    """Rekomendasi pada satu run beserta keputusan terakhir operator (bila ada)."""
    df = pd.read_csv(run_csv)
    dec = read_decisions(results_dir)
    dec = dec[dec["run"] == run].drop_duplicates("t", keep="last").set_index("t") if len(dec) else dec
    out = []
    for _, r in df.iterrows():
        sp = _float(r.get("setpoint_rekomendasi"))
        if sp is None:
            continue
        t = str(pd.Timestamp(r["t"]).isoformat())
        item = {"t": t, "zone": r.get("zone"), "setpoint_rekomendasi": sp,
                "suhu_ruang_terukur_c": _float(r.get("suhu_ruang_terukur_c")),
                "prediksi_suhu_ruang_c": _float(r.get("prediksi_suhu_ruang_c")), "keputusan": None}
        if len(dec) and t in dec.index:
            d = dec.loc[t]
            item["keputusan"] = {"aksi": d["aksi"], "setpoint_final": _float(d["setpoint_final"]),
                                 "operator": d["operator"], "decided_at": d["decided_at"], "mode": d["mode"]}
        out.append(item)
    return out


def decide(run: str, t: str, action: str, operator: str, results_dir: Path, run_csv: Path,
           setpoint: Optional[float] = None, reason: str = "") -> dict:
    """Catat keputusan operator atas satu rekomendasi. Tidak mengirim apa pun ke AC."""
    action = (action or "").strip().lower()
    if action not in ACTIONS:
        raise L1Error("aksi harus setujui, tolak, atau ubah")
    operator = _clean_name(operator, "nama operator")
    reason = (reason or "").strip().replace("\n", " ")[:200]
    try:
        t_norm = pd.Timestamp(t).isoformat()
    except (ValueError, TypeError) as e:
        raise L1Error("waktu rekomendasi tidak valid") from e
    rec = {a["t"]: a for a in advice(run_csv, results_dir, run)}
    if t_norm not in rec:
        raise L1Error("rekomendasi pada waktu itu tidak ada di run ini")
    sp_rec = rec[t_norm]["setpoint_rekomendasi"]
    if action == "setujui":
        final = sp_rec
    elif action == "tolak":
        final = None                       # operator tetap memakai setpoint yang sedang berjalan
        if not reason:
            raise L1Error("alasan wajib diisi saat menolak")
    else:
        final = _float(setpoint)
        lo, hi = SETPOINT_LIMITS
        if final is None or not (lo <= final <= hi):
            raise L1Error(f"setpoint ubahan harus {lo:g}-{hi:g} °C")
        if not reason:
            raise L1Error("alasan wajib diisi saat mengubah")
    mode = get_mode(results_dir)["mode"]
    row = {"decided_at": _now(), "run": run, "t": t_norm, "zone": rec[t_norm]["zone"],
           "setpoint_rekomendasi": sp_rec, "aksi": action, "setpoint_final": final, "operator": operator,
           "alasan": reason, "mode": {"L1": "L1", "L2": "L2-override"}.get(mode, "L0-uji")}
    p = _l1_dir(results_dir) / "decisions.csv"
    new = not p.exists()
    with p.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=DECISION_COLUMNS)
        if new:
            w.writeheader()
        w.writerow(row)
    return row


def override_summary(results_dir: Path) -> dict:
    """Bukti jalur override untuk gerbang (c)."""
    dec = read_decisions(results_dir)
    n = {a: int((dec["aksi"] == a).sum()) for a in ACTIONS} if len(dec) else {a: 0 for a in ACTIONS}
    finals = pd.to_numeric(dec.get("setpoint_final"), errors="coerce").dropna() if len(dec) else pd.Series(dtype=float)
    lo, hi = SETPOINT_LIMITS
    out_of_limit = int(((finals < lo) | (finals > hi)).sum())
    return {"n_total": int(len(dec)), "per_aksi": n, "n_override": n["tolak"] + n["ubah"],
            "final_out_of_limit": out_of_limit,
            "operators": sorted(set(dec["operator"].dropna())) if len(dec) else [],
            "tested": (n["tolak"] + n["ubah"]) > 0 and out_of_limit == 0}


# ---------------------------------------------------------------- L2 simulasi (keputusan otomatis)
def auto_decisions(run_csv: Path, results_dir: Path, run: str, write: bool = True) -> dict:
    """Keputusan otomatis L2 simulasi untuk satu run.

    Setiap jam, rekomendasi MPC dipakai sebagai setpoint akhir bila lolos tiga pemeriksaan:
      1. rekomendasi ada dan data logger tidak lebih tua dari MAX_OBS_AGE_H (bila tidak, setpoint ditahan);
      2. setpoint berada di batas keras 18-28 °C (bila tidak, dipotong ke batas);
      3. perubahan dari keputusan otomatis sebelumnya pada hari yang sama paling besar 1,5 °C per jam.
    Hasilnya hanya ditampilkan dan disimpan. Tidak ada perintah yang dikirim ke AC.
    """
    df = pd.read_csv(run_csv)
    lo, hi = SETPOINT_LIMITS
    rows, prev, prev_t = [], None, None
    for _, r in df.iterrows():
        t = pd.Timestamp(r["t"])
        if prev_t is not None and t.date() != prev_t.date():
            prev, prev_t = None, None                  # hari baru, mulai lagi dari rekomendasi
        sp = _float(r.get("setpoint_rekomendasi"))
        last_obs = r.get("last_obs_time")
        age_h = None
        if isinstance(last_obs, str) and last_obs:
            try:
                age_h = (t - pd.Timestamp(last_obs)).total_seconds() / 3600.0
            except (ValueError, TypeError):
                age_h = None
        if sp is None or (age_h is not None and age_h > MAX_OBS_AGE_H):
            final, status = prev, ("ditahan: rekomendasi kosong" if sp is None else
                                   f"ditahan: data logger {age_h:.1f} jam")
        else:
            final, status = min(max(sp, lo), hi), "dipakai"
            if final != sp:
                status = "dipotong ke batas 18-28 °C"
            if prev is not None:
                h = max((t - prev_t).total_seconds() / 3600.0, 1e-9)
                step = MAX_RATE_C_PER_H * h
                if abs(final - prev) > step + 1e-9:
                    final = prev + step if final > prev else prev - step
                    status = "dibatasi laju 1,5 °C per jam"
        ob = _float(r.get("setpoint_aktual"))
        rows.append({"t": t.isoformat(), "zone": r.get("zone"), "setpoint_rekomendasi": sp,
                     "setpoint_otomatis": None if final is None else round(final, 2), "status": status,
                     "setpoint_ob": ob, "ac_status_ob": r.get("ac_status") if isinstance(r.get("ac_status"), str) else None,
                     "suhu_ruang_terukur_c": _float(r.get("suhu_ruang_terukur_c")),
                     "selisih_dengan_ob_c": None if (final is None or ob is None) else round(final - ob, 2)})
        if final is not None:
            prev, prev_t = final, t
    out = pd.DataFrame(rows, columns=AUTO_COLUMNS)
    finals = pd.to_numeric(out["setpoint_otomatis"], errors="coerce")
    ob = pd.to_numeric(out["setpoint_ob"], errors="coerce")
    both = finals.notna() & ob.notna()
    summary = {
        "run": run, "n": int(len(out)),
        "n_dipakai": int((out["status"] == "dipakai").sum()),
        "n_dibatasi_laju": int(out["status"].str.startswith("dibatasi").sum()),
        "n_dipotong": int(out["status"].str.startswith("dipotong").sum()),
        "n_ditahan": int(out["status"].str.startswith("ditahan").sum()),
        "out_of_limit": int(((finals < lo) | (finals > hi)).sum()),
        "setpoint_otomatis_rata_c": None if finals.dropna().empty else round(float(finals.mean()), 2),
        "setpoint_ob_rata_c": None if ob[both].empty else round(float(ob[both].mean()), 2),
        "n_dibanding_ob": int(both.sum()),
        "n_beda_dengan_ob": int((both & ((finals - ob).abs() >= 0.5)).sum()),
        "dikirim_ke_ac": False,
    }
    if write:
        d = Path(results_dir) / "l2"
        d.mkdir(parents=True, exist_ok=True)
        out.to_csv(d / f"auto_{run}.csv", index=False)
    items = [{k: (None if (isinstance(v, float) and v != v) else v) for k, v in rec.items()}
             for rec in out.to_dict("records")]
    return {"summary": summary, "items": items,
            "note": "L2 simulasi: keputusan otomatis hanya ditampilkan, tidak ada perintah yang dikirim ke AC"}
