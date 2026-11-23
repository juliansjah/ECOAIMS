"""
Physical Estimate untuk Forecasting Supply (PV & WT)
=====================================================

PERINGATAN PENTING — BACA SEBELUM MENGGUNAKAN
----------------------------------------------
Semua output dari modul ini adalah **physical estimate** (estimated supply),
BUKAN actual production. Physical estimate menghitung energi potensial
berdasarkan data cuaca historis (GHI, suhu, kecepatan angin) dan parameter
fisik sistem (kapasitas PV/WT, efisiensi inverter, wind shear, dll).

Output ini TIDAK mempertimbangkan:
  1. Downtime, maintenance, atau kegagalan peralatan
  2. Partial shading, soiling, atau degradation PV
  3. Wake effect, turbulences, atau directional wind pada WT
  4. Curtailment atau pembatasan grid
  5. Efisiensi sistem aktual yang bervariasi terhadap waktu

Gunakan output modul ini sebagai:
  - Baseline potensi energi untuk model AI forecasting supply
  - Pembanding terhadap actual production (jika tersedia)
  - Input untuk optimasi energy balance / dispatch strategis

Jangan gunakan sebagai satu-satunya acuan untuk:
  - Keputusan operasional real-time
  - Financial settlement atau feed-in tariff
  - Kapasitas kontrak atau kewajiban pasokan
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from supply_forecasting.config import SupplyConfig, DEFAULT_CONFIG

logger = logging.getLogger(__name__)

# ── Kolom output yang ditambahkan modul ini ─────────────────────────────
PV_PHYSICAL_COL = "pv_physical_kWh_day"
WT_PHYSICAL_COL = "wt_physical_kWh_day"
TOTAL_SUPPLY_COL = "total_physical_supply_kWh_day"


# ═══════════════════════════════════════════════════════════════════════
# 1. PV Physical Estimate
# ═══════════════════════════════════════════════════════════════════════
def add_pv_physical_estimate(
    df: pd.DataFrame, config: SupplyConfig | None = None
) -> pd.DataFrame:
    """Tambahkan kolom estimasi fisik PV harian.

    Parameters
    ----------
    df : pd.DataFrame
        Data harian. Wajib memiliki kolom ``ghi_daily_kWh_m2``.
        Jika tidak ada, fallback ke ``ghi_daily`` yang dibagi 1000.
    config : SupplyConfig, optional
        Parameter fisik PV. Default ``DEFAULT_CONFIG``.

    Returns
    -------
    pd.DataFrame
        Salinan ``df`` dengan kolom tambahan ``pv_physical_kWh_day``.

    Notes
    -----
    KOREKSI SATUAN Langkah 1H (13-May-2026):
    ------------------------------------------
    ``ghi_daily`` sebelumnya bernilai **Wh/m²/hari** (hasil sum GHI hourly W/m²),
    tetapi rumus lama memperlakukannya sebagai kWh/m²/hari, menyebabkan
    overestimate ~1000x.

    Rumus sekarang:
        ghi_daily_kWh_m2 = ghi_daily / 1000.0   (konversi Wh/m² → kWh/m²)

        pv_physical_kWh_day =
            ghi_daily_kWh_m2 × pv_capacity_kwp × performance_ratio
            × inverter_efficiency × loss_factor

    Semua parameter dikalikan secara linier — ini adalah estimasi orde-1
    yang mengabaikan efek suhu, degradasi, dan mismatch.
    """
    if df.empty:
        logger.warning("Empty DataFrame passed to add_pv_physical_estimate")
        return df.copy()

    cfg = config or DEFAULT_CONFIG
    result = df.copy()

    # ── Pilih sumber GHI ───────────────────────────────────────────────
    #    Prioritas: ghi_daily_kWh_m2 → ghi_daily / 1000 (fallback)
    if "ghi_daily_kWh_m2" in result.columns:
        ghi_kwh_m2 = pd.to_numeric(
            result["ghi_daily_kWh_m2"], errors="coerce"
        ).fillna(0.0)
        logger.info(
            "PV estimate using ghi_daily_kWh_m2 (kWh/m²/hari)"
        )
    elif "ghi_daily" in result.columns:
        ghi_kwh_m2 = (
            pd.to_numeric(result["ghi_daily"], errors="coerce").fillna(0.0)
            / 1000.0
        )
        logger.warning(
            "ghi_daily_kWh_m2 not found — fallback: ghi_daily / 1000.0"
        )
    else:
        raise ValueError(
            "Kolom 'ghi_daily_kWh_m2' atau 'ghi_daily' "
            "tidak ditemukan di DataFrame harian"
        )

    # ── Physical estimate ──────────────────────────────────────────────
    #   ghi_daily_kWh_m2 (kWh/m²/hari) × kapasitas (kWp) × efisiensi kumulatif
    #   Unit akhir: kWh/hari
    pv_est = (
        ghi_kwh_m2
        * cfg.pv_capacity_kwp
        * cfg.performance_ratio
        * cfg.inverter_efficiency
        * cfg.loss_factor
    )
    pv_est = pv_est.clip(lower=0.0)
    result[PV_PHYSICAL_COL] = pv_est

    # ── Validasi kewajaran ────────────────────────────────────────────
    pv_capacity_rough = cfg.pv_capacity_kwp * 24.0  # batas kasar (kWp × 24h)
    max_pv = pv_est.max()
    if max_pv > pv_capacity_rough:
        exceed_pct = (max_pv / pv_capacity_rough - 1.0) * 100.0
        logger.warning(
            "PV estimate melebihi batas kasar "
            "(%s kWp × 24h = %.2f kWh/day): max=%.2f kWh/day (+%.1f%%). "
            "Periksa parameter fisik atau konversi GHI.",
            cfg.pv_capacity_kwp,
            pv_capacity_rough,
            max_pv,
            exceed_pct,
        )

    logger.info(
        "PV physical estimate added: mean=%.2f kWh/day, total=%.2f kWh",
        pv_est.mean(),
        pv_est.sum(),
    )
    return result


# ═══════════════════════════════════════════════════════════════════════
# 2. Wind shear correction (kecepatan angin di ketinggian hub)
# ═══════════════════════════════════════════════════════════════════════
def wind_speed_to_hub_height(
    wind_speed_10m: float | np.ndarray,
    config: SupplyConfig | None = None,
) -> float | np.ndarray:
    """Koreksi kecepatan angin dari ketinggian referensi (10 m) ke hub WT.

    Menggunakan power-law wind shear profile (Hellmann exponent).

    Parameters
    ----------
    wind_speed_10m : float | np.ndarray
        Kecepatan angin pada ketinggian referensi (m/s).
    config : SupplyConfig, optional
        Parameter: ``hub_height_m``, ``wind_reference_height_m``, ``alpha``.

    Returns
    -------
    float | np.ndarray
        Kecepatan angin pada ketinggian hub (m/s).

    Notes
    -----
    Rumus:
        v_hub = v_10m × (hub_height / ref_height)^alpha

    Dengan alpha=0.14 untuk permukaan terbuka (open terrain, IEC 61400-1).
    """
    cfg = config or DEFAULT_CONFIG
    factor = (cfg.hub_height_m / cfg.wind_reference_height_m) ** cfg.alpha
    return wind_speed_10m * factor


# ═══════════════════════════════════════════════════════════════════════
# 3. Simplified wind turbine power curve
# ═══════════════════════════════════════════════════════════════════════
def simple_wind_power_curve(
    v: float | np.ndarray,
    config: SupplyConfig | None = None,
) -> float | np.ndarray:
    """Kurva daya turbin angin sederhana (piecewise cubic).

    Parameters
    ----------
    v : float | np.ndarray
        Kecepatan angin pada hub height (m/s).
    config : SupplyConfig, optional
        Parameter: ``cut_in_speed``, ``rated_speed``, ``cut_out_speed``,
        ``wt_capacity_kw``.

    Returns
    -------
    float | np.ndarray
        Daya listrik yang dihasilkan (kW), bernilai 0 di luar rentang operasi.

    Notes
    -----
    Piecewise:
        v < cut_in           → P = 0
        cut_in ≤ v < rated   → P = P_rated × (v³ - cut_in³)/(rated³ - cut_in³)
        rated ≤ v < cut_out  → P = P_rated
        v ≥ cut_out          → P = 0

    Ini adalah model orde-1 yang mengabaikan:
      - Air density correction
      - Thrust coefficient
      - Pitch control dynamics
      - Turbulence intensity
    """
    cfg = config or DEFAULT_CONFIG
    v = np.asarray(v, dtype=float)

    power = np.zeros_like(v)

    # Region 2: < rated speed, power cubic
    mask_cubic = (v >= cfg.cut_in_speed) & (v < cfg.rated_speed)
    cubic_frac = (v[mask_cubic] ** 3 - cfg.cut_in_speed ** 3) / (
        cfg.rated_speed ** 3 - cfg.cut_in_speed ** 3
    )
    cubic_frac = cubic_frac.clip(0.0, 1.0)
    power[mask_cubic] = cfg.wt_capacity_kw * cubic_frac

    # Region 3: >= rated speed, < cut out → rated power
    mask_rated = (v >= cfg.rated_speed) & (v < cfg.cut_out_speed)
    power[mask_rated] = cfg.wt_capacity_kw

    # Region 1 & 4: outside range → 0 (already zeros)

    return power


# ═══════════════════════════════════════════════════════════════════════
# 4. WT Physical Estimate
# ═══════════════════════════════════════════════════════════════════════
def add_wt_physical_estimate(
    df: pd.DataFrame, config: SupplyConfig | None = None
) -> pd.DataFrame:
    """Tambahkan kolom estimasi fisik WT harian.

    Parameters
    ----------
    df : pd.DataFrame
        Data harian. Wajib memiliki kolom
        ``wind_speed_mean`` dan/atau ``wind_speed_max``
        (diprioritaskan wind_speed_mean untuk estimasi konservatif).
    config : SupplyConfig, optional
        Parameter fisik WT. Default ``DEFAULT_CONFIG``.

    Returns
    -------
    pd.DataFrame
        Salinan ``df`` dengan kolom tambahan ``wt_physical_kWh_day``.

    Notes
    -----
    Alur komputasi:
        1. wind_speed_mean → koreksi ke hub height via wind_speed_to_hub_height
        2. v_hub → power curve → daya kW instan
        3. wt_physical_kWh_day = daya_kW × 24 jam

    Estimasi ini mengasumsikan angin rata-rata harian konstan selama 24 jam,
    yang merupakan simplifikasi signifikan (ignoring diurnal pattern).
    Untuk estimasi lebih akurat, gunakan data sub-harian.
    """
    if df.empty:
        logger.warning("Empty DataFrame passed to add_wt_physical_estimate")
        return df.copy()

    cfg = config or DEFAULT_CONFIG
    result = df.copy()

    # Validasi kolom — prioritaskan wind_speed_mean, fallback ke wind_speed_max
    if "wind_speed_mean" not in result.columns:
        if "wind_speed_max" in result.columns:
            logger.warning(
                "Kolom 'wind_speed_mean' tidak ditemukan — "
                "menggunakan 'wind_speed_max' sebagai fallback"
            )
            ws_col = "wind_speed_max"
        else:
            raise ValueError(
                "Kolom 'wind_speed_mean' atau 'wind_speed_max' "
                "tidak ditemukan di DataFrame harian"
            )
    else:
        ws_col = "wind_speed_mean"

    ws_10m = pd.to_numeric(result[ws_col], errors="coerce").fillna(0.0)

    # ── 1. Koreksi ke hub height ───────────────────────────────────────
    v_hub = wind_speed_to_hub_height(ws_10m.to_numpy(), cfg)

    # ── 2. Power curve: v_hub → daya kW ────────────────────────────────
    power_kw = simple_wind_power_curve(v_hub, cfg)

    # ── 3. Energi harian: daya × 24 jam ────────────────────────────────
    wt_est = power_kw * 24.0
    wt_est = np.maximum(wt_est, 0.0)
    result[WT_PHYSICAL_COL] = wt_est

    logger.info(
        "WT physical estimate added: mean=%.2f kWh/day, total=%.2f kWh",
        wt_est.mean(),
        wt_est.sum(),
    )
    return result


# ═══════════════════════════════════════════════════════════════════════
# 5. Total Physical Supply (PV + WT)
# ═══════════════════════════════════════════════════════════════════════
def add_total_physical_supply(df: pd.DataFrame) -> pd.DataFrame:
    """Jumlahkan estimasi PV dan WT menjadi total supply fisik harian.

    Parameters
    ----------
    df : pd.DataFrame
        Data harian. Wajib memiliki kolom
        ``pv_physical_kWh_day`` dan ``wt_physical_kWh_day``
        (dari ``add_pv_physical_estimate`` dan ``add_wt_physical_estimate``).

    Returns
    -------
    pd.DataFrame
        Salinan ``df`` dengan kolom tambahan ``total_physical_supply_kWh_day``.
    """
    if df.empty:
        logger.warning("Empty DataFrame passed to add_total_physical_supply")
        return df.copy()

    required = [PV_PHYSICAL_COL, WT_PHYSICAL_COL]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(
            f"Kolom {missing} belum ada. Jalankan "
            f"add_pv_physical_estimate dan add_wt_physical_estimate terlebih dahulu."
        )

    result = df.copy()
    result[TOTAL_SUPPLY_COL] = (
        result[PV_PHYSICAL_COL].fillna(0.0)
        + result[WT_PHYSICAL_COL].fillna(0.0)
    )
    # Jamin tidak negatif
    result[TOTAL_SUPPLY_COL] = result[TOTAL_SUPPLY_COL].clip(lower=0.0)

    logger.info(
        "Total physical supply added: mean=%.2f kWh/day, total=%.2f kWh",
        result[TOTAL_SUPPLY_COL].mean(),
        result[TOTAL_SUPPLY_COL].sum(),
    )
    return result


# ═══════════════════════════════════════════════════════════════════════
# 6. Validasi ringan untuk physical estimate
# ═══════════════════════════════════════════════════════════════════════
def validate_physical_estimate(df: pd.DataFrame) -> dict[str, Any]:
    """Validasi ringan hasil physical estimate.

    Parameters
    ----------
    df : pd.DataFrame
        Data harian setelah semua fungsi estimasi dijalankan.

    Returns
    -------
    dict
        Report dengan keys:
        - ``has_pv`` — bool, ada kolom PV
        - ``has_wt`` — bool, ada kolom WT
        - ``has_total`` — bool, ada kolom total
        - ``pv_negative`` — jumlah baris dengan PV < 0
        - ``wt_negative`` — jumlah baris dengan WT < 0
        - ``total_negative`` — jumlah baris dengan total < 0
        - ``pv_minus_wt_match`` — bool, total ≈ PV + WT
        - ``pv_mean_kWh`` — rata-rata PV harian
        - ``wt_mean_kWh`` — rata-rata WT harian
        - ``total_mean_kWh`` — rata-rata total harian
    """
    report: dict[str, Any] = {
        "has_pv": PV_PHYSICAL_COL in df.columns,
        "has_wt": WT_PHYSICAL_COL in df.columns,
        "has_total": TOTAL_SUPPLY_COL in df.columns,
        "pv_negative": 0,
        "wt_negative": 0,
        "total_negative": 0,
        "pv_minus_wt_match": False,
        "pv_mean_kWh": None,
        "wt_mean_kWh": None,
        "total_mean_kWh": None,
    }

    if df.empty:
        return report

    if report["has_pv"]:
        report["pv_negative"] = int((df[PV_PHYSICAL_COL] < 0).sum())
        report["pv_mean_kWh"] = float(df[PV_PHYSICAL_COL].mean())

    if report["has_wt"]:
        report["wt_negative"] = int((df[WT_PHYSICAL_COL] < 0).sum())
        report["wt_mean_kWh"] = float(df[WT_PHYSICAL_COL].mean())

    if report["has_total"]:
        report["total_negative"] = int((df[TOTAL_SUPPLY_COL] < 0).sum())
        report["total_mean_kWh"] = float(df[TOTAL_SUPPLY_COL].mean())

    # Cek konsistensi: total ≈ PV + WT (toleransi floating-point 1e-6)
    if report["has_pv"] and report["has_wt"] and report["has_total"]:
        diff = (
            df[PV_PHYSICAL_COL].fillna(0.0)
            + df[WT_PHYSICAL_COL].fillna(0.0)
            - df[TOTAL_SUPPLY_COL]
        ).abs()
        report["pv_minus_wt_match"] = bool((diff < 1e-6).all())

    logger.info("Physical estimate validation: %s", report)
    return report