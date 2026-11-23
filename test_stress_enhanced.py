#!/usr/bin/env python3
"""
Test script untuk verifikasi stress test yang telah di-enhance.
"""
import sys
sys.path.insert(0, ".")

from backend.simulation_trigger import run_stress_test

def main():
    print("\n" + "="*70)
    print("  ECOAIMS Enhanced Stress Test — Verification")
    print("="*70)
    
    for scenario in ["normal", "high_load", "extreme_spike", "ramp_event"]:
        print(f"\n{'='*70}")
        print(f"Scenario: {scenario}")
        print('='*70)
        
        results = run_stress_test(
            scenario_key=scenario,
            write_log=True,
            difficulty_multiplier=1.5,
            random_noise=True,
            noise_scale=0.08,
            peak_shift_steps=2,
        )
        
        print(f"\nStress Stats:")
        stress_stats = results.get("stress_stats", {})
        if stress_stats:
            print(f"  Peak Demand: {stress_stats.get('peak_demand_kw', 0):.1f} kW")
            print(f"  Avg Demand:  {stress_stats.get('avg_demand_kw', 0):.1f} kW")
            print(f"  Points Above Cap: {stress_stats.get('points_above_cap', 0)} ({stress_stats.get('pct_above_cap', 0):.1f}%)")
        
        print(f"\nModel Results:")
        for mid, r in results["models"].items():
            if "error" not in r:
                status = "✅" if r["passed"] else "❌"
                print(
                    f"{status} {r['name']:35s} | "
                    f"Compliance: {r['compliance_rate']*100:5.1f}% | "
                    f"Violations: {r['violations']:3d} | "
                    f"MAPE: {r['mape']*100:5.1f}% | "
                    f"PeakErr: {r.get('peak_error_kw',0):6.1f} | "
                    f"RampErr: {r.get('ramp_error_kw',0):6.1f} | "
                    f"Overshoot: {r.get('overshoot_count',0):3d}"
                )
    
    print("\n" + "="*70)
    print("✅ Test selesai! Lihat docs/MODEL_VALIDATION_LOG.md untuk hasil lengkap")
    print("📁 Detail timestep: docs/model_validation_runs/")
    print("="*70 + "\n")

if __name__ == "__main__":
    main()
