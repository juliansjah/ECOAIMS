import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
from utils.output_manager import OutputManager
from utils.output_utils import ensure_output_dirs, save_dataframe, save_figure, save_report_pdf

def timestamp_suffix():
    return datetime.now().strftime("%Y%m%d")

def main():
    # Pastikan folder output ada
    base = "output"
    ensure_output_dirs(base)
    om = OutputManager(base_dir=base)

    # Buat dataset simulasi
    dates = pd.date_range(start="2023-01-01", periods=24, freq="h")
    df = pd.DataFrame({
        "timestamp": dates,
        "PV_potential_kWh": np.random.uniform(0, 5, len(dates)),
        "WT_potential_kWh": np.random.uniform(0, 8, len(dates)),
        "total_energy_kWh": np.random.uniform(2, 10, len(dates)),
    })

    # Simpan CSV dengan penamaan konsisten + timestamp
    csv_name = f"merged_dataset_{timestamp_suffix()}"
    p_csv = save_dataframe(df, csv_name, fmt="csv", base=base)
    print(f"Saved CSV: {p_csv}")

    # Simpan gambar PV timeseries ke output/images dengan nama konsisten
    plt.figure(figsize=(10, 5))
    plt.plot(df["timestamp"], df["PV_potential_kWh"], label="PV")
    plt.title("PV Timeseries")
    plt.legend()
    img_name = f"pv_timeseries_{timestamp_suffix()}"
    p_img = save_figure(plt.gcf(), img_name, base=base, ext="png")
    print(f"Saved Image: {p_img}")

    # Simpan PDF report sederhana
    ctx = {
        "summary_text": f"Rows: {len(df)}"
    }
    pdf_name = f"simple_report_{timestamp_suffix()}"
    p_pdf = save_report_pdf(ctx, name=pdf_name, base=base, template_path=None)
    print(f"Saved PDF: {p_pdf}")

    # Contoh pemakaian OutputManager langsung
    df2 = df.copy()
    p_csv2 = om.save_csv(df2, f"daily_summary_{timestamp_suffix()}.csv", index=False)
    print(f"Saved CSV via OutputManager: {p_csv2}")

if __name__ == "__main__":
    main()
