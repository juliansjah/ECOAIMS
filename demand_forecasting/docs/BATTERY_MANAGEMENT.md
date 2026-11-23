## 🔋 Daftar Skrip Manajemen Battery & BMS

Sistem ini memiliki beberapa skrip yang mengelola, mengatur, dan manajemen battery:

### 1. Battery Simulation (`battery/simulation.py`)
- **Fungsi**: Simulasi State of Charge (SoC) dan strategi health-conscious
- **Batasan SOC**: 15% minimum, 85% maximum (sebelumnya 20%-80%)
- **Fitur**: 7 skenario keputusan otomatis, integrasi renewable energy
- **Penggunaan**: Dipanggil oleh dashboard dan pipeline optimasi

### 2. BMS Backend (`battery/bms_backend.py`)
- **Fungsi**: Battery Management System lengkap dengan monitoring per-sel
- **Batasan**: 
  - SOC: 15% minimum, 85% maximum
  - Tegangan per sel: 3.0V - 4.2V
  - Arus maksimal: 50A charge/discharge
  - Suhu: 5°C - 45°C
- **Fitur**: Balancing sel, proteksi multi-layer, logging JSON

### 3. BMS API (`api/bms_api.py`)
- **Fungsi**: REST API untuk BMS backend
- **Endpoint**:
  - `POST /bms/measurement` - Update data sensor
  - `POST /bms/integrate-renewable` - Integrasi PV/Wind
  - `GET /bms/status` - Status proteksi & SOC
  - `GET /bms/export-log` - Export log file
- **Port**: 8009

### 4. Battery Simulation Script (`scripts/battery_simulation.py`)
- **Fungsi**: CLI untuk simulasi battery standalone
- **Parameter**: Kapasitas, SOC awal, efisiensi, batasan SOC
- **Output**: Grafik SoC, energy balance, statistik penggunaan

### 5. Dashboard Integration
- **Monitoring Tab**: Real-time SOC display dengan progress bar
- **Alert System**: Notifikasi visual/audio saat SOC < 15% atau > 85%
- **Forecasting Tab**: Prediksi penggunaan battery berdasarkan forecast

### 6. Optimizer Integration (`optimizer/adaptive_control.py`)
- **Fungsi**: Optimasi dispatch energy dengan mempertimbangkan batasan battery
- **Kontrol**: Battery constraints sebagai constraint dalam optimasi
- **Priority**: Renewable first, battery second, grid last

### 7. Integrated Dashboard (`dashboard/integrated_dashboard.py`)
- **Fungsi**: Dashboard utama yang mengintegrasikan semua komponen
- **Tab**: Overview, Monitoring, Forecasting, Battery, Reports, Help
- **Fitur**: Real-time monitoring, battery management, reporting, FAQ

### 8. Report API (`api/report_api.py`)
- **Fungsi**: Generate laporan energi dan battery
- **Format**: CSV, JSON, PDF
- **Tipe**: Energy, Battery, Summary, Efficiency
- **Port**: 8010

### 9. Help API (`api/help_api.py`)
- **Fungsi**: FAQ dan dokumentasi sistem
- **Fitur**: Search, categories, troubleshooting, API reference
- **Port**: 8011

### 10. Energy Database (`utils/energy_database.py`)
- **Fungsi**: Penyimpanan data historis energi dan battery
- **Database**: SQLite dengan tabel energy_data, battery_data, system_metrics, alerts
- **Fitur**: Auto-cleanup data > 90 hari

### Update Batasan SOC
Semua skrip battery telah diperbarui untuk menggunakan batasan yang lebih ketat:
- **Discharge Limit**: Battery tidak boleh turun di bawah 15% SOC
- **Charge Limit**: Battery tidak boleh diisi melebihi 85% SOC
- **Rasio Keamanan**: Memberikan margin 15% di kedua arah untuk umur baterai yang lebih panjang

### Cara Penggunaan
```bash
# Jalankan BMS API
uvicorn api.bms_api:app --host 0.0.0.0 --port 8009

# Jalankan simulasi battery
python scripts/battery_simulation.py --battery-capacity 20 --soc-min 0.15 --soc-max 0.85

# Jalankan dashboard terintegrasi
python dashboard/integrated_dashboard.py

# Generate laporan
python api/report_api.py

# Jalankan help API
python api/help_api.py
```

### Testing
```bash
# Test BMS backend
pytest tests/test_bms_backend.py -v

# Test battery simulation
pytest tests/test_battery.py -v

# Test integrated dashboard
pytest tests/test_integrated_dashboard.py -v
```