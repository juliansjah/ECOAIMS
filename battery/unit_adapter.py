"""
battery/unit_adapter.py — Unit converter untuk integrasi BMS ↔ Optimizer/Simulasi.

BMS (BatteryManagementSystem) bekerja dalam satuan arus **ampere (A)**
berdasarkan asumsi tegangan DC nominal 48 V.
Optimizer dan Simulasi bekerja dalam satuan daya **kilowatt (kW)** dan energi **kilowatt-jam (kWh)**.

Fisika dasar:
    P (Watt) = I (Ampere) × V (Volt)
    P (kW)   = I (A) × V (V) / 1000

Catatan penting:
    - Semua konversi mengasumsikan tegangan DC konstan (default 48 V).
    - Konversi BELUM memasukkan efisiensi converter / losses.
    - Untuk perhitungan energi aktual, gunakan tegangan operasi riil jika tersedia.
"""

BATTERY_VOLTAGE_V = 48.0
"""Tegangan nominal DC baterai dalam Volt. Default 48 V sesuai BMS."""


def ampere_to_kw(current_a: float, voltage_v: float = BATTERY_VOLTAGE_V) -> float:
    """
    Konversi arus (A) ke daya (kW).

    Rumus: P(kW) = I(A) × V(V) / 1000

    Args:
        current_a: Arus dalam Ampere.
        voltage_v: Tegangan dalam Volt (default 48 V).

    Returns:
        Daya dalam kilowatt.

    Raises:
        ValueError: Jika voltage_v <= 0.

    Contoh:
        >>> ampere_to_kw(48.0)
        2.304
        >>> ampere_to_kw(0.0)
        0.0
    """
    if voltage_v <= 0:
        raise ValueError(f"voltage_v harus > 0, received {voltage_v}")
    return (current_a * voltage_v) / 1000.0


def kw_to_ampere(power_kw: float, voltage_v: float = BATTERY_VOLTAGE_V) -> float:
    """
    Konversi daya (kW) ke arus (A).

    Rumus: I(A) = P(kW) × 1000 / V(V)

    Args:
        power_kw: Daya dalam kilowatt.
        voltage_v: Tegangan dalam Volt (default 48 V).

    Returns:
        Arus dalam Ampere.

    Raises:
        ValueError: Jika voltage_v <= 0.

    Contoh:
        >>> kw_to_ampere(2.304)
        48.0
        >>> kw_to_ampere(0.0)
        0.0
    """
    if voltage_v <= 0:
        raise ValueError(f"voltage_v harus > 0, received {voltage_v}")
    return (power_kw * 1000.0) / voltage_v


def wh_to_kwh(wh: float) -> float:
    """
    Konversi energi dari Watt-jam (Wh) ke kilowatt-jam (kWh).

    Rumus: E(kWh) = E(Wh) / 1000

    Args:
        wh: Energi dalam Watt-jam.

    Returns:
        Energi dalam kilowatt-jam.

    Contoh:
        >>> wh_to_kwh(1000.0)
        1.0
        >>> wh_to_kwh(0.0)
        0.0
    """
    return wh / 1000.0


def kwh_to_wh(kwh: float) -> float:
    """
    Konversi energi dari kilowatt-jam (kWh) ke Watt-jam (Wh).

    Rumus: E(Wh) = E(kWh) × 1000

    Args:
        kwh: Energi dalam kilowatt-jam.

    Returns:
        Energi dalam Watt-jam.

    Contoh:
        >>> kwh_to_wh(1.0)
        1000.0
        >>> kwh_to_wh(0.0)
        0.0
    """
    return kwh * 1000.0


# ── Self-test ──────────────────────────────────────────────────────────────────
def _run_self_test() -> None:
    """Execute self-test untuk verifikasi konversi unit."""
    import sys

    n_pass = 0
    n_fail = 0
    eps = 1e-6

    def check(label: str, got: float, expected: float) -> None:
        nonlocal n_pass, n_fail
        if abs(got - expected) < eps:
            print(f"  ✅ {label}: {got} == {expected}")
            n_pass += 1
        else:
            print(f"  ❌ {label}: {got} != {expected}")
            n_fail += 1

    print("battery/unit_adapter.py — self-test")
    print("====================================")
    print()

    # Test 1: 48 A @ 48 V → 2.304 kW
    print("[ampere_to_kw]")
    check("48 A @ 48 V -> 2.304 kW", ampere_to_kw(48.0, 48.0), 2.304)
    check("0 A -> 0 kW", ampere_to_kw(0.0), 0.0)
    try:
        ampere_to_kw(10.0, voltage_v=0.0)
        print("  ❌ ValueError not raised for voltage_v=0")
        n_fail += 1
    except ValueError:
        print("  ✅ ValueError raised for voltage_v=0")
        n_pass += 1
    try:
        ampere_to_kw(10.0, voltage_v=-1.0)
        print("  ❌ ValueError not raised for voltage_v=-1")
        n_fail += 1
    except ValueError:
        print("  ✅ ValueError raised for voltage_v=-1")
        n_pass += 1
    print()

    # Test 2: 2.304 kW @ 48 V → 48 A
    print("[kw_to_ampere]")
    check("2.304 kW @ 48 V -> 48 A", kw_to_ampere(2.304, 48.0), 48.0)
    check("0 kW -> 0 A", kw_to_ampere(0.0), 0.0)
    try:
        kw_to_ampere(10.0, voltage_v=0.0)
        print("  ❌ ValueError not raised for voltage_v=0")
        n_fail += 1
    except ValueError:
        print("  ✅ ValueError raised for voltage_v=0")
        n_pass += 1
    print()

    # Test 3: 1000 Wh → 1 kWh
    print("[wh_to_kwh]")
    check("1000 Wh -> 1 kWh", wh_to_kwh(1000.0), 1.0)
    check("0 Wh -> 0 kWh", wh_to_kwh(0.0), 0.0)
    check("500 Wh -> 0.5 kWh", wh_to_kwh(500.0), 0.5)
    print()

    # Test 4: 1 kWh → 1000 Wh
    print("[kwh_to_wh]")
    check("1 kWh -> 1000 Wh", kwh_to_wh(1.0), 1000.0)
    check("0 kWh -> 0 Wh", kwh_to_wh(0.0), 0.0)
    check("0.5 kWh -> 500 Wh", kwh_to_wh(0.5), 500.0)
    print()

    # Roundtrip
    print("[roundtrip]")
    check("kw -> ampere -> kw: 2.304", ampere_to_kw(kw_to_ampere(2.304, 48.0), 48.0), 2.304)
    check("kwh -> wh -> kwh: 1.0", wh_to_kwh(kwh_to_wh(1.0)), 1.0)
    print()

    print(f"====================================")
    print(f"  Pass: {n_pass} | Fail: {n_fail}")
    if n_fail > 0:
        sys.exit(1)
    else:
        print("  All tests PASS ✅")
        sys.exit(0)


if __name__ == "__main__":
    _run_self_test()
