## 🗺️ Arsitektur & Navigasi Cepat - ECO-AIMS Integrated Dashboard

### Struktur Dashboard Terintegrasi
Dashboard utama menggabungkan semua komponen ECO-AIMS dalam satu antarmuka yang kohesif:

```
dashboard/integrated_dashboard.py - Dashboard utama dengan 7 tab
├── Overview Tab - Ringkasan sistem dan quick actions
├── Real-Time Monitoring Tab - SOC, grid status, alerts
├── Forecasting Tab - Prediksi energi dan analisis
├── Battery Management Tab - BMS detail dan renewable integration
├── Precooling / LAEOPF Tab - Schedule, simulasi, KPI, alerts, audit
├── Settings Tab - Precooling settings (load/save/validate/reset/apply)
├── Reports Tab - Download laporan dan preview data
└── About Tab - Manual + Help/FAQ + System Info
```

### Backend Services Integration
Semua backend services terintegrasi melalui API endpoints:

```
api/ - Service layer
├── qa_scorecard_fastapi.py (port 8008) - Main optimization API
│   └── /api/precooling/* - LAEOPF Precooling Engine endpoints
│   └── /api/precooling/settings* - Precooling Settings endpoints
├── bms_api.py (port 8009) - Battery management system
├── settings_flask_api.py (port 5000) - Legacy configuration management (opsional)
├── report_api.py (port 8010) - Report generation and download
└── help_api.py (port 8011) - FAQ and documentation
```

### Database Layer
utils/energy_database.py - SQLite database untuk data historis:
- energy_data - Data generation dan consumption
- battery_data - Detail battery metrics per-sel
- system_metrics - Efficiency ratios dan performance
- alerts - System events dan notifications

### MQTT Integration
Real-time sensor data melalui MQTT broker:
- Port: 1883 (non-TLS) atau 8883 (TLS)
- Topics: ecoaims/supply/*, ecoaims/demand/*
- Adapter: ingestion/mqtt_adapter.py

## 🚀 Cara Menjalankan Sistem Terintegrasi

### 1. Start All Backend Services (5 Terminal)
```bash
# Terminal 1 - Main API
uvicorn api.qa_scorecard_fastapi:app --host 0.0.0.0 --port 8008

# Terminal 2 - BMS API
uvicorn api.bms_api:app --host 0.0.0.0 --port 8009

# Terminal 3 - Legacy Settings API (optional)
# python api/settings_flask_api.py

# Terminal 4 - Reports API
uvicorn api.report_api:app --host 0.0.0.0 --port 8010

# Terminal 5 - Help API
uvicorn api.help_api:app --host 0.0.0.0 --port 8011
```

### 2. Start Dashboard
```bash
# Terminal 6 - Integrated Dashboard
python dashboard/integrated_dashboard.py
```

### 3. Access Dashboard
Buka browser: http://localhost:8050

## 📋 Fitur Integrasi Lengkap

### Overview Tab
- System summary dan key metrics
- Quick actions untuk navigasi cepat
- Status koneksi ke semua backend services
- Battery SOC overview dengan color-coded indicators

### Real-Time Monitoring Tab
- Live SOC monitoring dengan progress bar
- Energy balance (supply vs demand)
- Grid status dan availability
- Real-time alerts dengan visual indicators
- Audio notifications untuk kondisi kritis

### Forecasting Tab
- Energy consumption forecasting 24-168 jam
- Renewable generation predictions (PV & Wind)
- Accuracy analysis vs actual data
- Interactive time range selection

### Battery Management Tab
- Detailed BMS metrics per-cell
- Protection status dan safety limits
- Renewable integration priority
- Cell balancing status
- Temperature dan voltage monitoring

### Reports Tab
- Generate energy reports (CSV/JSON/PDF)
- Multiple report templates:
  - Energy Generation & Consumption
  - Battery Performance
  - System Summary
  - Efficiency Analysis
- Download reports dengan satu klik
- Preview data 24 jam terakhir

### About Tab
About tab memuat:
- Manual Operator dan Manual Peneliti
- Help/FAQ dan troubleshooting singkat
- System information (API endpoints, version)
- Frequently Asked Questions
- Getting started guide
- Troubleshooting guide
- API reference documentation
- System information dan version details

## 🔧 Konfigurasi Battery Management

### Battery Constraints (Health-Conscious)
- SOC Range: 15% - 85% (updated dari 20-80%)
- Cell Voltage: 3.0V - 4.2V per cell
- Temperature: 5°C - 45°C
- Max Current: 50A charge/discharge
- Balancing: Passive (100mA per 100mV delta)

### Renewable Priority Strategy
1. Solar PV generation
2. Wind Turbine generation  
3. Battery storage (15-85% SOC)
4. Grid import sebagai backup

### Alert System Integration
- SOC < 15%: Critical red alert + audio
- SOC > 85%: Warning orange alert
- Grid failure: Critical system alert
- High grid cost: Economic warning
- Renewable deficit: Yellow caution alert

## 📊 API Endpoints Integration

### Dashboard → Backend Communication
```python
# Energy optimization
requests.post("http://127.0.0.1:8008/optimize", json=payload)

# Alert checking
requests.post("http://127.0.0.1:8008/dashboard/alerts/check", json=alert_payload)

# Battery management
requests.post("http://127.0.0.1:8009/bms/measurement", json=bms_payload)
requests.post("http://127.0.0.1:8009/bms/integrate-renewable", json=renewable_payload)

# Report generation
requests.post("http://127.0.0.1:8010/reports/generate", json=report_request)

# FAQ dan help
requests.get("http://127.0.0.1:8011/help/faq?category=battery")
requests.post("http://127.0.0.1:8011/help/search", json={"query": "SOC interpretation"})
```

## 🧪 Testing Terintegrasi

### Unit Tests
```bash
# Test semua modul
pytest tests/ -v

# Test specific components
pytest tests/test_battery.py -v          # Battery simulation
pytest tests/test_bms_backend.py -v     # BMS backend
pytest tests/test_alerts.py -v          # Alert system
pytest tests/test_config.py -v           # Configuration
```

### Integration Tests
```bash
# Test API endpoints
curl -X POST http://127.0.0.1:8008/optimize -H "Content-Type: application/json" -d '{"renewable_energy_avail": 100, "demand_energy": 150, "battery_SOC": 0.6, "grid_energy_avail": 100, "priority": "renewable"}'

# Test BMS endpoint
curl -X POST http://127.0.0.1:8009/bms/status -H "Content-Type: application/json" -d '{"pack_voltage": 48.0, "pack_current": 10.0, "pack_temp": 25.0, "cell_voltages": [3.7, 3.7, ...], "cell_temps": [25.0, 25.0, ...]}'

# Test report generation
curl -X POST http://127.0.0.1:8010/reports/generate -H "Content-Type: application/json" -d '{"start_date": "2024-01-01", "end_date": "2024-01-07", "report_type": "energy", "format": "csv"}'
```

## 🔍 Troubleshooting Terintegrasi

### Dashboard tidak load
1. Cek semua backend services running di port yang benar
2. Verifikasi tidak ada port conflicts
3. Check browser console untuk JavaScript errors
4. Pastikan semua dependencies terinstall

### No real-time data updates
1. Cek interval component di dashboard
2. Verifikasi API endpoints responsive
3. Check network tab di browser dev tools
4. Pastikan CORS configuration benar

### Battery alerts not working
1. Cek BMS API running di port 8009
2. Verifikasi SOC dalam range 15-85%
3. Check alert manager configuration
4. Pastikan audio file tersedia di assets/

### Reports not generating
1. Cek Reports API di port 8010
2. Verifikasi output directory permissions
3. Check date format (ISO8601)
4. Pastikan database connection OK

### MQTT connection issues
1. Cek MQTT broker running di port 1883/8883
2. Verifikasi topic structure benar
3. Check payload format JSON
4. Pastikan network connectivity OK

## 📚 Dokumentasi Tambahan
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) - Arsitektur sistem
- [docs/BATTERY_MANAGEMENT.md](docs/BATTERY_MANAGEMENT.md) - Detail BMS
- [docs/INTEGRATED_DASHBOARD.md](docs/INTEGRATED_DASHBOARD.md) - Panduan dashboard
- [CONTRIBUTING.md](CONTRIBUTING.md) - Panduan kontribusi
- [Makefile](Makefile) - Task runner untuk development
