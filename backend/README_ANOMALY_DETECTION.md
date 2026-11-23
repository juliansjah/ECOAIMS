# Backend Anomaly Detection Feature

## 📋 Overview

Fitur **Anomaly Detection** terintegrasi dengan backend untuk mendeteksi data beban listrik yang tidak wajar (outlier) sebelum data diproses oleh sistem prediksi. Fitur ini dibangun dengan arsitektur modular mengikuti standar proyek ECOAIMS.

## 🏗️ Arsitektur

```
backend/
├── demand_engine.py                 # Pusat logika prediksi dengan anomaly check
├── anomaly_detector.py              # Module deteksi anomali (Z-Score & IQR)
└── schemas/
    └── demand_response_schema.py    # Pydantic schema untuk validasi output
```

## ✨ Fitur Utama

1. **Deteksi Anomali dengan Z-Score**
   - Mengukur deviasi dari mean dalam satuan standar deviasi
   - Threshold default: 3.0 (configurable)
   - Cocok untuk distribusi normal

2. **Deteksi Anomali dengan IQR (Interquartile Range)**
   - Menggunakan Q1, Q3, dan IQR untuk mendeteksi outlier
   - Multiplier default: 1.5 (configurable)
   - Lebih robust terhadap outlier ekstrem

3. **Validasi Input dengan Pydantic**
   - Memastikan data input valid (non-negatif, minimal 3 data points)
   - Method validation ('zscore' atau 'iqr')
   - Threshold validation (harus > 0)

4. **Output JSON Konsisten**
   - Schema standar untuk frontend
   - Include metadata anomali jika terdeteksi
   - Error handling yang robust

## 📦 Dependencies

```python
from backend.demand_engine import get_demand_forecast
from backend.anomaly_detector import detect_anomaly
from backend.schemas.demand_response_schema import DemandResponseSchema
```

## 🚀 Cara Penggunaan

### 1. Basic Usage - Prediksi dengan Anomaly Check

```python
from backend.demand_engine import get_demand_forecast

# Prediksi dengan anomaly detection (default: Z-Score)
result = get_demand_forecast(
    model_id='model_08',
    anomaly_check=True
)

print(f"Anomaly Detected: {result['anomaly_detected']}")
print(f"Predicted Load: {result['predicted_load']}")
```

### 2. Custom Anomaly Method - Menggunakan IQR

```python
result = get_demand_forecast(
    model_id='model_12',
    anomaly_check=True,
    anomaly_method='iqr',
    anomaly_threshold=1.5  # IQR multiplier
)

if result['anomaly_detected']:
    print("⚠️ Anomali terdeteksi!")
    print(f"Details: {result['anomaly_details']}")
```

### 3. Direct Anomaly Detection - Tanpa Prediksi

```python
from backend.anomaly_detector import detect_anomaly

# Data beban listrik
load_data = [150.5, 155.2, 500.0, 148.9, 151.3]

# Deteksi dengan Z-Score
result = detect_anomaly(load_data, method='zscore', threshold=3.0)

print(f"Anomaly Detected: {result['anomaly_detected']}")
print(f"Anomaly Indices: {result['anomaly_indices']}")
print(f"Anomaly Values: {result['anomaly_values']}")
print(f"Statistics: {result['statistics']}")
```

### 4. Validasi Data Quality

```python
from backend.anomaly_detector import check_data_quality

data = [100, 105, 102, 98, 103]
is_good = check_data_quality(data, method='zscore')

if is_good:
    print("✅ Data berkualitas baik")
else:
    print("❌ Data mengandung anomali")
```

## 📊 Response Schema

### DemandResponseSchema

```json
{
  "timestamp": ["2026-05-28 20:00", "2026-05-28 20:05"],
  "predicted_load": [150.5, 155.2],
  "constraint_violation_flag": [false, true],
  "model_metadata": {
    "name": "CNN-LSTM",
    "mape": 5.5,
    "inference_time": 18.2
  },
  "anomaly_detected": false,
  "anomaly_details": null
}
```

### Anomaly Details (Jika terdeteksi)

```json
{
  "anomaly_detected": true,
  "anomaly_indices": [2],
  "anomaly_values": [500.0],
  "method_used": "zscore",
  "statistics": {
    "mean": 221.12,
    "std": 155.67,
    "min_zscore": 0.02,
    "max_zscore": 1.79
  }
}
```

## 🔧 Configuration

### Parameter `get_demand_forecast()`

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `model_id` | str | **Required** | ID model dari manifest |
| `anomaly_check` | bool | `True` | Aktifkan deteksi anomali |
| `anomaly_method` | str | `'zscore'` | Method: 'zscore' atau 'iqr' |
| `anomaly_threshold` | float | `3.0` | Threshold untuk deteksi |

### Parameter `detect_anomaly()`

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `data` | List[float] | **Required** | Data beban listrik (min 3 items) |
| `method` | str | `'zscore'` | Method: 'zscore' atau 'iqr' |
| `threshold` | float | `3.0` | Threshold/multiplier |

## 📈 Metode Deteksi

### Z-Score Method

**Formula:**
```
z = (x - μ) / σ
```

Dimana:
- `x` = nilai data
- `μ` = mean
- `σ` = standard deviation

**Kriteria Anomali:**
```
|z| > threshold (default: 3.0)
```

**Kelebihan:**
- Sederhana dan cepat
- Bekerja baik untuk distribusi normal

**Kekurangan:**
- Sensitif terhadap outlier ekstrem
- Kurang efektif untuk distribusi skewed

### IQR Method

**Formula:**
```
IQR = Q3 - Q1
Lower Bound = Q1 - multiplier × IQR
Upper Bound = Q3 + multiplier × IQR
```

**Kriteria Anomali:**
```
x < Lower Bound OR x > Upper Bound
```

**Kelebihan:**
- Robust terhadap outlier
- Tidak mengasumsikan distribusi normal

**Kekurangan:**
- Membutuhkan lebih banyak data
- Kurang sensitif untuk outlier moderat

## ⚠️ Error Handling

### Validation Errors

```python
from pydantic import ValidationError

try:
    result = detect_anomaly([-50.0, 100.0], method='zscore')
except ValidationError as e:
    print(f"Validation Error: {e}")
    # Output: Data beban listrik tidak boleh bernilai negatif
```

### Method Tidak Valid

```python
try:
    result = detect_anomaly([100, 105, 102], method='invalid')
except ValidationError as e:
    print(f"Error: {e}")
    # Output: Method harus 'zscore' atau 'iqr'
```

### Data Terlalu Sedikit

```python
try:
    result = detect_anomaly([100.0])  # Hanya 1 data point
except ValidationError as e:
    print(f"Error: {e}")
    # Output: List should have at least 3 items
```

## 🧪 Testing

Jalankan demo untuk testing lengkap:

```bash
python examples/backend_anomaly_detection_demo.py
```

Demo mencakup:
1. ✅ Prediksi demand dasar
2. ✅ Deteksi anomali Z-Score
3. ✅ Deteksi anomali IQR
4. ✅ Validasi input Pydantic
5. ✅ Testing berbagai model
6. ✅ Output JSON untuk frontend

## 📝 Best Practices

### 1. Pilih Method yang Tepat

```python
# Untuk data yang terdistribusi normal
result = get_demand_forecast(
    model_id='model_08',
    anomaly_method='zscore',
    anomaly_threshold=3.0
)

# Untuk data dengan outlier ekstrem
result = get_demand_forecast(
    model_id='model_08',
    anomaly_method='iqr',
    anomaly_threshold=1.5
)
```

### 2. Adjust Threshold Sesuai Kebutuhan

```python
# Strict detection (lebih sensitif)
result = detect_anomaly(data, method='zscore', threshold=2.0)

# Loose detection (kurang sensitif)
result = detect_anomaly(data, method='zscore', threshold=4.0)
```

### 3. Handle Anomaly Detection Failures

```python
try:
    result = get_demand_forecast(
        model_id='model_08',
        anomaly_check=True
    )
    
    if result['anomaly_detected']:
        # Ambil tindakan untuk data anomali
        log_anomaly(result['anomaly_details'])
        send_alert()
        
except Exception as e:
    # Fallback: lanjutkan tanpa anomaly check
    result = get_demand_forecast(
        model_id='model_08',
        anomaly_check=False
    )
```

## 🔍 Integration dengan Sistem Lain

### API Endpoint (FastAPI Example)

```python
from fastapi import FastAPI, HTTPException
from backend.demand_engine import get_demand_forecast

app = FastAPI()

@app.get("/api/demand/forecast/{model_id}")
async def get_forecast(
    model_id: str,
    anomaly_check: bool = True,
    anomaly_method: str = "zscore"
):
    try:
        result = get_demand_forecast(
            model_id=model_id,
            anomaly_check=anomaly_check,
            anomaly_method=anomaly_method
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
```

### Frontend Integration

```javascript
// Fetch forecast dengan anomaly detection
fetch('/api/demand/forecast/model_08?anomaly_check=true&anomaly_method=zscore')
  .then(response => response.json())
  .then(data => {
    if (data.anomaly_detected) {
      showWarning('Anomali terdeteksi!');
      displayAnomalyDetails(data.anomaly_details);
    }
    displayForecast(data.predicted_load);
  });
```

## 📚 References

1. **Z-Score:** [Statistical Outlier Detection](https://en.wikipedia.org/wiki/Standard_score)
2. **IQR Method:** [Interquartile Range](https://en.wikipedia.org/wiki/Interquartile_range)
3. **Pydantic V2:** [Data Validation](https://docs.pydantic.dev/latest/)

## 🤝 Contributing

Untuk menambahkan metode deteksi anomali baru:

1. Tambahkan fungsi deteksi di `backend/anomaly_detector.py`
2. Update `AnomalyDetectionInput.validate_method()` untuk method baru
3. Tambahkan ke `detect_anomaly()` function
4. Update dokumentasi dan test

## 📄 License

Part of ECOAIMS Advanced Backend v-4 Project

---

**Dibuat:** 28 Mei 2026  
**Last Updated:** 28 Mei 2026  
**Version:** 1.0.0
