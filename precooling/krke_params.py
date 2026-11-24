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
KRKE_HVAC = {
    "cooling_capacity_limit_kw": 21.1,   # 2 unit x 10,55 kW (CS 100 L1); tipe unit KRKE belum dipastikan (3.27)
    "max_setpoint_rate_c_per_h": 1.5,    # pembimbing: 1,0-1,5 °C/jam
}


def krke_settings(base=None):
    from precooling.config_service import default_settings

    s = (base or default_settings()).model_copy(deep=True)
    s.building = s.building.model_copy(update=KRKE_BUILDING)
    s.hvac = s.hvac.model_copy(update=KRKE_HVAC)
    return s


def apply_krke(service=None, zone_id: str = "floor2_a"):
    """Simpan dan aktifkan parameter KRKE di layanan konfigurasi (bawaan: layanan global)."""
    import precooling.config_service as cs

    svc = service or cs._CONFIG_SERVICE
    ok, errs = svc.save(krke_settings(), zone_id)
    if not ok:
        raise ValueError(f"parameter KRKE ditolak validasi: {errs}")
    return svc.apply(zone_id)
