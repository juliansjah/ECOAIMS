"""
ECOAIMS — Phase 1 Backend Verification Tests
=============================================

Comprehensive test suite untuk memverifikasi semua komponen backend Fase 1:
  - demand_engine.py (Factory + 12 models)
  - anomaly_detector.py (Z-score & IQR)
  - demand_response_schema.py (Pydantic validation)
  - simulation_trigger.py (Stress testing)
  - demand_manifest.json (Model registry)

Jalankan dengan: python tests/test_phase1_verification.py
"""
from __future__ import annotations

import sys
import os
import json
from datetime import datetime
from typing import Dict, Any, List

# Add project root to path
_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT_DIR)

# Import komponen yang akan ditest
from backend.demand_engine import (
    load_manifest,
    get_manifest_meta,
    get_demand_forecast,
    DemandModelFactory,
)
from backend.anomaly_detector import (
    detect_anomaly,
    detect_anomaly_zscore,
    detect_anomaly_iqr,
    check_data_quality,
)
from backend.schemas.demand_response_schema import (
    DemandResponseSchema,
    ModelMetadata,
    AnomalyDetail,
    ConstraintStatus,
)
from backend.simulation_trigger import (
    run_stress_test,
    STRESS_SCENARIOS,
)

# ══════════════════════════════════════════════════════════════════════════════
# Test Results Tracker
# ══════════════════════════════════════════════════════════════════════════════

class TestResults:
    """Class untuk tracking hasil test."""
    
    def __init__(self):
        self.total = 0
        self.passed = 0
        self.failed = 0
        self.errors: List[str] = []
        self.test_details: List[Dict[str, Any]] = []
    
    def add_test(self, test_name: str, passed: bool, message: str = ""):
        """Record test result."""
        self.total += 1
        if passed:
            self.passed += 1
            status = "✅ PASS"
        else:
            self.failed += 1
            status = "❌ FAIL"
            self.errors.append(f"{test_name}: {message}")
        
        self.test_details.append({
            "test": test_name,
            "status": status,
            "message": message,
        })
        print(f"{status} | {test_name}")
        if message and not passed:
            print(f"     └─ {message}")
    
    def get_summary(self) -> str:
        """Generate summary report."""
        pass_rate = (self.passed / self.total * 100) if self.total > 0 else 0
        return f"""
╔══════════════════════════════════════════════════════════════════╗
║              PHASE 1 VERIFICATION TEST SUMMARY                   ║
╚══════════════════════════════════════════════════════════════════╝

Total Tests:  {self.total}
Passed:       {self.passed} ({pass_rate:.1f}%)
Failed:       {self.failed}

Status: {'✅ ALL TESTS PASSED' if self.failed == 0 else '❌ SOME TESTS FAILED'}
"""


results = TestResults()


# ══════════════════════════════════════════════════════════════════════════════
# Test Suite 1: Manifest & Configuration
# ══════════════════════════════════════════════════════════════════════════════

def test_manifest_loading():
    """Test 1.1: Verifikasi manifest dapat dimuat."""
    try:
        manifest = load_manifest()
        assert isinstance(manifest, list), "Manifest harus berupa list"
        assert len(manifest) == 12, f"Harus ada 12 model, ditemukan {len(manifest)}"
        results.add_test("1.1 Manifest Loading", True, f"12 models loaded successfully")
    except Exception as e:
        results.add_test("1.1 Manifest Loading", False, str(e))


def test_manifest_meta():
    """Test 1.2: Verifikasi _meta block di manifest."""
    try:
        meta = get_manifest_meta()
        assert "version" in meta, "_meta harus memiliki field 'version'"
        assert "constraint_capacity_kw" in meta, "_meta harus memiliki 'constraint_capacity_kw'"
        assert meta["constraint_capacity_kw"] == 280.0, "Capacity harus 280.0 kW"
        results.add_test("1.2 Manifest Metadata", True, f"Version: {meta.get('version')}")
    except Exception as e:
        results.add_test("1.2 Manifest Metadata", False, str(e))


def test_all_models_in_manifest():
    """Test 1.3: Verifikasi semua 12 model ada di manifest dengan struktur lengkap."""
    try:
        manifest = load_manifest()
        required_fields = ["id", "name", "type", "metrics", "is_production_ready", "is_hybrid"]
        
        for idx, model in enumerate(manifest, 1):
            for field in required_fields:
                assert field in model, f"Model {idx} harus memiliki field '{field}'"
            
            # Verifikasi metrics
            assert "mape" in model["metrics"], f"Model {idx} harus memiliki metrics.mape"
            assert "compliance_rate" in model["metrics"], f"Model {idx} harus memiliki metrics.compliance_rate"
        
        results.add_test("1.3 All Models Structure", True, f"All {len(manifest)} models validated")
    except Exception as e:
        results.add_test("1.3 All Models Structure", False, str(e))


# ══════════════════════════════════════════════════════════════════════════════
# Test Suite 2: Pydantic Schemas
# ══════════════════════════════════════════════════════════════════════════════

def test_model_metadata_schema():
    """Test 2.1: Validasi ModelMetadata schema."""
    try:
        metadata = ModelMetadata(
            id="model_test",
            name="Test Model",
            type="Test",
            mape=0.05,
            inference_time=0.1,
            compliance_rate=0.95,
            is_production_ready=True,
            is_hybrid=False,
            constraint_capacity_kw=280.0,
        )
        assert metadata.id == "model_test"
        assert metadata.mape == 0.05
        results.add_test("2.1 ModelMetadata Schema", True, "Schema validation OK")
    except Exception as e:
        results.add_test("2.1 ModelMetadata Schema", False, str(e))


def test_anomaly_detail_schema():
    """Test 2.2: Validasi AnomalyDetail schema."""
    try:
        anomaly = AnomalyDetail(
            anomaly_detected=True,
            anomaly_indices=[5, 10],
            anomaly_values=[500.0, 520.0],
            method_used="zscore",
            statistics={"mean": 150.0, "std": 25.0}
        )
        assert anomaly.anomaly_detected
        assert len(anomaly.anomaly_indices) == 2
        results.add_test("2.2 AnomalyDetail Schema", True, "Schema validation OK")
    except Exception as e:
        results.add_test("2.2 AnomalyDetail Schema", False, str(e))


def test_demand_response_schema():
    """Test 2.3: Validasi DemandResponseSchema dengan auto-computation."""
    try:
        metadata = ModelMetadata(
            id="model_test",
            name="Test Model",
            type="Test",
            mape=0.05,
            inference_time=0.1,
            compliance_rate=0.95,
            is_production_ready=False,
            is_hybrid=False,
        )
        
        response = DemandResponseSchema(
            model_metadata=metadata,
            timestamp=["2026-05-29T00:00:00", "2026-05-29T00:15:00", "2026-05-29T00:30:00"],
            predicted_load=[100.0, 150.0, 200.0],
            actual_load=[95.0, 155.0, 205.0],
            constraint_violation_flag=[False, False, True],
        )
        
        # Verifikasi auto-computation
        assert response.total_violations == 1, "Total violations harus 1"
        assert abs(response.compliance_rate_realtime - 0.6667) < 0.01, "Compliance rate harus ~66.67%"
        
        results.add_test("2.3 DemandResponseSchema", True, f"Auto-compute OK: {response.total_violations} violations")
    except Exception as e:
        results.add_test("2.3 DemandResponseSchema", False, str(e))


# ══════════════════════════════════════════════════════════════════════════════
# Test Suite 3: Anomaly Detector
# ══════════════════════════════════════════════════════════════════════════════

def test_anomaly_zscore():
    """Test 3.1: Deteksi anomali dengan Z-Score."""
    try:
        # Data normal dengan satu outlier
        data = [100, 105, 102, 500, 98, 103, 101]
        result = detect_anomaly(data, method="zscore", threshold=3.0)
        
        assert result["anomaly_detected"], "Harus mendeteksi anomali"
        assert len(result["anomaly_indices"]) > 0, "Harus ada indeks anomali"
        assert 500 in result["anomaly_values"], "Harus mendeteksi nilai 500 sebagai anomali"
        
        results.add_test("3.1 Anomaly Detection (Z-Score)", True, f"Detected {len(result['anomaly_indices'])} anomalies")
    except Exception as e:
        results.add_test("3.1 Anomaly Detection (Z-Score)", False, str(e))


def test_anomaly_iqr():
    """Test 3.2: Deteksi anomali dengan IQR."""
    try:
        data = [100, 105, 102, 98, 103, 101, 600]  # 600 adalah outlier
        result = detect_anomaly(data, method="iqr", threshold=1.5)
        
        assert result["anomaly_detected"], "Harus mendeteksi anomali"
        assert result["method_used"] == "iqr", "Method harus IQR"
        assert "Q1" in result["statistics"], "Harus ada statistik Q1"
        
        results.add_test("3.2 Anomaly Detection (IQR)", True, f"Detected {len(result['anomaly_indices'])} anomalies")
    except Exception as e:
        results.add_test("3.2 Anomaly Detection (IQR)", False, str(e))


def test_anomaly_no_outliers():
    """Test 3.3: Data normal tanpa anomali."""
    try:
        data = [100, 105, 102, 98, 103, 101, 99, 104]
        result = detect_anomaly(data, method="zscore", threshold=3.0)
        
        assert not result["anomaly_detected"], "Tidak boleh mendeteksi anomali pada data normal"
        assert len(result["anomaly_indices"]) == 0, "Indeks anomali harus kosong"
        
        results.add_test("3.3 Anomaly Detection (No Outliers)", True, "Correctly identified clean data")
    except Exception as e:
        results.add_test("3.3 Anomaly Detection (No Outliers)", False, str(e))


def test_check_data_quality():
    """Test 3.4: Helper function check_data_quality."""
    try:
        clean_data = [100, 105, 102, 98, 103]
        dirty_data = [100, 105, 102, 500, 98]
        
        assert check_data_quality(clean_data), "Data bersih harus return True"
        assert not check_data_quality(dirty_data), "Data dengan outlier harus return False"
        
        results.add_test("3.4 Check Data Quality", True, "Helper function works correctly")
    except Exception as e:
        results.add_test("3.4 Check Data Quality", False, str(e))


# ══════════════════════════════════════════════════════════════════════════════
# Test Suite 4: Demand Engine
# ══════════════════════════════════════════════════════════════════════════════

def test_demand_factory_initialization():
    """Test 4.1: Inisialisasi DemandModelFactory."""
    try:
        factory = DemandModelFactory()
        assert factory is not None, "Factory harus terinitialisasi"
        
        # Test lazy loading
        manifest = factory._get_manifest()
        assert len(manifest) == 12, "Manifest harus berisi 12 model"
        
        results.add_test("4.1 DemandModelFactory Init", True, "Factory initialized successfully")
    except Exception as e:
        results.add_test("4.1 DemandModelFactory Init", False, str(e))


def test_get_model_config():
    """Test 4.2: Get model configuration dari factory."""
    try:
        factory = DemandModelFactory()
        
        # Test valid model
        config = factory.get_model_config("model_01")
        assert config["id"] == "model_01", "ID harus sesuai"
        assert "metrics" in config, "Config harus memiliki metrics"
        
        # Test invalid model (harus raise error)
        try:
            factory.get_model_config("model_invalid")
            results.add_test("4.2 Get Model Config", False, "Should raise error for invalid model")
        except ValueError as ve:
            if "tidak ditemukan" in str(ve):
                results.add_test("4.2 Get Model Config", True, "Error handling OK")
            else:
                raise
    except Exception as e:
        results.add_test("4.2 Get Model Config", False, str(e))


def test_demand_forecast_model_01():
    """Test 4.3: Run forecast untuk Model 01 (ARIMA)."""
    try:
        response = get_demand_forecast("model_01", anomaly_check=True)
        
        assert "model_metadata" in response, "Response harus memiliki model_metadata"
        assert "timestamp" in response, "Response harus memiliki timestamp"
        assert "predicted_load" in response, "Response harus memiliki predicted_load"
        assert len(response["timestamp"]) == 96, "Harus ada 96 titik waktu (24 jam × 4)"
        assert response["model_metadata"]["id"] == "model_01", "Model ID harus sesuai"
        
        results.add_test("4.3 Forecast Model 01 (ARIMA)", True, f"{len(response['timestamp'])} points generated")
    except Exception as e:
        results.add_test("4.3 Forecast Model 01 (ARIMA)", False, str(e))


def test_demand_forecast_model_12_hybrid():
    """Test 4.4: Run forecast untuk Model 12 (Hybrid-Cascade dengan MILP)."""
    try:
        response = get_demand_forecast("model_12", anomaly_check=True)
        
        assert response["model_metadata"]["is_hybrid"], "Model 12 harus hybrid"
        assert response["model_metadata"]["is_production_ready"], "Model 12 harus production ready"
        
        # Model 12 dengan MILP harus memiliki compliance rate tinggi
        compliance = response["compliance_rate_realtime"]
        assert compliance >= 0.95, f"Hybrid model harus memiliki compliance >= 95%, got {compliance*100:.1f}%"
        
        results.add_test("4.4 Forecast Model 12 (Hybrid-Cascade)", True, f"Compliance: {compliance*100:.1f}%")
    except Exception as e:
        results.add_test("4.4 Forecast Model 12 (Hybrid-Cascade)", False, str(e))


def test_all_12_models_inference():
    """Test 4.5: Run inference untuk SEMUA 12 model."""
    try:
        manifest = load_manifest()
        failed_models = []
        
        for model in manifest:
            model_id = model["id"]
            try:
                response = get_demand_forecast(model_id, anomaly_check=False)
                assert len(response["timestamp"]) == 96, f"{model_id}: Harus ada 96 titik"
            except Exception as e:
                failed_models.append(f"{model_id}: {str(e)}")
        
        if failed_models:
            results.add_test("4.5 All 12 Models Inference", False, "; ".join(failed_models))
        else:
            results.add_test("4.5 All 12 Models Inference", True, "All 12 models ran successfully")
    except Exception as e:
        results.add_test("4.5 All 12 Models Inference", False, str(e))


def test_constraint_violation_detection():
    """Test 4.6: Verifikasi deteksi constraint violation."""
    try:
        # Test dengan model yang kemungkinan memiliki violations
        response = get_demand_forecast("model_01", anomaly_check=False)
        
        # Verifikasi struktur constraint data
        assert "constraint_violation_flag" in response, "Harus ada constraint_violation_flag"
        assert len(response["constraint_violation_flag"]) == len(response["timestamp"]), \
            "Panjang violation flag harus sama dengan timestamp"
        
        # Verifikasi compliance computation
        violations = response["total_violations"]
        n_points = len(response["timestamp"])
        expected_compliance = (n_points - violations) / n_points
        actual_compliance = response["compliance_rate_realtime"]
        
        assert abs(expected_compliance - actual_compliance) < 0.001, \
            "Compliance rate harus dihitung dengan benar"
        
        results.add_test("4.6 Constraint Violation Detection", True, f"{violations} violations detected")
    except Exception as e:
        results.add_test("4.6 Constraint Violation Detection", False, str(e))


# ══════════════════════════════════════════════════════════════════════════════
# Test Suite 5: Simulation & Stress Testing
# ══════════════════════════════════════════════════════════════════════════════

def test_stress_scenarios_defined():
    """Test 5.1: Verifikasi semua stress scenarios terdefinisi."""
    try:
        expected_scenarios = ["normal", "high_load", "extreme_spike", "ramp_event"]
        
        for scenario in expected_scenarios:
            assert scenario in STRESS_SCENARIOS, f"Scenario '{scenario}' harus ada"
            s = STRESS_SCENARIOS[scenario]
            assert "description" in s, f"{scenario} harus memiliki description"
            assert "peak_multiplier" in s, f"{scenario} harus memiliki peak_multiplier"
        
        results.add_test("5.1 Stress Scenarios Definition", True, f"{len(STRESS_SCENARIOS)} scenarios defined")
    except Exception as e:
        results.add_test("5.1 Stress Scenarios Definition", False, str(e))


def test_run_single_stress_test():
    """Test 5.2: Run single stress test (normal scenario)."""
    try:
        # Run stress test untuk scenario 'normal' pada 3 model saja (untuk speed)
        test_models = ["model_01", "model_06", "model_12"]
        result = run_stress_test(
            scenario_key="normal",
            model_ids=test_models,
            write_log=False  # Jangan tulis log saat testing
        )
        
        assert "scenario" in result, "Result harus memiliki field 'scenario'"
        assert result["scenario"] == "normal", "Scenario harus 'normal'"
        assert "models" in result, "Result harus memiliki field 'models'"
        assert len(result["models"]) == 3, f"Harus ada 3 model, ditemukan {len(result['models'])}"
        
        # Verifikasi struktur per model
        for model_id in test_models:
            assert model_id in result["models"], f"{model_id} harus ada di result"
            model_result = result["models"][model_id]
            assert "compliance_rate" in model_result, f"{model_id} harus memiliki compliance_rate"
            assert "violations" in model_result, f"{model_id} harus memiliki violations"
        
        results.add_test("5.2 Single Stress Test", True, f"Tested {len(test_models)} models")
    except Exception as e:
        results.add_test("5.2 Single Stress Test", False, str(e))


def test_hybrid_model_performance():
    """Test 5.3: Verifikasi performa Model 12 (Hybrid) di stress test."""
    try:
        # Test Model 12 pada scenario 'extreme_spike'
        result = run_stress_test(
            scenario_key="extreme_spike",
            model_ids=["model_12"],
            write_log=False
        )
        
        model_12_result = result["models"]["model_12"]
        compliance = model_12_result["compliance_rate"]
        
        # Model 12 dengan MILP harus memiliki compliance sangat tinggi bahkan di extreme scenario
        assert compliance >= 0.95, \
            f"Model 12 harus memiliki compliance ≥ 95% di extreme scenario, got {compliance*100:.1f}%"
        
        results.add_test("5.3 Hybrid Model Stress Performance", True, f"Compliance: {compliance*100:.1f}%")
    except Exception as e:
        results.add_test("5.3 Hybrid Model Stress Performance", False, str(e))


# ══════════════════════════════════════════════════════════════════════════════
# Test Suite 6: Integration Tests
# ══════════════════════════════════════════════════════════════════════════════

def test_end_to_end_pipeline():
    """Test 6.1: End-to-end pipeline dari manifest → inference → schema validation."""
    try:
        # 1. Load manifest
        manifest = load_manifest()
        model_id = manifest[0]["id"]
        
        # 2. Run inference
        response = get_demand_forecast(model_id, anomaly_check=True)
        
        # 3. Validate schema (implicit - jika error akan raise exception)
        assert isinstance(response, dict), "Response harus dict"
        
        # 4. Reconstruct as Pydantic object untuk validasi penuh
        metadata = ModelMetadata(**response["model_metadata"])
        
        # Reconstruct anomaly detail jika ada
        anomaly_detail = None
        if response.get("anomaly_details"):
            anomaly_detail = AnomalyDetail(**response["anomaly_details"])
        
        validated_response = DemandResponseSchema(
            model_metadata=metadata,
            timestamp=response["timestamp"],
            predicted_load=response["predicted_load"],
            actual_load=response.get("actual_load"),
            constraint_violation_flag=response["constraint_violation_flag"],
            anomaly_detected=response["anomaly_detected"],
            anomaly_details=anomaly_detail,
        )
        
        assert validated_response.total_violations == response["total_violations"], \
            "Total violations harus konsisten"
        
        results.add_test("6.1 End-to-End Pipeline", True, "Full pipeline validated")
    except Exception as e:
        results.add_test("6.1 End-to-End Pipeline", False, str(e))


def test_anomaly_integration():
    """Test 6.2: Integrasi anomaly detector dengan demand engine."""
    try:
        # Run model dengan anomaly check enabled
        response = get_demand_forecast("model_01", anomaly_check=True, anomaly_method="zscore")
        
        # Verifikasi anomaly fields ada
        assert "anomaly_detected" in response, "Response harus memiliki anomaly_detected"
        
        if response["anomaly_detected"]:
            assert response["anomaly_details"] is not None, \
                "Jika anomaly terdeteksi, anomaly_details harus ada"
            assert "anomaly_indices" in response["anomaly_details"], \
                "Anomaly details harus memiliki anomaly_indices"
        
        results.add_test("6.2 Anomaly Integration", True, f"Anomaly check: {response['anomaly_detected']}")
    except Exception as e:
        results.add_test("6.2 Anomaly Integration", False, str(e))


# ══════════════════════════════════════════════════════════════════════════════
# Test Runner
# ══════════════════════════════════════════════════════════════════════════════

def run_all_tests():
    """Main test runner."""
    print("\n" + "="*70)
    print("ECOAIMS — PHASE 1 BACKEND VERIFICATION TESTS")
    print("="*70 + "\n")
    print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    
    # Suite 1: Manifest & Configuration
    print("━━━ Suite 1: Manifest & Configuration ━━━")
    test_manifest_loading()
    test_manifest_meta()
    test_all_models_in_manifest()
    print()
    
    # Suite 2: Pydantic Schemas
    print("━━━ Suite 2: Pydantic Schemas ━━━")
    test_model_metadata_schema()
    test_anomaly_detail_schema()
    test_demand_response_schema()
    print()
    
    # Suite 3: Anomaly Detector
    print("━━━ Suite 3: Anomaly Detector ━━━")
    test_anomaly_zscore()
    test_anomaly_iqr()
    test_anomaly_no_outliers()
    test_check_data_quality()
    print()
    
    # Suite 4: Demand Engine
    print("━━━ Suite 4: Demand Engine ━━━")
    test_demand_factory_initialization()
    test_get_model_config()
    test_demand_forecast_model_01()
    test_demand_forecast_model_12_hybrid()
    test_all_12_models_inference()
    test_constraint_violation_detection()
    print()
    
    # Suite 5: Simulation & Stress Testing
    print("━━━ Suite 5: Simulation & Stress Testing ━━━")
    test_stress_scenarios_defined()
    test_run_single_stress_test()
    test_hybrid_model_performance()
    print()
    
    # Suite 6: Integration Tests
    print("━━━ Suite 6: Integration Tests ━━━")
    test_end_to_end_pipeline()
    test_anomaly_integration()
    print()
    
    # Print summary
    print("="*70)
    print(results.get_summary())
    
    # Save detailed report
    save_test_report()
    
    return results.failed == 0


def save_test_report():
    """Save detailed test report to file."""
    report_path = os.path.join(_ROOT_DIR, "tests", "PHASE1_VERIFICATION_REPORT.md")
    
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("# Phase 1 Backend Verification Report\n\n")
        f.write(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write(f"**Total Tests:** {results.total}  \n")
        f.write(f"**Passed:** {results.passed}  \n")
        f.write(f"**Failed:** {results.failed}  \n")
        f.write(f"**Pass Rate:** {(results.passed/results.total*100):.1f}%  \n\n")
        
        f.write("---\n\n")
        f.write("## Test Details\n\n")
        f.write("| # | Test Name | Status | Message |\n")
        f.write("|---|-----------|--------|----------|\n")
        
        for idx, test in enumerate(results.test_details, 1):
            message = test["message"][:50] if test["message"] else "-"
            f.write(f"| {idx} | {test['test']} | {test['status']} | {message} |\n")
        
        if results.errors:
            f.write("\n---\n\n")
            f.write("## Errors\n\n")
            for error in results.errors:
                f.write(f"- {error}\n")
        
        f.write("\n---\n\n")
        f.write("## Conclusion\n\n")
        if results.failed == 0:
            f.write("✅ **ALL TESTS PASSED** — Phase 1 backend components are verified and ready for Phase 2.\n")
        else:
            f.write(f"❌ **{results.failed} TESTS FAILED** — Please review and fix the errors before proceeding to Phase 2.\n")
    
    print(f"\n📄 Detailed report saved to: {report_path}")


# ══════════════════════════════════════════════════════════════════════════════
# Main Entry Point
# ══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
