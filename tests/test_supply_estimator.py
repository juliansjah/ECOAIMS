"""Tests for the Physical Supply Estimator module."""

import pytest

from supply_estimator.config import PVPhysicalConfig, WTPhysicalConfig, SupplyPhysicalConfig
from supply_estimator.estimator import (
    estimate_pv_daily,
    estimate_wt_daily,
    estimate_total_supply_daily,
    infer_confidence,
)

DEFAULT_CONFIG = SupplyPhysicalConfig()
DEFAULT_PV = DEFAULT_CONFIG.pv
DEFAULT_WT = DEFAULT_CONFIG.wt


# ──────────────────────────────────────────────
# PV estimate
# ──────────────────────────────────────────────
class TestEstimatePVDaily:
    def test_pv_positive_ghi_returns_positive(self):
        """PV estimate positif jika ghi_daily_kWh_m2 > 0."""
        result = estimate_pv_daily(5.0, DEFAULT_CONFIG)
        assert result > 0

    def test_pv_zero_ghi_returns_zero(self):
        """PV estimate = 0 jika ghi_daily_kWh_m2 = 0."""
        result = estimate_pv_daily(0.0, DEFAULT_CONFIG)
        assert result == pytest.approx(0.0)

    def test_pv_negative_ghi_raises_valueerror(self):
        """PV estimate menolak GHI negatif."""
        with pytest.raises(ValueError, match="ghi_daily_kWh_m2 must be non-negative"):
            estimate_pv_daily(-1.0, DEFAULT_CONFIG)

    def test_pv_known_value(self):
        """Spot-check: 5 kWh/m² × 50 kWp × 0.78 × 0.96 × 0.95 = 177.84 kWh."""
        result = estimate_pv_daily(5.0, DEFAULT_CONFIG)
        expected = 5.0 * 50.0 * 0.78 * 0.96 * 0.95  # = 177.84
        assert result == pytest.approx(expected, rel=1e-4)

    def test_pv_non_negative_guarantee(self):
        """Even if rounding could produce -0.0, result is clamped to 0."""
        result = estimate_pv_daily(0.0, DEFAULT_CONFIG)
        assert result >= 0.0


# ──────────────────────────────────────────────
# WT estimate
# ──────────────────────────────────────────────
class TestEstimateWTDaily:
    def test_wt_below_cut_in_returns_zero(self):
        """WT estimate = 0 jika wind_speed_mean < cut_in_speed."""
        result = estimate_wt_daily(2.0, DEFAULT_CONFIG)  # cut_in = 3
        assert result == pytest.approx(0.0)

    def test_wt_rated_to_cut_out_returns_max(self):
        """WT estimate = capacity_kw × 24 jika wind_speed_hub di antara rated dan cut_out."""
        # wind at 10 m reference → hub: 10 × (30/10)^0.14 = 10 × 3^0.14 ≈ 10 × 1.1696 ≈ 11.696
        # That is below rated (12), so we need slightly higher.
        # Target hub speed = 14 m/s (between rated=12 and cut_out=25)
        # v_ref = v_hub / (hub/ref)^alpha = 14 / 3^0.14 ≈ 14 / 1.1696 ≈ 11.97
        # Use 12.0 m/s at reference → hub ≈ 12 × 3^0.14 = 12 × 1.1696 = 14.04 → in rated range
        wind_speed = 12.0
        result = estimate_wt_daily(wind_speed, DEFAULT_CONFIG)
        expected = DEFAULT_WT.capacity_kw * 24.0
        assert result == pytest.approx(expected, rel=1e-2)

    def test_wt_above_cut_out_returns_zero(self):
        """WT estimate = 0 jika wind_speed_hub >= cut_out_speed."""
        # hub speed needs to be >= 25 m/s
        # v_ref = 25 / 3^0.14 ≈ 25 / 1.1696 ≈ 21.38
        wind_speed = 22.0
        result = estimate_wt_daily(wind_speed, DEFAULT_CONFIG)
        assert result == pytest.approx(0.0)

    def test_wt_negative_wind_speed_raises_valueerror(self):
        """WT estimate menolak wind speed negatif."""
        with pytest.raises(ValueError, match="wind_speed_mean must be non-negative"):
            estimate_wt_daily(-0.5, DEFAULT_CONFIG)

    def test_wt_non_negative_guarantee(self):
        """Even if rounding could produce -0.0, result is clamped to 0."""
        result = estimate_wt_daily(0.0, DEFAULT_CONFIG)
        assert result >= 0.0


# ──────────────────────────────────────────────
# Total supply estimate
# ──────────────────────────────────────────────
class TestEstimateTotalSupplyDaily:
    def test_total_supply_equals_pv_plus_wt(self):
        """Total supply = PV + WT."""
        result = estimate_total_supply_daily(5.0, 6.0, DEFAULT_CONFIG)
        pv = estimate_pv_daily(5.0, DEFAULT_CONFIG)
        wt = estimate_wt_daily(6.0, DEFAULT_CONFIG)
        assert result["estimated_total_supply_kWh_day"] == pytest.approx(pv + wt, rel=1e-4)

    def test_result_contains_expected_keys(self):
        """Result dict memiliki semua key yang diharapkan."""
        result = estimate_total_supply_daily(5.0, 6.0, DEFAULT_CONFIG)
        assert set(result.keys()) == {
            "estimated_pv_kWh_day",
            "estimated_wt_kWh_day",
            "estimated_total_supply_kWh_day",
            "confidence",
        }

    def test_default_config_used_when_none(self):
        """Jika config=None, digunakan SupplyPhysicalConfig() default."""
        result = estimate_total_supply_daily(5.0, 6.0, day_status="complete_day")
        assert result["estimated_pv_kWh_day"] > 0
        assert result["estimated_wt_kWh_day"] >= 0
        assert result["confidence"] == "normal"


# ──────────────────────────────────────────────
# Confidence mapping
# ──────────────────────────────────────────────
class TestInferConfidence:
    def test_complete_day_confidence_normal(self):
        """complete_day menghasilkan confidence normal."""
        assert infer_confidence("complete_day") == "normal"

    def test_partial_day_confidence_low(self):
        """partial_day menghasilkan confidence low."""
        assert infer_confidence("partial_day") == "low"

    def test_no_data_confidence_none(self):
        """no_data menghasilkan confidence none."""
        assert infer_confidence("no_data") == "none"

    def test_none_confidence_unknown(self):
        """None menghasilkan confidence unknown."""
        assert infer_confidence(None) == "unknown"

    def test_unknown_status_confidence_unknown(self):
        """Status tidak dikenal menghasilkan confidence unknown."""
        assert infer_confidence("invalid_status") == "unknown"


# ──────────────────────────────────────────────
# Config validation
# ──────────────────────────────────────────────
class TestConfigValidation:
    def test_pv_config_negative_capacity_raises(self):
        with pytest.raises(ValueError, match="capacity_kwp must be non-negative"):
            PVPhysicalConfig(capacity_kwp=-10.0)

    def test_pv_config_invalid_performance_ratio_raises(self):
        with pytest.raises(ValueError, match="performance_ratio must be in"):
            PVPhysicalConfig(performance_ratio=0.0)
        with pytest.raises(ValueError, match="performance_ratio must be in"):
            PVPhysicalConfig(performance_ratio=1.5)

    def test_wt_config_negative_capacity_raises(self):
        with pytest.raises(ValueError, match="capacity_kw must be non-negative"):
            WTPhysicalConfig(capacity_kw=-5.0)

    def test_wt_config_invalid_cut_speed_order_raises(self):
        with pytest.raises(ValueError, match="must satisfy"):
            WTPhysicalConfig(cut_in_speed=10.0, rated_speed=8.0, cut_out_speed=12.0)