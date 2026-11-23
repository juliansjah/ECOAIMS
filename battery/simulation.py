import pandas as pd
import numpy as np
from typing import Dict, Any, Tuple, Optional

class Battery:
    def __init__(
        self,
        capacity_kwh: float,
        max_charge_kw: float,
        max_discharge_kw: float,
        efficiency_charge: float = 1.0,
        efficiency_discharge: float = 1.0,
        soc_min: float = 0.2,
        soc_max: float = 0.8,
        initial_soc: float = 0.5
    ):
        """
        Inisialisasi model baterai.
        
        Args:
            capacity_kwh: Kapasitas nominal baterai dalam kWh.
            max_charge_kw: Daya pengisian maksimum dalam kW.
            max_discharge_kw: Daya pengosongan maksimum dalam kW.
            efficiency_charge: Efisiensi pengisian (0.0 - 1.0).
            efficiency_discharge: Efisiensi pengosongan (0.0 - 1.0).
            soc_min: Batas minimum State of Charge (0.0 - 1.0). Default 0.15 (15%).
            soc_max: Batas maksimum State of Charge (0.0 - 1.0). Default 0.85 (85%).
            initial_soc: SoC awal simulasi (0.0 - 1.0).
        """
        self.capacity_kwh = capacity_kwh
        self.max_charge_kw = max_charge_kw
        self.max_discharge_kw = max_discharge_kw
        self.eff_charge = efficiency_charge
        self.eff_discharge = efficiency_discharge
        self.soc_min = soc_min
        self.soc_max = soc_max
        
        # State variables
        self.current_energy_kwh = initial_soc * capacity_kwh
        
    def get_soc(self) -> float:
        """Mengembalikan SoC saat ini (0.0 - 1.0)."""
        if self.capacity_kwh == 0:
            return 0.0
        return self.current_energy_kwh / self.capacity_kwh

    def _health_conscious_strategy(self, net_load_kw: float, grid_cost: float = 0.0, grid_emission: float = 0.0, 
                                   cost_threshold: float = 0.15, emission_threshold: float = 0.5) -> float:
        """
        Implementasi strategi manajemen baterai berbasis aturan (rule-based) untuk kesehatan baterai.
        Mencakup 7 Skenario Keputusan:
        1. SoC < 15%: Stop discharge, prioritas charge (ideal ke 85%).
        2. 15% <= SoC <= 85%: Charge jika surplus. Discharge jika defisit (kecuali cost rendah?).
        3. SoC > 85%: Discharge untuk hindari overcharge. Jangan charge.
        4. SoC < 35% & Defisit: Discharge hati-hati (tetap penuhi beban).
        5. Surplus & SoC < 85%: Charge sampai 85%.
        6. High Cost/Emission: Prioritas discharge.
        7. SoC < 15%: Hard stop discharge.
        """
        soc = self.get_soc()
        
        # Skenario 1 & 7: Kondisi Kritis (SoC < 15%)
        # "Discharge dihentikan... Prioritaskan pengisian segera"
        if soc <= float(self.soc_min):
            # Force Charge at max rate (import from grid/RE)
            return -self.max_charge_kw

        # Skenario 3: Kondisi Penuh (SoC > 85%)
        # "Discharge untuk menghindari overcharging... Jangan lakukan charge lebih lanjut"
        elif soc >= float(self.soc_max):
            if net_load_kw < 0: # Surplus RE
                # Stop charging. Surplus akan diekspor/curtailed.
                return 0.0 
            else: # Defisit (Ada beban)
                # Discharge untuk mengurangi SoC
                return net_load_kw

        # Skenario 2: Kondisi Optimal (15% <= SoC <= 85%)
        else:
            if net_load_kw < 0: # Surplus RE
                # "Pengisian hanya jika RE surplus dan SoC < 85%" -> True
                # "Prioritaskan charge hingga 85%"
                return net_load_kw # Charge (negative value)
            
            else: # Defisit (Butuh energi)
                # "Discharge baterai... hanya jika RE tidak cukup" -> True
                
                # Skenario 6: Cek Biaya/Emisi Tinggi
                # "Discharge baterai meskipun SoC < 80% untuk hindari biaya grid tinggi"
                is_high_cost = grid_cost > cost_threshold
                is_high_emission = grid_emission > emission_threshold
                
                # Skenario 4: SoC < 35%
                if soc < 0.35:
                    # "Gunakan baterai... fokus discharge hati-hati"
                    # Jika biaya rendah, mungkin kita bisa memilih untuk TIDAK discharge agar baterai awet?
                    # Namun instruksi Skenario 4 bilang "Gunakan baterai untuk memenuhi defisit"
                    # Jadi kita tetap discharge.
                    return net_load_kw
                
                # Normal Discharge
                return net_load_kw

    def step(self, net_load_kw: float, dt_hours: float = 1.0, dispatch_signal: Optional[float] = None,
             grid_cost: float = 0.0, grid_emission: float = 0.0,
             grid_cost_threshold: float = 0.15, grid_emission_threshold: float = 0.5) -> Dict[str, float]:
        """
        Melakukan satu langkah simulasi.
        
        Args:
            net_load_kw: Beban bersih (Demand - RE Generation). 
                         Positif = Defisit (butuh discharge/grid).
                         Negatif = Surplus (bisa charge/curtail).
            dt_hours: Durasi time step dalam jam (default 1 jam).
            dispatch_signal: Sinyal eksternal untuk daya baterai (opsional).
                             Positif = Discharge, Negatif = Charge.
                             Jika None, gunakan logika rule-based (health-conscious).
            grid_cost: Biaya energi grid per kWh (opsional).
            grid_emission: Emisi CO2 grid per kWh (opsional).
            grid_cost_threshold: Ambang batas biaya tinggi.
            grid_emission_threshold: Ambang batas emisi tinggi.
                             
        Returns:
            Dictionary berisi hasil simulasi langkah ini.
        """
        
        # Inisialisasi variabel hasil
        charge_power_kw = 0.0
        discharge_power_kw = 0.0
        grid_import_kw = 0.0
        grid_export_kw = 0.0
        curtailment_kw = 0.0
        
        # Logika Dispatch
        target_power_kw = 0.0
        
        if dispatch_signal is not None:
            # Gunakan sinyal dispatch jika ada
            target_power_kw = dispatch_signal
        else:
            # Gunakan strategi health-conscious
            target_power_kw = self._health_conscious_strategy(
                net_load_kw, grid_cost, grid_emission, grid_cost_threshold, grid_emission_threshold
            )
        
        # --- Eksekusi Charge/Discharge dengan Batasan Fisik ---
        
        current_soc = self.get_soc()
        
        if target_power_kw > 0: # Request Discharge
            # Batasi dengan max discharge power
            feasible_discharge_kw = min(target_power_kw, self.max_discharge_kw)
            
            # Batasi dengan energi tersedia (SoC min)
            max_energy_out = (self.current_energy_kwh - (self.soc_min * self.capacity_kwh)) * self.eff_discharge
            max_power_out_energy_limited = max_energy_out / dt_hours
            
            discharge_power_kw = min(feasible_discharge_kw, max_power_out_energy_limited)
            
            # Update energi tersimpan
            energy_removed = (discharge_power_kw * dt_hours) / self.eff_discharge
            self.current_energy_kwh -= energy_removed
            
        elif target_power_kw < 0: # Request Charge
            # Target charge adalah positif magnitude
            req_charge_kw = -target_power_kw
            
            # Batasi dengan max charge power
            feasible_charge_kw = min(req_charge_kw, self.max_charge_kw)
            
            # Batasi dengan kapasitas kosong (SoC max)
            max_energy_in = (self.soc_max * self.capacity_kwh) - self.current_energy_kwh
            max_power_in_energy_limited = max_energy_in / (self.eff_charge * dt_hours)
            
            charge_power_kw = min(feasible_charge_kw, max_power_in_energy_limited)
            
            # Update energi tersimpan
            energy_added = (charge_power_kw * dt_hours) * self.eff_charge
            self.current_energy_kwh += energy_added
            
        # Pastikan energi tetap dalam batas floating point error
        self.current_energy_kwh = max(0.0, min(self.current_energy_kwh, self.capacity_kwh))
        
        # --- Hitung Keseimbangan Energi Akhir ---
        
        # Net load setelah baterai
        # net_load_kw positif (defisit) -> dikurangi discharge (positif)
        # net_load_kw negatif (surplus) -> ditambah charge (positif, karena beban bertambah)
        residual_load = net_load_kw - discharge_power_kw + charge_power_kw
        
        if residual_load > 1e-6:
            # Masih defisit -> Ambil dari Grid
            grid_import_kw = residual_load
        elif residual_load < -1e-6:
            # Masih surplus -> Export atau Curtailment
            # Asumsi: Bisa export ke grid atau dibuang
            # Disini kita catat sebagai 'grid_export_kw' (bisa dianggap curtailment jika grid tidak terima)
            grid_export_kw = -residual_load
            # Atau pisahkan jika ada limit export
            
        return {
            "soc": self.get_soc(),
            "battery_energy_kwh": self.current_energy_kwh,
            "charge_kw": charge_power_kw,
            "discharge_kw": discharge_power_kw,
            "grid_import_kw": grid_import_kw,
            "grid_export_kw": grid_export_kw,
            "net_load_before_battery_kw": net_load_kw
        }

def simulate_battery_system(
    df: pd.DataFrame,
    battery: Battery,
    col_net_load: str = "net_load_kw",
    dt_hours: float = 1.0,
    col_dispatch: Optional[str] = None,
    col_grid_cost: Optional[str] = "grid_cost",
    col_grid_emission: Optional[str] = "grid_emission"
) -> pd.DataFrame:
    """
    Menjalankan simulasi baterai pada DataFrame pandas.
    
    Args:
        df: DataFrame input dengan kolom net_load.
        battery: Objek Battery yang sudah diinisialisasi.
        col_net_load: Nama kolom beban bersih (Demand - RE).
        dt_hours: Time step dalam jam.
        col_dispatch: Nama kolom sinyal dispatch (opsional).
        col_grid_cost: Nama kolom biaya grid (opsional).
        col_grid_emission: Nama kolom emisi grid (opsional).
        
    Returns:
        DataFrame baru dengan hasil simulasi per time step.
    """
    results = []
    
    # Pastikan kolom net_load ada
    if col_net_load not in df.columns:
        raise KeyError(f"Kolom '{col_net_load}' tidak ditemukan di DataFrame.")
    
    # Reset baterai ke kondisi awal jika perlu (opsional, di sini kita gunakan state saat ini)
    # battery.current_energy_kwh = battery.initial_soc * battery.capacity_kwh 
    
    for idx, row in df.iterrows():
        net_load = row[col_net_load]
        dispatch = row[col_dispatch] if col_dispatch and col_dispatch in df.columns else None
        grid_cost = row.get(col_grid_cost, 0.0)
        grid_emission = row.get(col_grid_emission, 0.0)
        
        step_res = battery.step(net_load, dt_hours, dispatch, grid_cost, grid_emission)
        
        # Simpan hasil dalam dictionary
        # Menggunakan nama kolom yang konsisten dengan battery_visualization.py
        res_dict = {
            'timestamp': row.get('timestamp', idx),
            'soc': step_res['soc'],
            'battery_energy_kwh': step_res['battery_energy_kwh'],
            'charge_energy_kwh': step_res['charge_kw'] * dt_hours, # Energi = Daya * Waktu
            'discharge_energy_kwh': step_res['discharge_kw'] * dt_hours,
            'grid_import_kwh': step_res['grid_import_kw'] * dt_hours,
            'grid_export_kwh': step_res['grid_export_kw'] * dt_hours,
            'net_load_kw': step_res['net_load_before_battery_kw']
        }
        results.append(res_dict)
        
    return pd.DataFrame(results)
