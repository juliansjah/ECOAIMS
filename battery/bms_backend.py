import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional
import pandas as pd

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class BatteryCell:
    """Model satu sel baterai dengan parameter tegangan, arus, suhu."""
    def __init__(self, cell_id: str, voltage: float = 3.7, current: float = 0.0, temperature: float = 25.0):
        self.cell_id = cell_id
        self.voltage = voltage
        self.current = current
        self.temperature = temperature

class BatteryManagementSystem:
    """
    Backend BMS lengkap: SOC, tegangan, arus, suhu, balancing, proteksi, logging.
    Asumsi paket 48 V (13-14 sel), kapasitas 100 Ah, batas tegangan 3.0-4.2 V per sel.
    """
    def __init__(self, pack_capacity_ah: float = 100.0, cell_count: int = 14):
        self.pack_capacity_ah = pack_capacity_ah
        self.cell_count = cell_count
        self.cell_capacity_ah = pack_capacity_ah
        self.soc = 0.5  # 0-1
        self.soc_min = 0.2
        self.soc_max = 0.8
        self.cells: List[BatteryCell] = [BatteryCell(f"cell_{i}") for i in range(cell_count)]
        self.log: List[Dict] = []
        self.alerts: List[str] = []
        # batas tegangan per sel
        self.v_min = 3.0
        self.v_max = 4.2
        # batas arus paket
        self.i_charge_max = 50.0  # A
        self.i_discharge_max = 50.0  # A
        # batas suhu
        self.temp_min = 5.0
        self.temp_max = 45.0

    # 1. Pemantauan SOC
    def update_soc(self, current_a: float, dt_hours: float) -> float:
        """Update SOC berdasarkan arus paket (Coulomb counting)."""
        delta_ah = current_a * dt_hours
        new_ah = self.soc * self.pack_capacity_ah + delta_ah
        self.soc = max(self.soc_min, min(self.soc_max, new_ah / self.pack_capacity_ah))
        return self.soc

    def get_soc(self) -> float:
        return self.soc

    # 2. Pemantauan tegangan, arus, suhu
    def update_pack_measurement(self, pack_voltage: float, pack_current: float, pack_temp: float):
        """Update pengukuran paket dan periksa batas."""
        self.pack_voltage = pack_voltage
        self.pack_current = pack_current
        self.pack_temp = pack_temp
        self._check_voltage_current_temp()

    def update_cell_measurement(self, cell_voltages: List[float], cell_temps: List[float]):
        """Update setiap sel."""
        for idx, v in enumerate(cell_voltages):
            if idx < self.cell_count:
                self.cells[idx].voltage = v
        for idx, t in enumerate(cell_temps):
            if idx < self.cell_count:
                self.cells[idx].temperature = t
        self._check_cell_limits()

    def _check_voltage_current_temp(self):
        # proteksi arus
        if self.pack_current > self.i_charge_max:
            self.alerts.append("OVER_CURRENT_CHARGE")
        if self.pack_current < -self.i_discharge_max:
            self.alerts.append("OVER_CURRENT_DISCHARGE")
        # proteksi suhu
        if self.pack_temp > self.temp_max:
            self.alerts.append("OVER_TEMP")
        if self.pack_temp < self.temp_min:
            self.alerts.append("UNDER_TEMP")

    def _check_cell_limits(self):
        for c in self.cells:
            if c.voltage > self.v_max:
                self.alerts.append(f"OVER_VOLTAGE_{c.cell_id}")
            if c.voltage < self.v_min:
                self.alerts.append(f"UNDER_VOLTAGE_{c.cell_id}")

    # 3. Pengelolaan pengisian/pengosongan
    def allow_charge(self) -> bool:
        """Izinkan pengisian hanya jika SOC < 80% dan tidak ada alert kritis."""
        return self.soc < self.soc_max and not self._has_critical_alert()

    def allow_discharge(self) -> bool:
        """Izinkan pengosongan hanya jika SOC > 20% dan tidak ada alert kritis."""
        return self.soc > self.soc_min and not self._has_critical_alert()

    def _has_critical_alert(self) -> bool:
        critical = {"OVER_VOLTAGE", "UNDER_VOLTAGE", "OVER_CURRENT", "OVER_TEMP", "UNDER_TEMP"}
        return any(any(c in a for c in critical) for a in self.alerts)

    # 4. Balancing sel
    def balance_cells(self) -> Dict[str, float]:
        """Balancing pasif: kembalikan arus balancing per sel (A)."""
        avg_v = sum(c.voltage for c in self.cells) / self.cell_count
        balance_currents = {}
        for c in self.cells:
            delta = c.voltage - avg_v
            # arus balancing ~100 mA per 100 mV delta (resistor)
            ibal = max(0.0, delta * 1.0)
            balance_currents[c.cell_id] = ibal
        return balance_currents

    # 5. Proteksi
    def check_protection(self) -> Dict[str, bool]:
        """Status proteksi: charge/discharge enable."""
        return {
            "charge_enable": self.allow_charge(),
            "discharge_enable": self.allow_discharge(),
            "alerts": self.alerts.copy(),
        }

    # 6. Logging
    def log_event(self, event: str, data: Optional[Dict] = None):
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "soc": self.soc,
            "pack_voltage": getattr(self, "pack_voltage", 0.0),
            "pack_current": getattr(self, "pack_current", 0.0),
            "pack_temp": getattr(self, "pack_temp", 0.0),
            "alerts": self.alerts.copy(),
            "data": data or {},
        }
        self.log.append(entry)
        logger.info("bms_log: %s", entry)

    def save_log(self, path: Path):
        """Simpan log ke file JSON."""
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w") as f:
            json.dump(self.log, f, indent=2)

    # 7. Integrasi energi terbarukan
    def integrate_renewable(self, pv_power: float, wind_power: float, load_power: float) -> Dict[str, float]:
        """Logika sederhana: prioritas renewable, kemudian baterai, kemudian grid."""
        re_total = pv_power + wind_power
        net = re_total - load_power
        charge_a = 0.0
        discharge_a = 0.0
        grid_a = 0.0
        if net > 0:
            # surplus: charge baterai
            if self.allow_charge():
                charge_a = min(net / 48.0, self.i_charge_max)  # asumsi 48V
        else:
            # defisit: discharge baterai atau ambil dari grid
            if self.allow_discharge():
                discharge_a = min(-net / 48.0, self.i_discharge_max)
            else:
                grid_a = -net / 48.0
        self.log_event("integrate_renewable", {"pv": pv_power, "wind": wind_power, "load": load_power, "net": net})
        return {"charge_a": charge_a, "discharge_a": discharge_a, "grid_a": grid_a}
