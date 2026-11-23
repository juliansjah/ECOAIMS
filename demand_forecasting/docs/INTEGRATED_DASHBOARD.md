# Integrated ECO-AIMS Dashboard

Dashboard utama yang mengintegrasikan semua komponen ECO-AIMS:

## Fitur Utama

### 1. Overview Tab
- Ringkasan sistem dan quick actions
- Status koneksi ke backend services
- Panduan cepat untuk pengguna baru

### 2. Real-Time Monitoring Tab  
- Status baterai (SOC, tegangan, suhu)
- Keseimbangan energi (supply vs demand)
- Status grid dan alert system
- Update real-time setiap 2 detik

### 3. Forecasting Tab
- Prediksi konsumsi energi 24-168 jam ke depan
- Forecast produksi PV dan Wind Turbine
- Analisis akurasi prediksi vs aktual

### 4. Battery Management Tab
- Monitoring detail BMS (per-sel)
- Status proteksi dan charge/discharge enable
- Cell balancing dan health metrics
- Integrasi dengan renewable energy

### 5. Reports Tab
- Download laporan energi (CSV/JSON)
- Ringkasan efisiensi sistem
- Preview data 24 jam terakhir
- Template laporan: Energy, Battery, Summary, Efficiency

### 6. About Tab (Manual + Help/FAQ)
- Manual Operator dan Manual Peneliti (ditampilkan dari file markdown)
- Help/FAQ dan troubleshooting (digabung ke About agar navigasi lebih ringkas)

## Arsitektur Backend

### API Services
- **Main API (Kanonik)** (port 8008): FastAPI source of truth untuk pipeline utama dan Precooling Engine + Settings (`/api/precooling/*`, `/api/precooling/settings*`)
- **BMS API** (opsional, port 8009): Battery management system
- **Reports API** (opsional, port 8010): generate dan download laporan
- **Help API** (opsional, port 8011): FAQ dan dokumentasi
- **Legacy Settings API (Flask)** (port 5000): legacy/compatibility only (bukan source of truth)

### Database
- SQLite untuk data historis
- Tabel: energy_data, battery_data, system_metrics, alerts
- Auto-cleanup data > 90 hari

### MQTT Integration
- Broker: port 1883/8883
- Topics: ecoaims/supply/*, ecoaims/demand/*
- Format payload JSON dengan timestamp

## Cara Menjalankan

### 1. Start Backend Services
```bash
# Jalur kanonik (disarankan)
make run-api

# Optional services (jika diperlukan)
uvicorn api.bms_api:app --host 127.0.0.1 --port 8009
uvicorn api.report_api:app --host 127.0.0.1 --port 8010
uvicorn api.help_api:app --host 127.0.0.1 --port 8011

# Legacy/compatibility only (tidak disarankan sebagai jalur utama)
python api/settings_flask_api.py
```

### 2. Start Dashboard
```bash
make run-dashboard
```

### 3. Access Dashboard
Buka browser ke: http://localhost:8050

## Struktur Data

### Energy Data Format
```json
{
  "timestamp": "2024-01-01T12:00:00Z",
  "pv_generation": 2500.0,
  "wind_generation": 1500.0, 
  "load_consumption": 3000.0,
  "grid_import": 500.0,
  "grid_export": 1000.0,
  "battery_soc": 0.75,
  "battery_charge": 200.0,
  "battery_discharge": 300.0
}
```

### Battery Data Format
```json
{
  "timestamp": "2024-01-01T12:00:00Z",
  "pack_voltage": 48.0,
  "pack_current": 10.5,
  "pack_temperature": 25.0,
  "soc": 0.75,
  "soh": 98.5,
  "cell_voltages": [3.7, 3.68, 3.72, ...],
  "cell_temperatures": [25.0, 25.2, 24.8, ...],
  "alerts": []
}
```

## Konfigurasi Battery
- SOC Range: 15% - 85% (health-conscious)
- Cell Voltage: 3.0V - 4.2V per cell
- Temperature: 5°C - 45°C
- Max Current: 50A charge/discharge
- Balancing: Passive (100mA per 100mV delta)

## Troubleshooting

### Dashboard tidak load
- Cek semua API services running di port yang benar
- Pastikan tidak ada conflict port
- Cek log di terminal masing-masing service

### No data from sensors
- Verifikasi MQTT broker running
- Check sensor topics dan payload format
- Pastikan timestamp format ISO8601

### Battery alerts not working
- Cek BMS API running di port 8009
- Pastikan SOC dalam range 15-85%
- Verifikasi alert manager configuration

### Reports not generating
- Pastikan Reports API running di port 8010
- Cek output directory permissions
- Verifikasi date range format ISO8601
