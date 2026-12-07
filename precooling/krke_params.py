"""
Parameter empiris zona floor2_a (ruang KRKE, Gedung 625 lt 2). Sumber per nilai di docstring baris.

Pembimbing 24 Nov 2026: parameter termal engine memakai nilai empiris hasil kalibrasi logger.
"""
from __future__ import annotations

KRKE_BUILDING = {
    "floor_area_m2": 100.8,          # survei 2 Nov: 12 x 8,4 m
    "volume_m3": 302.4,              # tinggi 3 m
    # Model dua simpul dikalibrasi pada logger 12 Okt-5 Nov + NASA (tracker 3.45), RMSE 0,53 K.
    # Satu simpul dengan tau 1,7 jam meleset 2,2-2,7 K karena ruang hampir tidak terpengaruh suhu luar.
    "thermal_tau_h": 2.4,            # tau udara = R_am * C_a, R_am tetap 1,2 K/kW
    "mass_capacity_kwh_per_k": 20.8, # massa bangunan
    "mass_r_out_k_per_kw": 5.24,     # massa ke luar (tau massa-luar ±109 jam)
    "air_gain_fraction": 0.49,       # porsi beban panas langsung ke udara
    "ach": 0.13,                     # kalibrasi model RH (3.20)
    "ac_rh_equilibrium_pct": 52.0,   # RH saat AC menyala (3.20)
    "ac_dehum_strength": 1.0,
    "window_area_m2": 3.08,          # 10 kaca 0,75 x 0,41 m (survei)
    "window_azimuth_deg": 270.0,     # jendela barat
    "shgc": 0.8,                     # kaca bening 5 mm (literatur)
    "people_count": 10.0,            # okupansi stabil ±10 orang
    "equipment_w_m2": 15.0,          # literatur kantor, uji 10-25 (3.11)
    "internal_gain_w": 0.0,          # digantikan tiga sumber 3.11 (hindari hitung ganda)
}
# Versi untuk cuaca AWS BRIN Puspiptek (terukur lokal; ±2,5 °C lebih hangat dari NASA). Dikalibrasi pada
# logger 12-28 Okt 2026 + AWS, uji 29 Okt-5 Nov: RMSE 0,64 K (versi NASA 0,71 K). Porsi panas ke udara
# menempel di batas atas (0,97): parameter massa kurang teridentifikasi, perlu data lebih panjang.
KRKE_BUILDING_AWS = {**KRKE_BUILDING, "thermal_tau_h": 3.03, "mass_capacity_kwh_per_k": 49.98,
                     "mass_r_out_k_per_kw": 6.67, "air_gain_fraction": 0.97}

KRKE_HVAC = {
    "cooling_capacity_limit_kw": 16.0,   # survei 25 Nov: 6 unit Panasonic CS-PC9QKJ 1 PK (~2,67 kW/unit), R22, BMN 2014 (3.27)
    "max_setpoint_rate_c_per_h": 1.5,    # pembimbing: 1,0-1,5 °C/jam
}


def krke_settings(base=None, weather_source: str = "nasa"):
    from precooling.config_service import default_settings

    s = (base or default_settings()).model_copy(deep=True)
    s.building = s.building.model_copy(update=KRKE_BUILDING_AWS if weather_source == "aws" else KRKE_BUILDING)
    s.hvac = s.hvac.model_copy(update=KRKE_HVAC)
    return s


def apply_krke(service=None, zone_id: str = "floor2_a", weather_source: str = "nasa"):
    """Simpan dan aktifkan parameter KRKE di layanan konfigurasi (bawaan: layanan global)."""
    import precooling.config_service as cs

    svc = service or cs._CONFIG_SERVICE
    ok, errs = svc.save(krke_settings(weather_source=weather_source), zone_id)
    if not ok:
        raise ValueError(f"parameter KRKE ditolak validasi: {errs}")
    return svc.apply(zone_id)


def main(argv=None) -> int:
    """Simpan parameter KRKE ke konfigurasi tetap BE supaya tab Precooling (zona floor2_a) memakai ruang KRKE.

        python -m precooling.krke_params --zone floor2_a --weather aws

    Jalankan dari folder BE, lalu jalankan ulang BE. Batas nyaman 23-26 °C (Permenkes 48/2016) dan batas
    setpoint 18-28 °C ikut tersimpan."""
    import argparse
    import json

    ap = argparse.ArgumentParser(description=main.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zone", default="floor2_a")
    ap.add_argument("--weather", default="aws", choices=["aws", "nasa"],
                    help="aws = parameter untuk cuaca AWS BRIN (bawaan), nasa = untuk cuaca NASA POWER")
    a = ap.parse_args(argv)
    s = apply_krke(zone_id=a.zone, weather_source=a.weather)
    print(json.dumps({"zone": a.zone, "weather": a.weather,
                      "comfort_c": [s.comfort.minimum_indoor_temperature_c, s.comfort.maximum_indoor_temperature_c],
                      "setpoint_c": [s.hvac.setpoint_lower_bound_c, s.hvac.setpoint_upper_bound_c],
                      "max_rate_c_per_h": s.hvac.max_setpoint_rate_c_per_h,
                      "floor_area_m2": s.building.floor_area_m2, "thermal_tau_h": s.building.thermal_tau_h},
                     indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
