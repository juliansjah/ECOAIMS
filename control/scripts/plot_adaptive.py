"""
Gambar untuk laporan tugas tambahan Kontrol Adaptif.

    python -m control.scripts.plot_adaptive

Membaca results/adaptive_l2 dan results/adaptive_logger, menyimpan PNG ke results/adaptive_l2/fig.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as md
import matplotlib.pyplot as plt
import matplotlib.ticker as mt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyBboxPatch

R = Path("results/adaptive_l2"); RL = Path("results/adaptive_logger"); O = R / "fig"
O.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"], "font.size": 10, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.3, "savefig.dpi": 220})
C1, C2, C3, C4, CG = "#1f4e79", "#c55a11", "#548235", "#7030a0", "#7f7f7f"
BLN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
koma = mt.FuncFormatter(lambda v, p: f"{v:g}".replace(".", ","))


def tgl(fmt="%d %b"):
    return mt.FuncFormatter(lambda x, p: md.num2date(x).strftime(fmt.replace("%b", BLN[md.num2date(x).month - 1])))


CHANGE = pd.Timestamp("2026-10-26")

# 1 skema kontrol adaptif tidak langsung
fig, ax = plt.subplots(figsize=(7.6, 3.6)); ax.axis("off"); ax.set_xlim(0, 15.2); ax.set_ylim(0, 7.2); ax.grid(False)
def box(x, y, w, h, t, fc, ec):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.15", fc=fc, ec=ec, lw=1.3))
    ax.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=9, linespacing=1.25)
def path(pts, c, ls="-", lab=None, lp=None):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    ax.plot(xs[:-1], ys[:-1], color=c, lw=1.5, ls=ls)
    ax.annotate("", xy=pts[-1], xytext=pts[-2], arrowprops=dict(arrowstyle="-|>,head_length=0.5,head_width=0.25", color=c, lw=1.5, shrinkA=0, shrinkB=0))
    if lab: ax.text(lp[0], lp[1], lab, fontsize=8.2, color=c, ha="center")
box(0.3, 3.2, 3.0, 1.6, "MPC\n(certainty equivalence,\nhorison 8 jam)", "#fdf2e9", C2)
box(5.2, 3.2, 3.2, 1.6, "AC split\n(pengendali P bawaan,\nK = 1,6 kW/K)", "#eaf2fb", C1)
box(10.3, 3.2, 3.2, 1.6, "Ruang KRKE\n(plant dua simpul)", "#eafaf1", C3)
box(5.2, 0.3, 3.2, 1.6, "Estimator RLS\n(faktor lupa λ, batas jejak P,\nproyeksi kestabilan)", "#f5eef8", C4)
box(10.3, 5.7, 3.2, 1.2, "Gangguan\n(suhu luar, beban panas)", "#f4f6f7", CG)
path([(3.3, 4.0), (5.2, 4.0)], C2, lab="setpoint", lp=(4.25, 4.15))
path([(8.4, 4.0), (10.3, 4.0)], C1, lab="daya Q", lp=(9.35, 4.15))
path([(11.9, 5.7), (11.9, 4.8)], CG)
path([(13.5, 4.0), (14.6, 4.0), (14.6, 1.1), (8.4, 1.1)], C3, lab="suhu ruang T", lp=(11.6, 1.25))
path([(6.8, 3.2), (6.8, 1.9)], C1, ls="--", lab="Q terukur", lp=(7.45, 2.5))
path([(5.2, 1.1), (1.8, 1.1), (1.8, 3.2)], C4, lab="parameter θ̂(k)", lp=(3.4, 1.25))
ax.text(1.8, 6.6, "Lapisan adaptasi (setiap 15 menit)", fontsize=8.5, color=C4)
ax.text(1.8, 6.15, "Lapisan kendali (setiap 1 jam)", fontsize=8.5, color=C2)
fig.tight_layout(); fig.savefig(O / "ka_skema.png", bbox_inches="tight"); plt.close()

# 2 estimasi pada data logger nyata
s = json.loads((RL / "summary.json").read_text())
r = pd.read_csv(RL / "rls_logger.csv", parse_dates=["t"]).set_index("t")
cut = pd.Timestamp(s["ls"]["akhir_latih"])
fig, axs = plt.subplots(2, 1, figsize=(8, 5), sharex=True)
axs[0].plot(r.index, r.t_bebas_c, color=C2, lw=1.1, label="RLS, suhu kesetimbangan AC mati")
axs[0].plot(r.index, r.t_ac_c, color=C1, lw=1.1, label="RLS, suhu kesetimbangan AC menyala")
axs[0].axhline(s["ls"]["t_bebas_c"], color=C2, ls="--", lw=0.9, label="LS 14 hari, AC mati")
axs[0].axhline(s["ls"]["t_ac_c"], color=C1, ls="--", lw=0.9, label="LS 14 hari, AC menyala")
axs[0].axvline(cut, color="k", lw=0.8); axs[0].text(cut, 29.15, " RLS mulai memperbarui", fontsize=8)
axs[0].set_ylim(23.8, 29.5); axs[0].set_ylabel("Suhu (°C)"); axs[0].legend(fontsize=7.5, ncol=2, loc="lower left")
v = r[r.index > cut]
dly = v[["e_ls", "e_rls"]].pow(2).resample("D").mean().pow(0.5).dropna()
w = pd.Timedelta(hours=8)
axs[1].bar(dly.index - w / 2, dly.e_ls, width=w, color=CG, label="LS (parameter tetap)")
axs[1].bar(dly.index + w / 2, dly.e_rls, width=w, color=C4, label="RLS (λ = 0,995)")
axs[1].set_ylabel("RMSE harian satu\nlangkah (K)"); axs[1].legend(fontsize=8, loc="upper right")
for ax in axs: ax.yaxis.set_major_formatter(koma)
axs[1].xaxis.set_major_formatter(tgl())
fig.tight_layout(); fig.savefig(O / "ka_logger.png"); plt.close()

# 3 konvergensi RLS (lambda = 1, mulai dari nol) pada data identifikasi
c = pd.read_csv(R / "rls_identifikasi.csv"); smj = json.loads((R / "summary.json").read_text())
fig, axs = plt.subplots(1, 2, figsize=(8.2, 2.9))
axs[0].plot(c.langkah * 0.25, c.dc_q, color=C4, lw=1.1, label="RLS")
axs[0].axhline(smj["dc_batch"]["q"], color=C2, ls="--", lw=0.9, label="LS seluruh data")
axs[0].set_ylim(-4, 1); axs[0].set_ylabel("Bati DC Q (K/kW)"); axs[0].legend(fontsize=8)
axs[1].plot(c.langkah * 0.25, c.abs_z_maks, color=C4, lw=1.1)
axs[1].axhline(max(smj["poles_batch"]), color=C2, ls="--", lw=0.9); axs[1].set_ylim(0.8, 1.05)
axs[1].set_ylabel("|z| terbesar")
for ax in axs: ax.set_xlabel("Waktu identifikasi (jam)"); ax.yaxis.set_major_formatter(koma)
fig.tight_layout(); fig.savefig(O / "ka_konvergensi.png"); plt.close()

# 4 validasi model
val = pd.read_csv(R / "validasi.csv", parse_dates=["t"]).set_index("t")
acf = pd.read_csv(R / "validasi_acf.csv"); sm = json.loads((R / "summary.json").read_text())
fig, axs = plt.subplots(1, 2, figsize=(8.4, 3.0), gridspec_kw=dict(width_ratios=[2.2, 1]))
axs[0].plot(val.index, val.t_meas, color="k", lw=0.8, label="Terukur (plant + derau)")
axs[0].plot(val.index, val.sim, color=C2, lw=1.0, label="Simulasi bebas ARX(2,2)")
axs[0].set_ylabel("Suhu ruang (°C)"); axs[0].legend(fontsize=7.5, loc="upper right"); axs[0].xaxis.set_major_formatter(tgl())
axs[0].yaxis.set_major_formatter(koma)
b = sm["validasi"]["acf_bound"]
axs[1].bar(acf.lag * 0.25, acf.acf, width=0.18, color=C1)
axs[1].axhline(b, color=C2, ls="--", lw=0.9); axs[1].axhline(-b, color=C2, ls="--", lw=0.9)
axs[1].set_xlabel("Lag (jam)"); axs[1].set_ylabel("Autokorelasi residual"); axs[1].yaxis.set_major_formatter(koma)
axs[1].xaxis.set_major_formatter(koma)
fig.tight_layout(); fig.savefig(O / "ka_validasi.png"); plt.close()

# 5 loop tertutup
ts = {k: pd.read_csv(R / f"timeseries_{k}.csv", parse_dates=["t"]).set_index("t") for k in ("tetap", "adaptif", "oracle")}
a0, a1 = pd.Timestamp("2026-10-21"), pd.Timestamp("2026-10-30")
fig, axs = plt.subplots(2, 1, figsize=(8, 4.8), sharex=True, gridspec_kw=dict(height_ratios=[1.6, 1]))
sty = {"tetap": (CG, "MPC parameter tetap"), "adaptif": (C4, "MPC adaptif (RLS)"), "oracle": (C3, "MPC oracle")}
for k, (col, lab) in sty.items():
    d = ts[k].loc[a0:a1]
    T = d.t_true.where(d.occ)
    axs[0].plot(d.index, T, color=col, lw=1.2 if k != "oracle" else 0.9, ls="-" if k != "oracle" else ":", label=lab)
    sp = d.sp.where(d.ac)
    axs[1].step(d.index, sp, where="post", color=col, lw=1.1 if k != "oracle" else 0.9, ls="-" if k != "oracle" else ":")
axs[0].axhspan(23, 26, color="#ffd966", alpha=.25)
for ax in axs: ax.axvline(CHANGE, color="k", lw=0.8)
axs[0].text(CHANGE, 26.75, "  beban panas 1,5× dan efektivitas AC 0,7", fontsize=8)
axs[0].set_ylim(23.5, 27.0); axs[0].set_ylabel("Suhu ruang jam kerja (°C)"); axs[0].legend(fontsize=8, loc="lower left", ncol=3)
axs[1].set_ylabel("Setpoint (°C)"); axs[1].xaxis.set_major_formatter(tgl())
for ax in axs: ax.yaxis.set_major_formatter(koma)
fig.tight_layout(); fig.savefig(O / "ka_loop.png"); plt.close()

# 6 parameter
dc = pd.read_csv(R / "dc_adaptif.csv", parse_dates=["t"]).set_index("t")
th = pd.read_csv(R / "theta_adaptif.csv", parse_dates=["t"]).set_index("t")
fig, axs = plt.subplots(3, 1, figsize=(8, 5.6), sharex=True)
axs[0].plot(dc.index, dc.q, color=C1, lw=1.1); axs[0].set_ylabel("Bati DC Q\n(K/kW)")
axs[1].plot(dc.index, dc.g, color=C2, lw=1.1); axs[1].set_ylabel("Bati DC G\n(K/kW)")
axs[2].plot(th.index, th[["abs_z1", "abs_z2"]].max(axis=1), color=C4, lw=1.1); axs[2].axhline(1, color="k", ls="--", lw=0.8)
axs[2].set_ylabel("|z| terbesar"); axs[2].set_ylim(0.85, 1.01)
for ax in axs: ax.axvline(CHANGE, color="k", lw=0.8); ax.yaxis.set_major_formatter(koma)
axs[2].xaxis.set_major_formatter(tgl())
fig.tight_layout(); fig.savefig(O / "ka_parameter.png"); plt.close()

# 7 MRAC
mp = pd.read_csv(R / "mrac_p.csv", parse_dates=["t"]).set_index("t"); mm = pd.read_csv(R / "mrac_mrac.csv", parse_dates=["t"]).set_index("t")
b0, b1 = pd.Timestamp("2026-10-22"), pd.Timestamp("2026-10-29")
fig, axs = plt.subplots(2, 1, figsize=(8, 4.4), sharex=True, gridspec_kw=dict(height_ratios=[1.5, 1]))
axs[0].plot(mp.loc[b0:b1].index, mp.loc[b0:b1].t_true.where(mp.loc[b0:b1].occ), color=CG, lw=1.2, label="Pengendali P bawaan")
axs[0].plot(mm.loc[b0:b1].index, mm.loc[b0:b1].t_true.where(mm.loc[b0:b1].occ), color=C4, lw=1.2, label="MRAC")
axs[0].axhline(24, color="k", ls="--", lw=0.8, label="Setpoint 24 °C"); axs[0].set_ylabel("Suhu ruang jam kerja (°C)")
axs[0].legend(fontsize=8, loc="upper left", ncol=3); axs[0].set_ylim(23.5, 27.5)
x = mm.loc[b0:b1]
axs[1].plot(x.index, x.th_r, color=C1, lw=1, label="θ_r"); axs[1].plot(x.index, x.th_y, color=C2, lw=1, label="θ_y")
axs[1].plot(x.index, x.th_d, color=C3, lw=1, label="θ_d"); axs[1].set_ylabel("Parameter MRAC"); axs[1].legend(fontsize=8, ncol=3, loc="upper left")
for ax in axs: ax.axvline(CHANGE, color="k", lw=0.8); ax.yaxis.set_major_formatter(koma)
axs[1].xaxis.set_major_formatter(tgl())
fig.tight_layout(); fig.savefig(O / "ka_mrac.png"); plt.close()
print("ok", sorted(p.name for p in O.glob("*.png")))
