"""
Estimasi rekursif (RLS dengan faktor lupa) untuk konstanta waktu termal ruang (Kontrol Adaptif).

Model diskrit orde satu per langkah dt:
    T[k+1] = a*T[k] + b*u[k] + c
u = 1 saat AC mendinginkan, 0 saat tidak. tau = -dt / ln(a).
Tiap pembacaan logger baru memperbarui a, b, c; tau yang dihasilkan bisa langsung dipakai MPC.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


@dataclass
class RLSThermal:
    dt_h: float = 1 / 6
    lam: float = 0.999           # faktor lupa (1 = tanpa lupa)
    theta: np.ndarray = field(default_factory=lambda: np.array([0.9, -0.3, 2.8]))
    P: np.ndarray = field(default_factory=lambda: np.eye(3) * 100.0)
    n: int = 0

    def update(self, t_now: float, u: float, t_next: float) -> None:
        if not all(map(math.isfinite, (t_now, u, t_next))):
            return                                   # data rusak dilewati, estimasi tidak tercemar
        x = np.array([t_now, u, 1.0])
        Px = self.P @ x
        k = Px / (self.lam + x @ Px)
        self.theta = self.theta + k * (t_next - x @ self.theta)
        self.P = (self.P - np.outer(k, Px)) / self.lam
        self.n += 1

    @property
    def a(self) -> float:
        return float(self.theta[0])

    @property
    def tau_h(self) -> float:
        a = self.a
        return float("nan") if not 0 < a < 1 else -self.dt_h / math.log(a)

    @property
    def t_free_c(self) -> float:
        """Suhu kesetimbangan tanpa AC = c / (1 - a)."""
        return float(self.theta[2] / (1 - self.a)) if self.a < 1 else float("nan")

    @property
    def t_ac_c(self) -> float:
        """Suhu kesetimbangan saat AC menyala = (b + c) / (1 - a)."""
        return float((self.theta[1] + self.theta[2]) / (1 - self.a)) if self.a < 1 else float("nan")


def fit_series(temps, ac_on, dt_h: float = 1 / 6, lam: float = 0.999) -> tuple[RLSThermal, list[float]]:
    est = RLSThermal(dt_h=dt_h, lam=lam)
    hist = []
    for i in range(len(temps) - 1):
        est.update(float(temps[i]), float(ac_on[i]), float(temps[i + 1]))
        hist.append(est.tau_h)
    return est, hist
