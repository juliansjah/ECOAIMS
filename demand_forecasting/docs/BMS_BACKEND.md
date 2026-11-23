# BMS Backend & API

## Fitur Utama
1. Pemantauan SOC (20%-80%)
2. Tegangan, arus, suhu per sel
3. Balancing sel (passive)
4. Proteksi over/under voltage & current
5. Integrasi energi terbarukan (prioritas)
6. Logging lengkap ke JSON

## Jalankan API
```bash
uvicorn api.bms_api:app --host 0.0.0.0 --port 8009
```

## Endpoint
- POST /bms/measurement - Kirim data pengukuran
- POST /bms/integrate-renewable - Integrasi PV/Wind
- GET /bms/status - Status proteksi & SOC
- GET /bms/export-log - Unduh log

## Contoh Payload
```json
{
  "pack_voltage": 48.0,
  "pack_current": 10.0,
  "pack_temp": 25.0,
  "cell_voltages": [3.5, 3.6, ..., 3.55],
  "cell_temps": [25, 26, ..., 25]
}
```

## Konfigurasi
- 14 sel (48V), kapasitas 100 Ah
- Tegangan sel: 3.0V min, 4.2V max
- Suhu: 5°C min, 45°C max
- Arus maks: 50A charge/discharge