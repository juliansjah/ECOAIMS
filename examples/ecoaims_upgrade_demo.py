
import pandas as pd
import numpy as np
from ingestion.loader import DataIngestor
from validation.quality_check import DataValidator
from validation.schema_validator import validate_schema
from validation.physical_constraints_validator import validate_physical_constraints
from validation.quality_flagger import apply_quality_flags, summarize_quality_flags
from validation.qa_scorecard import build_qa_scorecard_row, upsert_scorecard_csv, upsert_scorecard_json
from feature_engineering.time_series import FeatureEngineer
from battery.simulation import Battery, simulate_battery_system
from utils.output_manager import OutputManager
try:
    from visualization.reporting import render_report
except Exception:
    render_report = None
import os
from datetime import datetime

def main():
    print("=== ECO-AIMS Upgrade Pipeline Demo ===")
    
    # 1. Setup & Ingestion
    print("\n--- 1. Data Ingestion (Multi-Source) ---")
    ingestor = DataIngestor(timezone_target='Asia/Jakarta')
    
    # Load Supply & Demand (Simulated using existing files if available, else create dummy)
    supply_file = 'S_2006_2024.csv'
    demand_file = 'D_2006_2024.csv'
    
    if os.path.exists(supply_file):
        df_supply = ingestor.load_csv(supply_file, source_type='nasa', timestamp_cols=['YEAR', 'MO', 'DY', 'HR'])
        print(f"Supply Data Loaded: {len(df_supply)} rows")
    else:
        print(f"Warning: {supply_file} not found. Creating dummy supply data.")
        dates = pd.date_range(start='2023-01-01', periods=24*30, freq='h')
        df_supply = pd.DataFrame({
            'timestamp': dates,
            'GHI': np.random.uniform(0, 1000, len(dates)),
            'Temp': np.random.uniform(20, 35, len(dates))
        })
        
    if os.path.exists(demand_file):
        # D_2006_2024.csv uses YEAR, MO, DY, HR structure too, not 'timestamp' column directly
        df_demand = ingestor.load_csv(demand_file, source_type='nasa', timestamp_cols=['YEAR', 'MO', 'DY', 'HR'])
        # Rename kWh_per_jam to total_energy_kWh for consistency if needed
        if 'kWh_per_jam' in df_demand.columns:
            df_demand.rename(columns={'kWh_per_jam': 'total_energy_kWh'}, inplace=True)
        print(f"Demand Data Loaded: {len(df_demand)} rows")
    else:
        print(f"Warning: {demand_file} not found. Creating dummy demand data.")
        dates = pd.date_range(start='2023-01-01', periods=24*30, freq='h')
        df_demand = pd.DataFrame({
            'timestamp': dates,
            'total_energy_kWh': np.random.uniform(100, 500, len(dates))
        })

    # Sinkronisasi timezone lintas sumber
    df_supply, df_demand = ingestor.synchronize_timezones([df_supply, df_demand])

    # Sensor Simulation
    print("\n--- Sensor Simulation (BACnet/Modbus Stub) ---")
    sensor_config = {'host': '192.168.1.100', 'port': 502, 'sensor_id': 'V_PHASE_A', 'n_samples': 5}
    df_sensor = ingestor.connect_sensor('modbus', sensor_config)
    print("Sensor Data Sample:")
    print(df_sensor)

    # 2. Validation & QA
    print("\n--- 2. Validation & QA ---")
    validator = DataValidator()
    output_mgr = OutputManager(base_dir="output")
    
    # Merge for validation demo
    df_merged = pd.merge(df_supply, df_demand, on='timestamp', how='inner')
    
    # Inject some missing values for demo
    df_merged.loc[10:15, 'GHI'] = np.nan
    
    # Quality Report Before Cleaning
    report = validator.generate_quality_report(df_merged, "merged_data_raw")
    print(f"Missing GHI (Before): {report['columns']['GHI']['missing_count']}")
    
    # Handle Missing
    df_clean = validator.handle_missing_values(df_merged, strategy='auto')
    print(f"Missing GHI (After): {df_clean['GHI'].isnull().sum()}")
    
    # Outlier Detection (combined) & Spike Detection
    outliers = validator.detect_outliers(df_clean, method='combined', columns=['GHI', 'total_energy_kWh'])
    print(f"Outliers detected in GHI: {outliers['GHI'].sum()}")
    spikes = validator.detect_spikes(df_clean, columns=['GHI', 'total_energy_kWh'], window=24, threshold_sigma=4.0)
    print(f"Spikes detected in GHI: {spikes['GHI'].sum()}")
    
    # Batch Summary with plots
    batch_summary = validator.generate_batch_summary(df_clean, dataset_name="merged_clean", output_manager=output_mgr)
    
    suffix = datetime.now().strftime("%Y%m%d")
    schema_raw = validate_schema(
        df_merged,
        required_columns=["timestamp", "GHI", "total_energy_kWh"],
        dtype_map={"timestamp": "datetime", "GHI": "numeric", "total_energy_kWh": "numeric"},
        timestamp_col="timestamp"
    )
    schema_clean = validate_schema(
        df_clean,
        required_columns=["timestamp", "GHI", "total_energy_kWh"],
        dtype_map={"timestamp": "datetime", "GHI": "numeric", "total_energy_kWh": "numeric"},
        timestamp_col="timestamp"
    )
    physical_clean = validate_physical_constraints(df_clean)
    df_flagged = apply_quality_flags(df_original=df_merged, df_processed=df_clean, outlier_mask=outliers, suspect_mask=spikes)
    flag_summary = summarize_quality_flags(df_flagged)
    output_mgr.save_csv(pd.DataFrame([schema_raw]), f"qa_schema_raw_{suffix}.csv", index=False)
    output_mgr.save_csv(pd.DataFrame([schema_clean]), f"qa_schema_clean_{suffix}.csv", index=False)
    output_mgr.save_csv(pd.DataFrame([physical_clean]), f"qa_physical_clean_{suffix}.csv", index=False)
    output_mgr.save_csv(pd.DataFrame([flag_summary]), f"qa_flags_summary_{suffix}.csv", index=False)
    output_mgr.save_csv(df_flagged, f"qa_flagged_records_{suffix}.csv", index=False)
    qa_scorecard_df = build_qa_scorecard_row(
        source="merged_clean",
        run_date=suffix,
        schema_report=schema_clean,
        physical_report=physical_clean,
        flag_summary=flag_summary
    )
    upsert_scorecard_csv(qa_scorecard_df, output_mgr.get_path('csv', f"qa_scorecard_{suffix}.csv"))
    upsert_scorecard_json(qa_scorecard_df, output_mgr.get_path('csv', f"qa_scorecard_{suffix}.json"))
    output_mgr.save_csv(df_clean, f"merged_clean_{suffix}.csv", index=False)

    # 3. Feature Engineering
    print("\n--- 3. Feature Engineering ---")
    engineer = FeatureEngineer()
    
    # Temporal Features
    df_features = engineer.generate_temporal_features(df_clean)
    
    # PV/WT/Demand Features
    df_features = engineer.create_pv_features(df_features, ghi_col='GHI', temp_col='Temp')
    df_features = engineer.create_wt_features(df_features, wind_col='wind_speed' if 'wind_speed' in df_features.columns else 'GHI')
    df_features = engineer.create_demand_features(df_features, load_col='total_energy_kWh', holiday_dates=['2023-01-01'])
    
    # Agregasi harian untuk ringkasan
    df_daily = engineer.aggregate_data(df_features, freq='D')
    output_mgr.save_csv(df_daily, f"daily_aggregated_{suffix}.csv", index=False)
    
    # Normalisasi untuk input AI
    df_norm = engineer.normalize_features(df_features, method='zscore')
    output_mgr.save_csv(df_norm, f"features_normalized_{suffix}.csv", index=False)
    
    print("New Features Added:")
    print(df_features.columns[df_clean.shape[1]:]) # Print only new columns

    # 4. Battery Simulation Integration (Existing Module)
    print("\n--- 4. Battery Simulation Integration ---")
    
    # Calculate net_load_kw for battery simulation
    # Asumsi: GHI adalah proxy untuk PV generation (perlu dikalikan kapasitas & efisiensi)
    # Untuk demo, kita anggap PV Output = GHI * 0.005 (konversi area/efisiensi kasar)
    df_features['pv_output_kw'] = df_features['GHI'] * 0.005 
    df_features['net_load_kw'] = df_features['total_energy_kWh'] - df_features['pv_output_kw']
    
    # Fill NaN from lag/rolling generation
    df_features.fillna(0, inplace=True)
    
    battery = Battery(capacity_kwh=50, max_charge_kw=10, max_discharge_kw=10)
    sim_results = simulate_battery_system(df_features, battery)
    print("Battery Simulation Sample:")
    print(sim_results[['soc', 'charge_energy_kwh', 'discharge_energy_kwh']].head())
    output_mgr.save_csv(sim_results, f"battery_simulation_{suffix}.csv", index=False)
    
    # 5. Generate PDF Report (QA + sample images)
    ctx = {
        "summary_text": str(batch_summary),
        "merge_report_df": pd.DataFrame([batch_summary]),
    }
    if render_report:
        pdf_path = output_mgr.get_path('pdf', 'qa_report_demo.pdf')
        render_report(pdf_path, context=ctx, template={
            "title": "ECO-AIMS QA Report (Demo)",
            "sections": [
                {"type": "text", "title": "Ringkasan", "value": "{summary_text}"},
                {"type": "table", "title": "Batch Summary", "dataframe": "merge_report_df"},
                {"type": "image", "title": "Correlation", "path": output_mgr.get_path('image', 'merged_clean_correlation.png')}
            ]
        })
    else:
        print("Reportlab not installed; skipping PDF generation.")
    
    print("\n=== Pipeline Demo Completed Successfully ===")

if __name__ == "__main__":
    main()
