"""
Anomaly Detector Module
Mendeteksi anomali/outlier pada data beban listrik menggunakan metode statistik.
"""
from typing import List, Dict, Any, Tuple
import numpy as np
from pydantic import BaseModel, Field, field_validator


class AnomalyDetectionInput(BaseModel):
    """
    Schema untuk validasi input data anomaly detection menggunakan Pydantic.
    """
    data: List[float] = Field(
        ..., 
        description="Data beban listrik yang akan dideteksi anomali",
        min_length=3
    )
    method: str = Field(
        default="zscore",
        description="Metode deteksi: 'zscore' atau 'iqr'"
    )
    threshold: float = Field(
        default=3.0,
        description="Threshold untuk Z-Score (default: 3.0) atau IQR multiplier (default: 1.5)",
        gt=0
    )

    @field_validator('method')
    @classmethod
    def validate_method(cls, v: str) -> str:
        """Validasi bahwa method hanya 'zscore' atau 'iqr'"""
        if v.lower() not in ['zscore', 'iqr']:
            raise ValueError("Method harus 'zscore' atau 'iqr'")
        return v.lower()

    @field_validator('data')
    @classmethod
    def validate_data_non_negative(cls, v: List[float]) -> List[float]:
        """Validasi bahwa data tidak boleh negatif"""
        if any(val < 0 for val in v):
            raise ValueError("Data beban listrik tidak boleh bernilai negatif")
        return v


class AnomalyDetectionResult(BaseModel):
    """
    Schema untuk hasil deteksi anomali.
    """
    anomaly_detected: bool = Field(
        ...,
        description="True jika terdeteksi anomali"
    )
    anomaly_indices: List[int] = Field(
        default_factory=list,
        description="Indeks data yang terdeteksi sebagai anomali"
    )
    anomaly_values: List[float] = Field(
        default_factory=list,
        description="Nilai data yang terdeteksi sebagai anomali"
    )
    method_used: str = Field(
        ...,
        description="Metode yang digunakan untuk deteksi"
    )
    statistics: Dict[str, float] = Field(
        default_factory=dict,
        description="Statistik tambahan (mean, std, Q1, Q3, dll)"
    )


def detect_anomaly_zscore(
    data: List[float], 
    threshold: float = 3.0
) -> Tuple[List[int], List[float], Dict[str, float]]:
    """
    Deteksi anomali menggunakan metode Z-Score.
    
    Z-Score mengukur seberapa jauh suatu nilai dari mean dalam satuan standar deviasi.
    Jika |z-score| > threshold, maka dianggap anomali.
    
    Args:
        data: List data beban listrik
        threshold: Threshold Z-Score (default: 3.0)
    
    Returns:
        Tuple berisi (anomaly_indices, anomaly_values, statistics)
    """
    arr = np.array(data)
    mean = np.mean(arr)
    std = np.std(arr)
    
    # Hindari division by zero
    if std == 0:
        return [], [], {"mean": float(mean), "std": float(std)}
    
    # Hitung Z-Score untuk setiap data point
    z_scores = np.abs((arr - mean) / std)
    
    # Identifikasi anomali
    anomaly_mask = z_scores > threshold
    anomaly_indices = np.where(anomaly_mask)[0].tolist()
    anomaly_values = arr[anomaly_mask].tolist()
    
    statistics = {
        "mean": float(mean),
        "std": float(std),
        "min_zscore": float(np.min(z_scores)),
        "max_zscore": float(np.max(z_scores))
    }
    
    return anomaly_indices, anomaly_values, statistics


def detect_anomaly_iqr(
    data: List[float], 
    multiplier: float = 1.5
) -> Tuple[List[int], List[float], Dict[str, float]]:
    """
    Deteksi anomali menggunakan metode IQR (Interquartile Range).
    
    IQR = Q3 - Q1
    Outlier: nilai < Q1 - multiplier*IQR atau nilai > Q3 + multiplier*IQR
    
    Args:
        data: List data beban listrik
        multiplier: Multiplier untuk IQR (default: 1.5)
    
    Returns:
        Tuple berisi (anomaly_indices, anomaly_values, statistics)
    """
    arr = np.array(data)
    q1 = np.percentile(arr, 25)
    q3 = np.percentile(arr, 75)
    iqr = q3 - q1
    
    # Hitung batas bawah dan atas
    lower_bound = q1 - multiplier * iqr
    upper_bound = q3 + multiplier * iqr
    
    # Identifikasi anomali
    anomaly_mask = (arr < lower_bound) | (arr > upper_bound)
    anomaly_indices = np.where(anomaly_mask)[0].tolist()
    anomaly_values = arr[anomaly_mask].tolist()
    
    statistics = {
        "Q1": float(q1),
        "Q3": float(q3),
        "IQR": float(iqr),
        "lower_bound": float(lower_bound),
        "upper_bound": float(upper_bound)
    }
    
    return anomaly_indices, anomaly_values, statistics


def detect_anomaly(
    data: List[float],
    method: str = "zscore",
    threshold: float = 3.0
) -> Dict[str, Any]:
    """
    Fungsi utama untuk deteksi anomali dengan validasi input menggunakan Pydantic.
    
    Args:
        data: List data beban listrik
        method: Metode deteksi ('zscore' atau 'iqr')
        threshold: Threshold untuk Z-Score atau multiplier untuk IQR
    
    Returns:
        Dictionary hasil deteksi anomali yang sudah tervalidasi
    
    Raises:
        ValueError: Jika input tidak valid
    
    Example:
        >>> result = detect_anomaly([100, 105, 102, 500, 98], method="zscore", threshold=3.0)
        >>> print(result)
        {
            'anomaly_detected': True,
            'anomaly_indices': [3],
            'anomaly_values': [500],
            'method_used': 'zscore',
            'statistics': {...}
        }
    """
    # Validasi input menggunakan Pydantic
    validated_input = AnomalyDetectionInput(
        data=data,
        method=method,
        threshold=threshold
    )
    
    # Pilih metode deteksi
    if validated_input.method == "zscore":
        anomaly_indices, anomaly_values, statistics = detect_anomaly_zscore(
            validated_input.data, 
            validated_input.threshold
        )
    else:  # iqr
        anomaly_indices, anomaly_values, statistics = detect_anomaly_iqr(
            validated_input.data, 
            validated_input.threshold
        )
    
    # Buat result dan validasi dengan Pydantic
    result = AnomalyDetectionResult(
        anomaly_detected=len(anomaly_indices) > 0,
        anomaly_indices=anomaly_indices,
        anomaly_values=anomaly_values,
        method_used=validated_input.method,
        statistics=statistics
    )
    
    return result.dict()


# Fungsi helper untuk backward compatibility
def check_data_quality(data: List[float], method: str = "zscore") -> bool:
    """
    Fungsi sederhana untuk mengecek apakah data berkualitas baik (tanpa anomali).
    
    Args:
        data: List data beban listrik
        method: Metode deteksi ('zscore' atau 'iqr')
    
    Returns:
        True jika data berkualitas baik (tidak ada anomali), False jika ada anomali
    """
    result = detect_anomaly(data, method=method)
    return not result['anomaly_detected']
