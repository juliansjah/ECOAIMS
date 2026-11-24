"""
Neraca panas zona dari tiga sumber (tracker 3.11): surya lewat jendela, penghuni, peralatan + lampu.

Semua default = 0 sehingga perilaku lama (hanya internal_gain_w konstan) tidak berubah sampai
parameter zona diisi. Nilai literatur yang disarankan untuk ruang KRKE ada di docs/NERACA_PANAS_3_11.md.

Radiasi pada jendela vertikal dihitung dari GHI (NASA POWER, W/m2) dengan:
  posisi matahari (Spencer 1971 / Cooper), pemecahan langsung-difus Erbs dkk. (1982),
  langit isotropik Liu-Jordan untuk permukaan miring, pantulan tanah albedo 0,2.
Waktu dianggap waktu lokal (WIB, UTC+7) bila tidak ber-zona waktu.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

SOLAR_CONST = 1367.0
WIB = timezone(timedelta(hours=7))


def _solar_geometry(t: datetime, lat_deg: float, lon_deg: float):
    """Kembalikan (cos zenit, azimut matahari derajat dari utara searah jarum jam, I0 ekstraterestrial)."""
    if t.tzinfo is None:
        t = t.replace(tzinfo=WIB)
    tu = t.astimezone(timezone.utc)
    doy = tu.timetuple().tm_yday
    hour_utc = tu.hour + tu.minute / 60 + tu.second / 3600
    g = 2 * math.pi / 365 * (doy - 1 + (hour_utc - 12) / 24)
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                    - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    solar_time_min = (hour_utc * 60 + eqt + 4 * lon_deg) % 1440
    ha = math.radians(solar_time_min / 4 - 180)
    lat = math.radians(lat_deg)
    cosz = math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(ha)
    cosz = max(-1.0, min(1.0, cosz))
    zen = math.acos(cosz)
    sinz = max(1e-9, math.sin(zen))
    cos_az = (math.sin(decl) - math.sin(lat) * cosz) / (math.cos(lat) * sinz)
    az = math.degrees(math.acos(max(-1.0, min(1.0, cos_az))))
    if ha > 0:
        az = 360 - az
    i0 = SOLAR_CONST * (1 + 0.033 * math.cos(2 * math.pi * doy / 365))
    return cosz, az, i0


def vertical_irradiance_w_m2(ghi: float | None, t: datetime, surface_azimuth_deg: float,
                             lat_deg: float = -6.36, lon_deg: float = 106.67, albedo: float = 0.2) -> float:
    """Radiasi total pada permukaan vertikal menghadap `surface_azimuth_deg` (0=utara, 90=timur, 270=barat)."""
    if ghi is None or ghi <= 0:
        return 0.0
    cosz, az, i0 = _solar_geometry(t, lat_deg, lon_deg)
    if cosz <= 0.01:
        return 0.0
    kt = min(1.0, ghi / max(1e-6, i0 * cosz))
    if kt <= 0.22:
        kd = 1 - 0.09 * kt
    elif kt <= 0.80:
        kd = 0.9511 - 0.1604 * kt + 4.388 * kt**2 - 16.638 * kt**3 + 12.336 * kt**4
    else:
        kd = 0.165
    dhi = ghi * kd
    dni = max(0.0, (ghi - dhi) / cosz)
    sinz = math.sqrt(max(0.0, 1 - cosz**2))
    cos_inc = sinz * math.cos(math.radians(az - surface_azimuth_deg))   # kemiringan 90°
    beam = dni * max(0.0, cos_inc)
    diffuse = dhi * 0.5          # (1 + cos 90°)/2
    ground = ghi * albedo * 0.5  # (1 - cos 90°)/2
    return beam + diffuse + ground


def zone_heat_gains_kw(building, weather_point, occupants: float | None, working: bool) -> dict:
    """Beban panas sensibel tambahan (kW) dari tiga sumber untuk satu langkah.

    occupants: jumlah orang terukur/tercatat (OccupancyPoint.occupancy_level, dipakai adaptor dan L0
    sebagai JUMLAH orang). None -> people_count saat jam kerja, 0 di luar jam kerja.
    Sumber penghuni hanya aktif bila building.people_count > 0.
    """
    win = float(getattr(building, "window_area_m2", 0.0) or 0.0)
    shgc = float(getattr(building, "shgc", 0.0) or 0.0)
    shade = float(getattr(building, "window_shading_factor", 1.0))
    az = float(getattr(building, "window_azimuth_deg", 270.0))
    solar = 0.0
    if win > 0 and shgc > 0:
        irr = vertical_irradiance_w_m2(getattr(weather_point, "ghi_w_m2", None), weather_point.timestamp, az)
        solar = win * shgc * shade * irr / 1000.0
    n_design = float(getattr(building, "people_count", 0.0) or 0.0)
    if n_design <= 0:            # sumber penghuni tidak diaktifkan -> perilaku lama
        occupants = 0.0
    elif occupants is None:
        occupants = n_design if working else 0.0
    people = float(occupants) * float(getattr(building, "sensible_w_per_person", 75.0)) / 1000.0
    eq_w_m2 = float(getattr(building, "equipment_w_m2", 0.0) or 0.0)
    base = float(getattr(building, "equipment_offhours_fraction", 0.2))
    area = float(getattr(building, "floor_area_m2", 0.0) or 0.0)
    equipment = eq_w_m2 * area * (1.0 if working else base) / 1000.0
    return {"solar_kw": solar, "people_kw": people, "equipment_kw": equipment,
            "total_kw": solar + people + equipment}
