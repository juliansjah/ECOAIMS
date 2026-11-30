"""
MRAC (model reference adaptive control) berbasis Lyapunov untuk loop daya AC (pembanding pendekatan langsung).

Pendekatan plant orde satu di sekitar simpul udara (variabel simpangan terhadap y0 = 25 °C):
    dy/dt = -a y + b u + d,   b < 0 (u = daya pendinginan, kW; tanda b diketahui, besar b tidak)
Model referensi:              dym/dt = -am (ym - r)
Hukum kendali:                u = th_r (r - y0) + th_y (y - y0) + th_d
Hukum adaptasi (Lyapunov):    dth/dt = -gamma * sgn(b) * e * phi,  phi = [r - y0, y - y0, 1],  e = y - ym
Dengan V = e^2/2 + |b|/(2 gamma) ||th - th*||^2 diperoleh dV/dt = -am e^2 <= 0, sehingga galat e menuju nol
(lema Barbalat) selama plant memenuhi anggapan orde satu dan u tidak jenuh.
Pengaman: (1) adaptasi tidak mendorong u lebih jauh ke dalam kejenuhan (anti-windup),
          (2) sigma-modification menarik parameter ke nilai nominal th0 agar tahan terhadap dinamika massa.
Nilai awal th0 setara pengendali P bawaan K = 1,6 kW/K, sehingga MRAC berangkat dari perilaku AC semula.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

Y0 = 25.0


@dataclass
class MRAC:
    am: float = 1.0               # 1/jam (konstanta waktu model referensi 1 jam)
    gamma: float = 2.0
    sigma: float = 0.01
    sign_b: float = -1.0
    u_max: float = 16.0
    th0: np.ndarray = field(default_factory=lambda: np.array([-1.6, 1.6, 0.0]))
    th: np.ndarray = None
    ym: float | None = None

    def __post_init__(self):
        if self.th is None:
            self.th = self.th0.copy()

    def phi(self, y: float, r: float) -> np.ndarray:
        return np.array([r - Y0, y - Y0, 1.0])

    def step(self, y: float, r: float, dt_h: float) -> tuple[float, float]:
        if self.ym is None:
            self.ym = y
        ph = self.phi(y, r)
        u_raw = float(self.th @ ph)
        u = min(self.u_max, max(0.0, u_raw))
        e = y - self.ym
        dth = dt_h * (-self.gamma * self.sign_b * e * ph - self.sigma * (self.th - self.th0))
        du = float(dth @ ph)
        if not ((u_raw <= 0.0 and du < 0) or (u_raw >= self.u_max and du > 0)):
            self.th = self.th + dth
        self.ym = self.ym + dt_h * self.am * (r - self.ym)
        return u, e
