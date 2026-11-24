"""RLS adaptif dan analisis kestabilan (modul control/)."""
import math

import numpy as np
import pytest

from control.adaptive_rls import RLSThermal, fit_series
from control.stability import check_engine_classes, closed_loop_p, euler_discrete, open_loop, step_response


# ---- RLS ---------------------------------------------------------------
def _simulate(tau, t_free, t_ac, n=2000, dt=1 / 6, noise=0.0, seed=0):
    rng = np.random.default_rng(seed)
    a = math.exp(-dt / tau)
    T = [t_free]
    u = ((np.arange(n) * dt) % 24 >= 6) & ((np.arange(n) * dt) % 24 < 16)
    for k in range(n - 1):
        target = t_ac if u[k] else t_free
        T.append(a * T[-1] + (1 - a) * target + rng.normal(0, noise))
    return np.array(T), u.astype(float)


def test_rls_recovers_tau_and_equilibria():
    T, u = _simulate(1.7, 28.0, 25.5)
    est, _ = fit_series(T, u)
    assert est.tau_h == pytest.approx(1.7, rel=0.02)
    assert est.t_free_c == pytest.approx(28.0, abs=0.05) and est.t_ac_c == pytest.approx(25.5, abs=0.05)


def test_rls_tracks_change_with_forgetting():
    T1, u1 = _simulate(1.5, 28, 25.5, n=1500, noise=0.01)
    T2, u2 = _simulate(3.0, 28, 25.5, n=1500, noise=0.01, seed=1)
    est, hist = fit_series(np.r_[T1, T2], np.r_[u1, u2], lam=0.99)
    assert hist[1400] == pytest.approx(1.5, rel=0.15) and est.tau_h == pytest.approx(3.0, rel=0.15)


def test_rls_skips_bad_data():
    est = RLSThermal()
    before = est.theta.copy()
    est.update(float("nan"), 1, 26)
    assert np.array_equal(est.theta, before) and est.n == 0


# ---- kestabilan ---------------------------------------------------------
def test_engine_classes_are_stable_at_15min():
    assert all(r["stable"] and not r["oscillates"] for r in check_engine_classes(0.25))


def test_euler_unstable_when_step_too_long():
    assert euler_discrete(1.0, 1.7, 3.0)["stable"] is True and euler_discrete(1.0, 1.7, 3.0)["oscillates"]
    assert euler_discrete(1.0, 1.7, 3.5)["stable"] is False


def test_closed_loop_faster_and_smaller_error():
    ol = open_loop(1.0, 1.7)
    cl = closed_loop_p(1.0, 1.7, 2.0)
    assert cl["tau_cl_h"] < ol["tau_h"] and cl["steady_state_error_factor"] == pytest.approx(1 / 3)


def test_step_response_reaches_63pct_at_tau():
    t, y = step_response(1.7, 27.6, 26.2, dt_h=0.01)
    i = int(round(1.7 / 0.01))
    assert (27.6 - y[i]) / (27.6 - 26.2) == pytest.approx(1 - math.exp(-1), abs=1e-3)
