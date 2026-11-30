"""Uji modul kontrol adaptif (tugas tambahan Kontrol Adaptif)."""
import numpy as np

from control.adaptive_mpc import RLS, batch_ls, build_regression, is_stable, poles, predict_arx, mpc_choose, MPCConfig
from control.mrac import MRAC


def _data(n=800, seed=0):
    rng = np.random.default_rng(seed)
    th = np.array([1.2, -0.3, -0.1, 0.02, 0.01, 0.005, 0.03, 0.0, 2.0])
    Q = rng.uniform(0, 6, n); To = 27 + 3 * np.sin(np.arange(n) / 15); G = rng.uniform(0, 3, n)
    Ts = np.full(n + 1, 26.0)                 # Ts[k] = suhu di awal langkah k
    for k in range(1, n):
        Ts[k + 1] = th @ np.array([Ts[k], Ts[k - 1], Q[k], Q[k - 1], To[k], To[k - 1], G[k], G[k - 1], 1.0]) + rng.normal(0, 0.01)
    return th, Ts[1:], Q, To, G             # rekaman: suhu di akhir langkah i = Ts[i+1]


def test_rls_lambda1_equals_batch():
    _, T, Q, To, G = _data()
    tb = batch_ls(T, Q, To, G, ridge=1e-4)
    r = RLS(np.zeros(9), lam=1.0, p0=1e4, trace_max=1e30, project=False)
    Phi, Y = build_regression(T, Q, To, G)
    for i in range(len(Y)):
        r.update(Phi[i], Y[i])
    assert np.linalg.norm(r.theta - tb) / np.linalg.norm(tb) < 1e-6


def test_rls_recovers_true_parameters():
    th, T, Q, To, G = _data(3000)
    Phi, Y = build_regression(T, Q, To, G)
    r = RLS(np.zeros(9), lam=1.0, p0=1e4, trace_max=1e30, project=False)
    for i in range(len(Y)):
        r.update(Phi[i], Y[i])
    pred_true, pred_est = Phi @ th, Phi @ r.theta
    assert np.sqrt(np.mean((pred_true - pred_est) ** 2)) < 0.01


def test_projection_rejects_unstable_update():
    r = RLS(np.array([0.9, 0.0, -0.1, 0, 0, 0, 0, 0, 2.6]), lam=0.99, p0=1e3)
    phi = np.array([30.0, 0, 0, 0, 0, 0, 0, 0, 1.0])
    r.update(phi, 200.0)                     # galat besar yang akan mendorong a1 > 1
    assert is_stable(r.theta) and r.n_reject == 1


def test_mpc_respects_rate_and_bounds():
    cfg = MPCConfig()
    th = np.array([0.76, 0.16, -0.115, 0.027, -0.03, 0.038, 0.04, -0.02, 1.79])
    on = np.ones(32, bool); occ = np.ones(32)
    o = np.full(34, 30.0); g = np.full(34, 3.0)
    sp, _ = mpc_choose(lambda s: predict_arx(th, 27.0, 27.0, 0.0, o, g, s, on), 25.0, occ, cfg)
    assert 23.5 - 1e-9 <= sp <= 26.5 + 1e-9 and 18 <= sp <= 28


def test_mrac_tracks_reference_first_order_plant():
    m = MRAC(gamma=2.0)
    y, dt = 28.0, 1 / 60
    a, b, d = 0.5, -0.6, 0.5 * 27 + 2.0       # plant orde satu, b tidak diketahui MRAC
    for _ in range(int(48 / dt)):
        u, e = m.step(y, 24.0, dt)
        y += dt * (-a * y + b * u + d)
    assert abs(y - 24.0) < 0.05 and abs(e) < 0.05


def test_regression_alignment_matches_closed_loop_convention():
    """Data rekaman (suhu akhir langkah) harus menghasilkan regressor yang sama dengan pembaruan di loop tertutup."""
    th, T, Q, To, G = _data(50)
    Phi, Y = build_regression(T, Q, To, G)
    # baris pertama memprediksi suhu akhir langkah 2 (= awal langkah 3) dari awal langkah 2 dan 1, serta Q/To/G langkah 2 dan 1
    assert np.allclose(Phi[0], [T[1], T[0], Q[2], Q[1], To[2], To[1], G[2], G[1], 1.0]) and Y[0] == T[2]
    assert np.max(np.abs(Y - Phi @ th)) < 0.05
