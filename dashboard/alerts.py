from typing import Dict, List, Optional
from datetime import datetime
import json

class AlertManager:
    """
    Manajer untuk mendeteksi kondisi peringatan dan menghasilkan notifikasi visual/audio
    untuk aplikasi Dash ECO-AIMS.
    """
    
    def __init__(self):
        self.active_alerts = []
        # Definisi level warna untuk UI
        self.colors = {
            "critical": "red",
            "warning": "orange",
            "caution": "gold", # Kuning agak gelap agar terbaca
            "info": "blue",
            "normal": "green"
        }
        
    def check_conditions(self, system_state: Dict) -> List[Dict]:
        """
        Memeriksa status sistem dan mengembalikan daftar alert yang aktif.
        
        Args:
            system_state: Dict berisi 'soc', 're_generation', 'demand', 'grid_availability', 'grid_cost'
            
        Returns:
            List alert dict dengan keys: 'message', 'color', 'sound', 'icon'
        """
        alerts = []
        soc = system_state.get('soc', 0.5) # 0.0 - 1.0
        re_gen = system_state.get('re_generation', 0.0)
        demand = system_state.get('demand', 0.0)
        grid_avail = system_state.get('grid_availability', True)
        grid_cost = system_state.get('grid_cost', 'low') # 'low', 'high'
        
        # 1. Baterai Hampir Habis (SOC < 20%)
        if soc < 0.20:
            alerts.append({
                "id": "battery_low",
                "message": f"⚠️ Baterai hampir habis, SOC < 20% ({soc*100:.1f}%)",
                "color": self.colors["critical"],
                "sound": True,
                "icon": "battery-slash"
            })
            
        # 2. SOC Baterai Penuh (SOC > 80%)
        elif soc > 0.80:
            alerts.append({
                "id": "battery_full",
                "message": f"🔋 Baterai penuh, SOC > 80% ({soc*100:.1f}%)",
                "color": self.colors["warning"],
                "sound": False, # Opsional sesuai request user
                "icon": "battery-full"
            })
            
        # 3. Ketidakseimbangan Energi (RE < Demand)
        if re_gen < demand:
            alerts.append({
                "id": "energy_imbalance",
                "message": "⚡ Energi terbarukan tidak mencukupi untuk memenuhi permintaan!",
                "color": self.colors["caution"],
                "sound": True,
                "icon": "exclamation-triangle"
            })
            
        # 4. Ketersediaan Energi Grid
        if not grid_avail:
            alerts.append({
                "id": "grid_low",
                "message": "🔌 Ketersediaan energi grid rendah!",
                "color": self.colors["critical"],
                "sound": True,
                "icon": "plug-slash"
            })
        elif grid_cost == 'high':
            alerts.append({
                "id": "grid_cost",
                "message": "💰 Biaya energi grid tinggi!",
                "color": self.colors["critical"],
                "sound": True,
                "icon": "money-bill-wave"
            })
            
        self.active_alerts = alerts
        return alerts

    def get_audio_trigger(self) -> bool:
        """Mengembalikan True jika ada alert yang membutuhkan suara."""
        return any(alert.get('sound', False) for alert in self.active_alerts)
