"""
Kontrol adaptif tidak langsung (self-tuning) untuk rekomendasi setpoint ruang KRKE (tugas tambahan Kontrol Adaptif).

Struktur (seperti self-tuning regulator, STR):
  1. Model parametrik ARX(2,2) suhu udara ruang, langkah dt = 15 menit:
        T[k+1] = a1 T[k] + a2 T[k-1] + b10 Q[k] + b11 Q[k-1] + b20 To[k] + b21 To[k-1]
                 + b30 G[k] + b31 G[k-1] + c
     Q = daya pendinginan AC (kW, dianggap terukur oleh submeter), To = suhu luar, G = beban panas nominal (kW).
     Orde 2 dipilih karena model fisik dua simpul (udara + massa) menghasilkan fungsi alih orde 2 untuk setiap masukan.
  2. Estimasi parameter:
        - nonrekursif: kuadrat terkecil (batch) pada data identifikasi -> model tetap,
        - rekursif   : RLS dengan faktor lupa lambda, batas jejak kovarians, dan proyeksi kestabilan
                       (pembaruan ditolak bila pole model keluar dari lingkaran satuan).
  3. Desain pengendali dengan prinsip certainty equivalence: MPC memakai parameter terbaru untuk memilih setpoint
     tiap jam (horison 8 jam, batas 18-28 °C, laju 1,5 °C/jam).

Simulasi L2 (tanpa perintah ke AC nyata): plant = model dua simpul KRKE dengan AC berpengendali proporsional
(K = 1,6 kW/K, kapasitas 16 kW). Parameter plant dapat diubah di tengah simulasi untuk menguji adaptasi.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

DT_H = 0.25
N_THETA = 9
THETA_NAMES = ("a1", "a2", "bq0", "bq1", "bo0", "bo1", "bg0", "bg1", "c")


# --------------------------------------------------------------------------- model parametrik
def regressor(y0: float, y1: float, q0: float, q1: float, o0: float, o1: float, g0: float, g1: float) -> np.ndarray:
    """phi(k) untuk memprediksi T[k+1]; indeks 0 = waktu k, 1 = waktu k-1."""
    return np.array([y0, y1, q0, q1, o0, o1, g0, g1, 1.0])


def build_regression(T: np.ndarray, Q: np.ndarray, To: np.ndarray, G: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Susun regresi dari data rekaman per langkah i.

    Konvensi rekaman (sama dengan logger dan simulasi): T[i] = suhu di AKHIR langkah i, sedangkan Q[i], To[i], G[i]
    berlaku SELAMA langkah i (diukur di awal langkah). Dengan T_k = suhu di awal langkah k, maka T_k = T[k-1], sehingga
    target T_(k+1) = T[k] dipasangkan dengan T_k = T[k-1], T_(k-1) = T[k-2], Q_k = Q[k], Q_(k-1) = Q[k-1], dst.
    Konvensi ini sama dengan yang dipakai predict_arx dan pembaruan RLS di loop tertutup.
    """
    Phi = np.column_stack([T[1:-1], T[:-2], Q[2:], Q[1:-1], To[2:], To[1:-1], G[2:], G[1:-1], np.ones(len(T) - 2)])
    return Phi, T[2:]


def poles(theta: np.ndarray) -> np.ndarray:
    return np.roots([1.0, -theta[0], -theta[1]])


def is_stable(theta: np.ndarray, margin: float = 0.9999) -> bool:
    return bool(np.all(np.abs(poles(theta)) < margin))


def dc_gains(theta: np.ndarray) -> dict:
    den = 1.0 - theta[0] - theta[1]
    if abs(den) < 1e-9:
        return {"q": float("nan"), "to": float("nan"), "g": float("nan")}
    return {"q": float((theta[2] + theta[3]) / den), "to": float((theta[4] + theta[5]) / den),
            "g": float((theta[6] + theta[7]) / den)}


def batch_ls(T, Q, To, G, ridge: float = 1e-8) -> np.ndarray:
    """Estimasi nonrekursif (kuadrat terkecil) dengan regularisasi kecil agar matriks tidak singular."""
    Phi, Y = build_regression(np.asarray(T), np.asarray(Q), np.asarray(To), np.asarray(G))
    A = Phi.T @ Phi + ridge * np.eye(N_THETA)
    return np.linalg.solve(A, Phi.T @ Y)


@dataclass
class RLS:
    """RLS dengan faktor lupa. Pengaman: jejak P dibatasi (anti wind-up) dan proyeksi kestabilan."""
    theta: np.ndarray
    lam: float = 0.99
    p0: float = 1e-2
    trace_max: float = 1e3
    project: bool = True         # proyeksi kestabilan (untuk adaptasi daring dari tebakan awal yang baik)
    P: np.ndarray = field(default=None)
    n_update: int = 0
    n_reject: int = 0

    def __post_init__(self):
        self.theta = np.asarray(self.theta, dtype=float).copy()
        if self.P is None:
            self.P = np.eye(N_THETA) * self.p0

    def update(self, phi: np.ndarray, y: float, lam: float | None = None) -> float:
        """Satu langkah RLS. `lam` dapat diberikan per langkah (faktor lupa bersyarat)."""
        lam = self.lam if lam is None else lam
        e = float(y - phi @ self.theta)             # galat prediksi a priori
        if not np.isfinite(e):
            return float("nan")
        Pphi = self.P @ phi
        k = Pphi / (lam + phi @ Pphi)
        theta_new = self.theta + k * e
        P_new = (self.P - np.outer(k, Pphi)) / lam
        P_new = 0.5 * (P_new + P_new.T)
        tr = np.trace(P_new)
        if tr > self.trace_max:                      # batasi jejak: kovarians tidak meledak saat eksitasi kurang
            P_new *= self.trace_max / tr
        if not self.project or is_stable(theta_new):
            self.theta = theta_new
            self.n_update += 1
        else:                                         # proyeksi: tolak parameter yang membuat model tidak stabil
            self.n_reject += 1
        self.P = P_new
        return e


# --------------------------------------------------------------------------- plant (simulasi L2)
@dataclass
class Plant:
    tau_a: float = 2.4
    r_am: float = 1.2
    c_m: float = 20.8
    r_mo: float = 5.24
    f: float = 0.49
    k_ac: float = 1.6
    cap_kw: float = 16.0
    eta: float = 1.0          # efektivitas pendinginan (1 = normal, <1 = filter kotor/unit berkurang)
    gain_mult: float = 1.0    # pengali beban panas nyata terhadap beban nominal
    ta: float = 27.5
    tm: float = 27.5
    n_sub: int = 5

    @property
    def c_a(self) -> float:
        return self.tau_a / self.r_am

    def step(self, sp: float, ac_on: bool, t_out: float, g_nom: float) -> tuple[float, float]:
        """Satu langkah DT_H. Kembalikan (Q rata-rata terukur kW, suhu udara akhir)."""
        h = DT_H / self.n_sub
        q_sum = 0.0
        g = self.gain_mult * g_nom
        for _ in range(self.n_sub):
            q = min(self.cap_kw, max(0.0, self.k_ac * (self.ta - sp))) if ac_on else 0.0
            ta_n = self.ta + h / self.c_a * ((self.tm - self.ta) / self.r_am + self.f * g - self.eta * q)
            self.tm = self.tm + h / self.c_m * ((self.ta - self.tm) / self.r_am + (t_out - self.tm) / self.r_mo
                                                + (1 - self.f) * g)
            self.ta = ta_n
            q_sum += q
        return q_sum / self.n_sub, self.ta

    def true_dc_gain_q(self) -> float:
        return -self.eta * (self.r_am + self.r_mo)


def ac_law(T: float, sp: float, on: bool, k_ac: float = 1.6, cap: float = 16.0) -> float:
    return min(cap, max(0.0, k_ac * (T - sp))) if on else 0.0


# --------------------------------------------------------------------------- MPC
@dataclass
class MPCConfig:
    horizon_steps: int = 32           # 8 jam
    sp_grid: tuple = tuple(np.arange(20.0, 27.01, 0.5))
    sp_min: float = 18.0
    sp_max: float = 28.0
    rate_c_per_h: float = 1.5
    comfort_lo: float = 23.0
    comfort_hi: float = 26.0
    w_energy: float = 1.0             # per kWh listrik
    w_comfort: float = 30.0           # per K.jam di luar rentang nyaman saat jam kerja
    w_move: float = 1.0               # per °C perubahan setpoint antarkeputusan (penekan gerak)
    cop: float = 3.0


def predict_arx(theta, y0, y1, q1, o_hist, g_hist, sp, on_mask, cfg_k_ac=1.6, cap=16.0):
    """Prediksi T sepanjang horison dengan model ARX dan hukum AC. o_hist/g_hist: array [k-1, k, k+1, ...]."""
    n = len(on_mask)
    T = np.empty(n + 1)
    Qs = np.empty(n)
    T[0] = y0
    yp, ypp, qp = y0, y1, q1
    for i in range(n):
        q = ac_law(yp, sp, bool(on_mask[i]), cfg_k_ac, cap)
        phi = regressor(yp, ypp, q, qp, o_hist[i + 1], o_hist[i], g_hist[i + 1], g_hist[i])
        y_next = float(phi @ theta)
        Qs[i] = q
        T[i + 1] = y_next
        ypp, yp, qp = yp, y_next, q
    return T[1:], Qs


def mpc_choose(predict_fn, prev_sp: float, occ_mask: np.ndarray, cfg: MPCConfig) -> tuple[float, dict]:
    lo = max(cfg.sp_min, prev_sp - cfg.rate_c_per_h)
    hi = min(cfg.sp_max, prev_sp + cfg.rate_c_per_h)
    opts = [s for s in cfg.sp_grid if lo - 1e-9 <= s <= hi + 1e-9] or [float(np.clip(prev_sp, cfg.sp_min, cfg.sp_max))]
    best, best_cost, best_pred = None, math.inf, None
    for s in opts:
        T, Q = predict_fn(s)
        energy = float(np.sum(Q) * DT_H / cfg.cop)
        viol = np.maximum(0.0, T - cfg.comfort_hi) + np.maximum(0.0, cfg.comfort_lo - T)
        comfort = float(np.sum(viol * occ_mask) * DT_H)
        cost = cfg.w_energy * energy + cfg.w_comfort * comfort + cfg.w_move * abs(s - prev_sp)
        if cost < best_cost - 1e-12:
            best, best_cost, best_pred = s, cost, T
    return float(best), {"cost": best_cost, "pred": best_pred}
