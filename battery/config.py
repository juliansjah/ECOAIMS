"""
battery/config.py — Canonical dual-scale battery configuration untuk ECOAIMS.

Menyediakan dua level spesifikasi baterai:

1. PHYSICAL BMS SPEC
   - Spesifikasi fisik baterai DC (48V, 100Ah, 4.8 kWh).
   - Bersifat tetap sesuai hardware BMS (bms_backend.py).
   - Digunakan untuk monitoring sel, proteksi, dan safety.

2. SITE / OWNER BESS SPEC
   - Spesifikasi site-level untuk energy dispatch (optimizer).
   - Dapat dikonfigurasi per site/owner (scale, kWh, kW, SOC).
   - Nilai default merepresentasikan BESS skala gedung (80 kWh).

Semua fungsi dilengkapi validasi untuk mencegah konfigurasi tidak valid.
"""

from dataclasses import dataclass, fields
from typing import Any


# ── Custom Exception ──────────────────────────────────────────────────────────

class BatteryConfigError(ValueError):
    """Raised when battery configuration validation fails."""
    pass


# ── Primary Data Classes ──────────────────────────────────────────────────────

@dataclass(frozen=True)
class PhysicalBMSSpec:
    """
    Spesifikasi fisik baterai sesuai BMS backend.

    Mencerminkan parameter hardcoded di battery/bms_backend.py:
      - 48 V DC nominal
      - 100 Ah kapasitas (4.8 kWh)
      - 14 sel Li-ion (3.0 - 4.2 V per sel)
      - ±50 A batas arus (≈ ±2.4 kW)
      - 5 - 45 °C batas suhu
      - SOC operasi 20% - 80%
    """
    voltage_v: float = 48.0
    capacity_ah: float = 100.0
    cell_count: int = 14
    cell_voltage_min: float = 3.0
    cell_voltage_max: float = 4.2
    pack_current_max_a: float = 50.0
    temperature_min_c: float = 5.0
    temperature_max_c: float = 45.0
    soc_min: float = 0.2
    soc_max: float = 0.8

    def __post_init__(self) -> None:
        _validate_physical_spec(self)

    @property
    def capacity_kwh(self) -> float:
        """Kapasitas total dalam kWh (capacity_ah × voltage_v / 1000)."""
        return (self.capacity_ah * self.voltage_v) / 1000.0

    @property
    def max_charge_kw(self) -> float:
        """Daya charge maksimum dalam kW (pack_current_max_a × voltage_v / 1000)."""
        return (self.pack_current_max_a * self.voltage_v) / 1000.0

    @property
    def max_discharge_kw(self) -> float:
        """Daya discharge maksimum dalam kW (sama dengan max_charge_kw untuk BMS ini)."""
        return self.max_charge_kw


@dataclass(frozen=True)
class SiteBESSSpec:
    """
    Spesifikasi site-level Battery Energy Storage System (BESS).

    Parameter untuk energy dispatch optimizer (kW/kWh scale).
    Nilai default: BESS skala gedung 80 kWh.
    """
    capacity_kwh: float = 80.0
    max_charge_kw: float = 30.0
    max_discharge_kw: float = 30.0
    charge_efficiency: float = 0.95
    discharge_efficiency: float = 0.95
    soc_min: float = 0.2
    soc_max: float = 0.8
    cycle_cost_per_kwh: float = 0.03
    label: str = "Default Site BESS (80 kWh)"

    def __post_init__(self) -> None:
        _validate_site_spec(self)


# ── Internal Validators ───────────────────────────────────────────────────────

def _validate_physical_spec(spec: PhysicalBMSSpec) -> None:
    """Validasi PhysicalBMSSpec."""
    errs: list[str] = []

    if spec.voltage_v <= 0:
        errs.append(f"voltage_v must be > 0, got {spec.voltage_v}")
    if spec.capacity_ah <= 0:
        errs.append(f"capacity_ah must be > 0, got {spec.capacity_ah}")
    if spec.cell_count <= 0:
        errs.append(f"cell_count must be > 0, got {spec.cell_count}")
    if spec.cell_voltage_min >= spec.cell_voltage_max:
        errs.append(
            f"cell_voltage_min ({spec.cell_voltage_min}) must be < "
            f"cell_voltage_max ({spec.cell_voltage_max})"
        )
    if spec.pack_current_max_a <= 0:
        errs.append(f"pack_current_max_a must be > 0, got {spec.pack_current_max_a}")
    if spec.temperature_min_c >= spec.temperature_max_c:
        errs.append(
            f"temperature_min_c ({spec.temperature_min_c}) must be < "
            f"temperature_max_c ({spec.temperature_max_c})"
        )
    if not (0.0 <= spec.soc_min < spec.soc_max <= 1.0):
        errs.append(
            f"soc_min ({spec.soc_min}) must be < soc_max ({spec.soc_max}) "
            f"and both in [0, 1]"
        )

    if errs:
        raise BatteryConfigError(
            f"PhysicalBMSSpec validation failed: {'; '.join(errs)}"
        )


def _validate_site_spec(spec: SiteBESSSpec) -> None:
    """Validasi SiteBESSSpec."""
    errs: list[str] = []

    if spec.capacity_kwh <= 0:
        errs.append(f"capacity_kwh must be > 0, got {spec.capacity_kwh}")
    if spec.max_charge_kw <= 0:
        errs.append(f"max_charge_kw must be > 0, got {spec.max_charge_kw}")
    if spec.max_discharge_kw <= 0:
        errs.append(f"max_discharge_kw must be > 0, got {spec.max_discharge_kw}")
    if not (0.0 < spec.charge_efficiency <= 1.0):
        errs.append(
            f"charge_efficiency must be in (0, 1], got {spec.charge_efficiency}"
        )
    if not (0.0 < spec.discharge_efficiency <= 1.0):
        errs.append(
            f"discharge_efficiency must be in (0, 1], got {spec.discharge_efficiency}"
        )
    if not (0.0 <= spec.soc_min < spec.soc_max <= 1.0):
        errs.append(
            f"soc_min ({spec.soc_min}) must be < soc_max ({spec.soc_max}) "
            f"and both in [0, 1]"
        )
    if spec.cycle_cost_per_kwh < 0:
        errs.append(
            f"cycle_cost_per_kwh must be >= 0, got {spec.cycle_cost_per_kwh}"
        )

    if errs:
        raise BatteryConfigError(
            f"SiteBESSSpec validation failed: {'; '.join(errs)}"
        )


# ── Default Instances ─────────────────────────────────────────────────────────

_PHYSICAL_BMS_SPEC = PhysicalBMSSpec()
"""Singleton default PhysicalBMSSpec (48V, 100Ah, 4.8 kWh)."""

_DEFAULT_SITE_BESS_SPEC = SiteBESSSpec()
"""Singleton default SiteBESSSpec (80 kWh, 30 kW)."""


# ── Public Helpers ────────────────────────────────────────────────────────────

def get_physical_bms_spec() -> PhysicalBMSSpec:
    """
    Kembalikan spesifikasi fisik BMS (read-only).

    Returns:
        PhysicalBMSSpec dengan parameter dari bms_backend.py:
          - 48 V DC, 100 Ah (4.8 kWh)
          - 14 sel, 3.0-4.2 V per sel
          - ±50 A (±2.4 kW)
          - 5-45 °C
          - SOC 20%-80%
    """
    return _PHYSICAL_BMS_SPEC


def get_default_site_bess_spec() -> SiteBESSSpec:
    """
    Kembalikan spesifikasi site BESS default (read-only).

    Returns:
        SiteBESSSpec dengan parameter default:
          - 80 kWh kapasitas
          - 30 kW max charge/discharge
          - 95% round-trip efficiency
          - SOC 20%-80%
          - $0.03/kWh cycle cost
    """
    return _DEFAULT_SITE_BESS_SPEC


def build_owner_site_bess_spec(
    capacity_kwh: float | None = None,
    max_charge_kw: float | None = None,
    max_discharge_kw: float | None = None,
    charge_efficiency: float | None = None,
    discharge_efficiency: float | None = None,
    soc_min: float | None = None,
    soc_max: float | None = None,
    cycle_cost_per_kwh: float | None = None,
    label: str | None = None,
) -> SiteBESSSpec:
    """
    Bangun SiteBESSSpec khusus site/owner dengan override selektif.

    Parameter yang tidak diisi akan menggunakan nilai default SiteBESSSpec.

    Args:
        capacity_kwh: Kapasitas BESS dalam kWh.
        max_charge_kw: Daya charge maksimum dalam kW.
        max_discharge_kw: Daya discharge maksimum dalam kW.
        charge_efficiency: Efisiensi charge (0-1).
        discharge_efficiency: Efisiensi discharge (0-1).
        soc_min: Batas SOC minimum (0-1).
        soc_max: Batas SOC maksimum (0-1).
        cycle_cost_per_kwh: Biaya per siklus per kWh.
        label: Label deskriptif untuk site ini.

    Returns:
        SiteBESSSpec yang sudah divalidasi.

    Raises:
        BatteryConfigError: Jika parameter tidak valid.

    Contoh:
        >>> spec = build_owner_site_bess_spec(
        ...     capacity_kwh=100.0,
        ...     soc_min=0.15,
        ...     soc_max=0.85,
        ...     label="Site A - 100 kWh"
        ... )
        >>> spec.capacity_kwh
        100.0
    """
    defaults = _DEFAULT_SITE_BESS_SPEC

    overrides: dict[str, Any] = {}
    if capacity_kwh is not None:
        overrides["capacity_kwh"] = capacity_kwh
    if max_charge_kw is not None:
        overrides["max_charge_kw"] = max_charge_kw
    if max_discharge_kw is not None:
        overrides["max_discharge_kw"] = max_discharge_kw
    if charge_efficiency is not None:
        overrides["charge_efficiency"] = charge_efficiency
    if discharge_efficiency is not None:
        overrides["discharge_efficiency"] = discharge_efficiency
    if soc_min is not None:
        overrides["soc_min"] = soc_min
    if soc_max is not None:
        overrides["soc_max"] = soc_max
    if cycle_cost_per_kwh is not None:
        overrides["cycle_cost_per_kwh"] = cycle_cost_per_kwh
    if label is not None:
        overrides["label"] = label

    merged = {
        f.name: overrides.get(f.name, getattr(defaults, f.name))
        for f in fields(defaults)
    }
    return SiteBESSSpec(**merged)


def physical_to_site_spec(physical: PhysicalBMSSpec | None = None) -> SiteBESSSpec:
    """
    Konversi PhysicalBMSSpec ke SiteBESSSpec yang setara.

    Berguna ketika site ingin menggunakan spesifikasi baterai fisik yang sama
    untuk dispatch optimizer (misal: baterai 4.8 kWh sebagai BESS kecil).

    Args:
        physical: PhysicalBMSSpec (default: get_physical_bms_spec()).

    Returns:
        SiteBESSSpec dengan parameter yang diset sesuai spesifikasi fisik.
    """
    p = physical or _PHYSICAL_BMS_SPEC
    return SiteBESSSpec(
        capacity_kwh=p.capacity_kwh,
        max_charge_kw=p.max_charge_kw,
        max_discharge_kw=p.max_discharge_kw,
        soc_min=p.soc_min,
        soc_max=p.soc_max,
        label=f"Physical BMS ({p.capacity_kwh:.1f} kWh @ {p.voltage_v:.0f}V)",
    )


# ── Self-test ──────────────────────────────────────────────────────────────────

def _run_self_test() -> None:
    """Execute self-test untuk semua fungsi konfigurasi."""
    import sys
    n_pass = 0
    n_fail = 0
    eps = 1e-6

    def check(label: str, got: Any, expected: Any) -> None:
        nonlocal n_pass, n_fail
        if isinstance(expected, float):
            ok = abs(float(got) - float(expected)) < eps
        else:
            ok = got == expected
        if ok:
            print(f"  ✅ {label}: {got} == {expected}")
            n_pass += 1
        else:
            print(f"  ❌ {label}: {got} != {expected}")
            n_fail += 1

    def check_raises(label: str, fn, exc_type: type = BatteryConfigError) -> None:
        nonlocal n_pass, n_fail
        try:
            fn()
            print(f"  ❌ {label}: no exception raised")
            n_fail += 1
        except exc_type:
            print(f"  ✅ {label}: {exc_type.__name__} raised")
            n_pass += 1
        except Exception as e:
            print(f"  ❌ {label}: unexpected {type(e).__name__}: {e}")
            n_fail += 1

    print("battery/config.py — self-test")
    print("=============================")
    print()

    # 1. get_physical_bms_spec
    print("[get_physical_bms_spec]")
    phys = get_physical_bms_spec()
    check("voltage_v", phys.voltage_v, 48.0)
    check("capacity_ah", phys.capacity_ah, 100.0)
    check("cell_count", phys.cell_count, 14)
    check("capacity_kwh", phys.capacity_kwh, 4.8)
    check("max_charge_kw", phys.max_charge_kw, 2.4)
    check("max_discharge_kw", phys.max_discharge_kw, 2.4)
    check("soc_min", phys.soc_min, 0.2)
    check("soc_max", phys.soc_max, 0.8)
    print()

    # 2. get_default_site_bess_spec
    print("[get_default_site_bess_spec]")
    site = get_default_site_bess_spec()
    check("capacity_kwh", site.capacity_kwh, 80.0)
    check("max_charge_kw", site.max_charge_kw, 30.0)
    check("max_discharge_kw", site.max_discharge_kw, 30.0)
    check("charge_efficiency", site.charge_efficiency, 0.95)
    check("soc_min", site.soc_min, 0.2)
    check("soc_max", site.soc_max, 0.8)
    print()

    # 3. build_owner_site_bess_spec
    print("[build_owner_site_bess_spec]")
    custom = build_owner_site_bess_spec(
        capacity_kwh=100.0,
        soc_min=0.15,
        soc_max=0.85,
        label="Custom Site"
    )
    check("custom capacity_kwh", custom.capacity_kwh, 100.0)
    check("custom soc_min", custom.soc_min, 0.15)
    check("custom soc_max", custom.soc_max, 0.85)
    check("custom label", custom.label, "Custom Site")
    check("custom max_charge_kw (inherited)", custom.max_charge_kw, 30.0)
    print()

    # 4. physical_to_site_spec
    print("[physical_to_site_spec]")
    conv = physical_to_site_spec()
    check("converted capacity_kwh", conv.capacity_kwh, 4.8)
    check("converted max_charge_kw", conv.max_charge_kw, 2.4)
    check("converted soc_min", conv.soc_min, 0.2)
    check("converted soc_max", conv.soc_max, 0.8)
    print()

    # 5. Validasi PhysicalBMSSpec
    print("[validation - PhysicalBMSSpec]")
    check_raises("voltage_v = 0", lambda: PhysicalBMSSpec(voltage_v=0))
    check_raises("capacity_ah = 0", lambda: PhysicalBMSSpec(capacity_ah=0))
    check_raises("soc_min >= soc_max", lambda: PhysicalBMSSpec(soc_min=0.8, soc_max=0.2))
    check_raises("soc_min < 0", lambda: PhysicalBMSSpec(soc_min=-0.1))
    check_raises("soc_max > 1", lambda: PhysicalBMSSpec(soc_max=1.1))
    print()

    # 6. Validasi SiteBESSSpec
    print("[validation - SiteBESSSpec]")
    check_raises("capacity_kwh = 0", lambda: SiteBESSSpec(capacity_kwh=0))
    check_raises("max_charge_kw = 0", lambda: SiteBESSSpec(max_charge_kw=0))
    check_raises("efficiency > 1", lambda: SiteBESSSpec(charge_efficiency=1.5))
    check_raises("efficiency <= 0", lambda: SiteBESSSpec(charge_efficiency=0))
    check_raises("soc_min >= soc_max", lambda: SiteBESSSpec(soc_min=0.8, soc_max=0.2))
    check_raises("cycle_cost < 0", lambda: SiteBESSSpec(cycle_cost_per_kwh=-1))
    print()

    # 7. Frost/immutable check
    print("[immutability]")
    try:
        phys.voltage_v = 96.0  # type: ignore[misc]
        print("  ❌ PhysicalBMSSpec is mutable!")
        n_fail += 1
    except AttributeError:
        print("  ✅ PhysicalBMSSpec is frozen (immutable)")
        n_pass += 1
    try:
        site.capacity_kwh = 999.0  # type: ignore[misc]
        print("  ❌ SiteBESSSpec is mutable!")
        n_fail += 1
    except AttributeError:
        print("  ✅ SiteBESSSpec is frozen (immutable)")
        n_pass += 1
    print()

    # Summary
    print(f"=============================")
    print(f"  Pass: {n_pass} | Fail: {n_fail}")
    if n_fail > 0:
        sys.exit(1)
    else:
        print("  All tests PASS ✅")
        sys.exit(0)


if __name__ == "__main__":
    _run_self_test()