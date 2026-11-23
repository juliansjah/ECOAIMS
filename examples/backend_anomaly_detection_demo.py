"""
Demo: Backend Anomaly Detection Feature
Mendemonstrasikan fitur deteksi anomali yang terintegrasi dengan demand_engine.

Fitur ini mengikuti arsitektur modular:
- backend/demand_engine.py: Pusat logika prediksi
- backend/schemas/demand_response_schema.py: Standar kontrak data (Pydantic)
- backend/anomaly_detector.py: Modul deteksi anomali
- models/demand_manifest.json: Manifes model
"""

import sys
import json
from pathlib import Path

# Tambahkan root directory ke sys.path
root_dir = Path(__file__).parent.parent
sys.path.insert(0, str(root_dir))

from backend.demand_engine import get_demand_forecast
from backend.anomaly_detector import detect_anomaly


def print_section(title):
    """Helper untuk mencetak section header"""
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def demo_basic_forecast():
    """Demo 1: Prediksi dasar tanpa anomali"""
    print_section("Demo 1: Prediksi Demand Dasar (Tanpa Anomali)")
    
    try:
        result = get_demand_forecast(
            model_id='model_08',  # CNN-LSTM
            anomaly_check=True,
            anomaly_method='zscore'
        )
        
        print(f"\n✅ Model: {result['model_metadata']['name']}")
        print(f"   MAPE: {result['model_metadata']['mape']}%")
        print(f"   Inference Time: {result['model_metadata']['inference_time']}ms")
        print(f"\n📊 Prediksi:")
        for i, (time, load) in enumerate(zip(result['timestamp'], result['predicted_load'])):
            print(f"   {time}: {load} kW (Violation: {result['constraint_violation_flag'][i]})")
        
        print(f"\n🔍 Anomaly Detection:")
        print(f"   Detected: {result['anomaly_detected']}")
        if result['anomaly_details']:
            print(f"   Details: {json.dumps(result['anomaly_details'], indent=6)}")
        else:
            print(f"   Details: None (Data normal)")
            
    except Exception as e:
        print(f"❌ Error: {str(e)}")


def demo_anomaly_detection_zscore():
    """Demo 2: Deteksi anomali menggunakan Z-Score"""
    print_section("Demo 2: Deteksi Anomali dengan Z-Score")
    
    # Data dengan anomali yang jelas
    normal_data = [150.5, 155.2, 152.8, 148.9, 151.3]
    anomaly_data = [150.5, 155.2, 500.0, 148.9, 151.3]  # 500.0 adalah anomali
    
    print("\n📈 Data Normal:")
    print(f"   {normal_data}")
    result_normal = detect_anomaly(normal_data, method='zscore', threshold=3.0)
    print(f"   Anomaly Detected: {result_normal['anomaly_detected']}")
    print(f"   Statistics: Mean={result_normal['statistics']['mean']:.2f}, "
          f"Std={result_normal['statistics']['std']:.2f}")
    
    print("\n📈 Data dengan Anomali:")
    print(f"   {anomaly_data}")
    result_anomaly = detect_anomaly(anomaly_data, method='zscore', threshold=3.0)
    print(f"   Anomaly Detected: ✅ {result_anomaly['anomaly_detected']}")
    if result_anomaly['anomaly_detected']:
        print(f"   Anomaly Indices: {result_anomaly['anomaly_indices']}")
        print(f"   Anomaly Values: {result_anomaly['anomaly_values']}")
        print(f"   Max Z-Score: {result_anomaly['statistics']['max_zscore']:.2f}")


def demo_anomaly_detection_iqr():
    """Demo 3: Deteksi anomali menggunakan IQR"""
    print_section("Demo 3: Deteksi Anomali dengan IQR (Interquartile Range)")
    
    # Data dengan outlier ekstrem
    data_with_outliers = [100, 105, 102, 98, 103, 101, 99, 500, 97, 104]
    
    print("\n📈 Data dengan Outlier:")
    print(f"   {data_with_outliers}")
    
    result = detect_anomaly(data_with_outliers, method='iqr', threshold=1.5)
    
    print(f"\n🔍 Hasil Deteksi (IQR Method):")
    print(f"   Anomaly Detected: ✅ {result['anomaly_detected']}")
    if result['anomaly_detected']:
        print(f"   Anomaly Indices: {result['anomaly_indices']}")
        print(f"   Anomaly Values: {result['anomaly_values']}")
        print(f"\n   Statistik IQR:")
        print(f"     Q1 (25th percentile): {result['statistics']['Q1']:.2f}")
        print(f"     Q3 (75th percentile): {result['statistics']['Q3']:.2f}")
        print(f"     IQR: {result['statistics']['IQR']:.2f}")
        print(f"     Lower Bound: {result['statistics']['lower_bound']:.2f}")
        print(f"     Upper Bound: {result['statistics']['upper_bound']:.2f}")


def demo_pydantic_validation():
    """Demo 4: Validasi input menggunakan Pydantic"""
    print_section("Demo 4: Validasi Input dengan Pydantic")
    
    print("\n✅ Test 1: Data Valid")
    try:
        result = detect_anomaly([100.0, 105.0, 102.0], method='zscore')
        print(f"   Success: Anomaly detected = {result['anomaly_detected']}")
    except Exception as e:
        print(f"   Error: {str(e)}")
    
    print("\n❌ Test 2: Data Negatif (Tidak Valid)")
    try:
        result = detect_anomaly([100.0, -50.0, 102.0], method='zscore')
        print(f"   Success: {result}")
    except ValueError as e:
        print(f"   ✅ Validation Error Caught: {str(e)}")
    
    print("\n❌ Test 3: Method Tidak Valid")
    try:
        result = detect_anomaly([100.0, 105.0, 102.0], method='invalid_method')
        print(f"   Success: {result}")
    except ValueError as e:
        print(f"   ✅ Validation Error Caught: {str(e)}")
    
    print("\n❌ Test 4: Data Terlalu Sedikit")
    try:
        result = detect_anomaly([100.0], method='zscore')
        print(f"   Success: {result}")
    except ValueError as e:
        print(f"   ✅ Validation Error Caught: {str(e)}")


def demo_multiple_models():
    """Demo 5: Testing dengan berbagai model"""
    print_section("Demo 5: Testing Berbagai Model dari Manifest")
    
    model_ids = ['model_01', 'model_05', 'model_08', 'model_12']
    
    for model_id in model_ids:
        try:
            result = get_demand_forecast(
                model_id=model_id,
                anomaly_check=True
            )
            print(f"\n✅ {model_id}: {result['model_metadata']['name']}")
            print(f"   MAPE: {result['model_metadata']['mape']}%")
            print(f"   Anomaly: {result['anomaly_detected']}")
        except Exception as e:
            print(f"\n❌ {model_id}: Error - {str(e)}")


def demo_integration_complete():
    """Demo 6: Integrasi lengkap dengan output JSON"""
    print_section("Demo 6: Output JSON untuk Frontend")
    
    result = get_demand_forecast(
        model_id='model_12',  # Hybrid-Cascade
        anomaly_check=True,
        anomaly_method='zscore',
        anomaly_threshold=3.0
    )
    
    print("\n📤 JSON Response (Siap dikirim ke Frontend):")
    print(json.dumps(result, indent=2))
    
    print("\n✅ Schema Validation:")
    print(f"   - timestamp: {len(result['timestamp'])} items")
    print(f"   - predicted_load: {len(result['predicted_load'])} items")
    print(f"   - constraint_violation_flag: {len(result['constraint_violation_flag'])} items")
    print(f"   - model_metadata: {list(result['model_metadata'].keys())}")
    print(f"   - anomaly_detected: {result['anomaly_detected']}")
    print(f"   - anomaly_details: {'Present' if result['anomaly_details'] else 'None'}")


def main():
    """Main function untuk menjalankan semua demo"""
    print("\n" + "█" * 70)
    print("█" + " " * 68 + "█")
    print("█" + "  DEMO: Backend Anomaly Detection Feature".center(68) + "█")
    print("█" + "  Arsitektur Modular dengan Pydantic Validation".center(68) + "█")
    print("█" + " " * 68 + "█")
    print("█" * 70)
    
    try:
        # Jalankan semua demo
        demo_basic_forecast()
        demo_anomaly_detection_zscore()
        demo_anomaly_detection_iqr()
        demo_pydantic_validation()
        demo_multiple_models()
        demo_integration_complete()
        
        # Summary
        print_section("Summary & Kesimpulan")
        print("\n✅ Fitur yang telah diimplementasikan:")
        print("   1. ✅ DemandResponseSchema dengan Pydantic validation")
        print("   2. ✅ Anomaly detection dengan Z-Score method")
        print("   3. ✅ Anomaly detection dengan IQR method")
        print("   4. ✅ Integrasi ke demand_engine.py")
        print("   5. ✅ Validasi input menggunakan Pydantic")
        print("   6. ✅ Output JSON konsisten untuk frontend")
        print("   7. ✅ Error handling yang robust")
        
        print("\n📁 Struktur File yang Dibuat:")
        print("   - backend/schemas/demand_response_schema.py")
        print("   - backend/anomaly_detector.py")
        print("   - backend/demand_engine.py (updated)")
        print("   - examples/backend_anomaly_detection_demo.py")
        
        print("\n🎯 Cara Penggunaan:")
        print("   from backend.demand_engine import get_demand_forecast")
        print("   result = get_demand_forecast('model_08', anomaly_check=True)")
        print("   print(result['anomaly_detected'])")
        
        print("\n" + "=" * 70)
        print("  Demo Selesai! ✅")
        print("=" * 70 + "\n")
        
    except Exception as e:
        print(f"\n❌ Error during demo execution: {str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
