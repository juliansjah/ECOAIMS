import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import os
import numpy as np

def setup_plot_style():
    """Mengatur gaya plot agar konsisten dengan modul visualisasi lainnya."""
    sns.set_theme(style="whitegrid")
    plt.rcParams.update({
        'figure.figsize': (12, 6),
        'axes.titlesize': 14,
        'axes.labelsize': 12,
        'xtick.labelsize': 10,
        'ytick.labelsize': 10,
        'legend.fontsize': 10,
        'font.family': 'sans-serif',
        'savefig.dpi': 300,
        'savefig.bbox': 'tight'
    })

def plot_battery_soc(df: pd.DataFrame, output_dir: str):
    """
    Membuat plot Time Series State of Charge (SoC).
    """
    if 'soc' not in df.columns:
        return
        
    plt.figure(figsize=(14, 6))
    
    # Gunakan timestamp sebagai index jika ada
    if 'timestamp' in df.columns:
        x = df['timestamp']
    else:
        x = df.index
        
    plt.plot(x, df['soc'] * 100, label='SoC (%)', color='#2ca02c', linewidth=1.5)
    plt.fill_between(x, df['soc'] * 100, alpha=0.2, color='#2ca02c')
    
    plt.axhline(y=100, color='gray', linestyle='--', alpha=0.5)
    plt.axhline(y=0, color='gray', linestyle='--', alpha=0.5)
    
    plt.title('Profil State of Charge (SoC) Baterai')
    plt.ylabel('SoC (%)')
    plt.xlabel('Waktu')
    plt.ylim(-5, 105)
    plt.grid(True, alpha=0.3)
    plt.legend(loc='best')
    
    output_path = os.path.join(output_dir, 'battery_soc_timeseries.png')
    plt.savefig(output_path)
    plt.close()
    print(f"Disimpan: {output_path}")

def plot_battery_operations(df: pd.DataFrame, output_dir: str):
    """
    Membuat plot aktivitas Charge dan Discharge.
    """
    required_cols = ['charge_kw', 'discharge_kw']
    if not all(col in df.columns for col in required_cols):
        return
        
    plt.figure(figsize=(14, 6))
    
    if 'timestamp' in df.columns:
        x = df['timestamp']
    else:
        x = df.index
        
    # Plot Charge (Positif)
    plt.bar(x, df['charge_kw'], label='Charge (kW)', color='#1f77b4', alpha=0.7, width=0.04) # width disesuaikan untuk visualisasi harian/jam
    
    # Plot Discharge (Negatif untuk visualisasi cermin, atau positif dengan warna beda)
    # Mari kita plot Discharge sebagai negatif agar terlihat seperti "In vs Out"
    plt.bar(x, -df['discharge_kw'], label='Discharge (kW)', color='#d62728', alpha=0.7, width=0.04)
    
    plt.axhline(0, color='black', linewidth=0.8)
    
    plt.title('Aktivitas Pengisian dan Pengosongan Baterai')
    plt.ylabel('Daya (kW) [Positif=Charge, Negatif=Discharge]')
    plt.xlabel('Waktu')
    plt.legend()
    plt.grid(True, alpha=0.3)
    
    output_path = os.path.join(output_dir, 'battery_operations.png')
    plt.savefig(output_path)
    plt.close()
    print(f"Disimpan: {output_path}")

def plot_energy_balance_stacked(df: pd.DataFrame, output_dir: str):
    """
    Membuat Stacked Area Chart untuk pemenuhan permintaan (Demand).
    Menunjukkan kontribusi PV, WT, Baterai Discharge, dan Grid Import.
    """
    # Asumsi kolom input tersedia. Jika tidak, coba hitung atau skip.
    # Kolom yang diharapkan dari pipeline ECO-AIMS + Battery:
    # 'PV_potential_kWh', 'WT_potential_kWh', 'discharge_kw', 'grid_import_kw'
    # 'total_energy_kWh' (Demand)
    
    # Perlu memastikan 'PV_potential_kWh' dan 'WT_potential_kWh' adalah energi yang DIGUNAKAN.
    # Namun biasanya potensi = produksi jika tidak ada curtailment sebelum baterai.
    # Untuk stacked area supply side:
    # Kita harus berhati-hati. Baterai discharge adalah supply. PV/WT adalah supply. Grid import adalah supply.
    # Total supply = PV + WT + Discharge + Grid Import.
    # Total supply ini harus >= Demand. (Kelebihan masuk ke Battery Charge atau Grid Export/Curtail).
    
    # Mari kita plot Supply Side Stacked Area vs Demand Line
    
    cols_supply = []
    labels_supply = []
    colors_supply = []
    
    if 'PV_potential_kWh' in df.columns:
        cols_supply.append('PV_potential_kWh')
        labels_supply.append('PV')
        colors_supply.append('#ff7f0e') # Orange
    
    if 'WT_potential_kWh' in df.columns:
        cols_supply.append('WT_potential_kWh')
        labels_supply.append('Wind')
        colors_supply.append('#1f77b4') # Blue
        
    if 'discharge_kw' in df.columns:
        cols_supply.append('discharge_kw')
        labels_supply.append('Battery Discharge')
        colors_supply.append('#2ca02c') # Green
        
    if 'grid_import_kw' in df.columns:
        cols_supply.append('grid_import_kw')
        labels_supply.append('Grid Import')
        colors_supply.append('#7f7f7f') # Grey
        
    if not cols_supply:
        return

    plt.figure(figsize=(14, 7))
    
    if 'timestamp' in df.columns:
        x = df['timestamp']
    else:
        x = df.index
        
    # Stackplot
    plt.stackplot(x, [df[c] for c in cols_supply], labels=labels_supply, colors=colors_supply, alpha=0.8)
    
    # Demand Line
    if 'total_energy_kWh' in df.columns:
        plt.plot(x, df['total_energy_kWh'], label='Demand Load', color='black', linewidth=2, linestyle='--')
        
    plt.title('Keseimbangan Energi: Sumber Suplai vs Permintaan')
    plt.ylabel('Daya / Energi (kW/kWh)')
    plt.xlabel('Waktu')
    plt.legend(loc='upper left')
    plt.grid(True, alpha=0.3)
    plt.margins(x=0)
    
    output_path = os.path.join(output_dir, 'energy_balance_stacked.png')
    plt.savefig(output_path)
    plt.close()
    print(f"Disimpan: {output_path}")

def plot_battery_stats(df: pd.DataFrame, output_dir: str):
    """
    Membuat histogram distribusi SoC dan energi.
    """
    fig, axes = plt.subplots(1, 3, figsize=(18, 5))
    
    # Histogram SoC
    if 'soc' in df.columns:
        sns.histplot(df['soc'] * 100, bins=20, kde=True, ax=axes[0], color='green')
        axes[0].set_title('Distribusi State of Charge (SoC)')
        axes[0].set_xlabel('SoC (%)')
        axes[0].set_ylabel('Frekuensi')
        
    # Histogram Charge/Discharge
    if 'charge_kw' in df.columns and 'discharge_kw' in df.columns:
        # Gabungkan data non-zero untuk visualisasi
        charge_data = df[df['charge_kw'] > 0.001]['charge_kw']
        discharge_data = df[df['discharge_kw'] > 0.001]['discharge_kw']
        
        sns.histplot(charge_data, bins=20, color='blue', alpha=0.5, label='Charge', ax=axes[1])
        sns.histplot(discharge_data, bins=20, color='red', alpha=0.5, label='Discharge', ax=axes[1])
        axes[1].set_title('Distribusi Daya Charge vs Discharge')
        axes[1].set_xlabel('Daya (kW)')
        axes[1].legend()
        
    # Histogram Grid Interaction
    if 'grid_import_kw' in df.columns:
        grid_data = df[df['grid_import_kw'] > 0.001]['grid_import_kw']
        sns.histplot(grid_data, bins=20, color='gray', kde=True, ax=axes[2])
        axes[2].set_title('Distribusi Impor Grid (Backup)')
        axes[2].set_xlabel('Daya Impor (kW)')
        
    plt.tight_layout()
    output_path = os.path.join(output_dir, 'battery_stats_distribution.png')
    plt.savefig(output_path)
    plt.close()
    print(f"Disimpan: {output_path}")

def plot_soc_heatmap(df: pd.DataFrame, output_dir: str):
    """
    Membuat heatmap SoC (Jam vs Hari).
    """
    if 'soc' not in df.columns or 'timestamp' not in df.columns:
        return
        
    df_heat = df.copy()
    df_heat['date'] = df_heat['timestamp'].dt.date
    df_heat['hour'] = df_heat['timestamp'].dt.hour
    
    # Pivot table: Index=Hour, Columns=Date, Values=SoC
    pivot_soc = df_heat.pivot_table(index='hour', columns='date', values='soc', aggfunc='mean')
    
    plt.figure(figsize=(15, 8))
    sns.heatmap(pivot_soc * 100, cmap='RdYlGn', cbar_kws={'label': 'SoC (%)'})
    
    plt.title('Heatmap SoC Baterai (Jam vs Hari)')
    plt.xlabel('Tanggal')
    plt.ylabel('Jam dalam Hari')
    plt.yticks(rotation=0)
    
    output_path = os.path.join(output_dir, 'battery_soc_heatmap.png')
    plt.savefig(output_path)
    plt.close()
    print(f"Disimpan: {output_path}")
