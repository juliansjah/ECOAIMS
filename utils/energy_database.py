import sqlite3
import json
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

class EnergyDatabase:
    """Database untuk menyimpan data historis energi, battery, dan system metrics."""
    
    def __init__(self, db_path: str = "output/energy_history.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()
    
    def _init_database(self):
        """Inisialisasi tabel database."""
        with sqlite3.connect(self.db_path) as conn:
            # Tabel data energi harian
            conn.execute("""
                CREATE TABLE IF NOT EXISTS energy_data (
                    timestamp TEXT PRIMARY KEY,
                    pv_generation REAL,
                    wind_generation REAL,
                    load_consumption REAL,
                    grid_import REAL,
                    grid_export REAL,
                    battery_soc REAL,
                    battery_charge REAL,
                    battery_discharge REAL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Tabel data battery detail
            conn.execute("""
                CREATE TABLE IF NOT EXISTS battery_data (
                    timestamp TEXT PRIMARY KEY,
                    pack_voltage REAL,
                    pack_current REAL,
                    pack_temperature REAL,
                    soc REAL,
                    soh REAL,
                    cycle_count INTEGER,
                    cell_voltages TEXT, -- JSON array
                    cell_temperatures TEXT, -- JSON array
                    alerts TEXT, -- JSON array
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Tabel system metrics
            conn.execute("""
                CREATE TABLE IF NOT EXISTS system_metrics (
                    timestamp TEXT PRIMARY KEY,
                    self_consumption_ratio REAL,
                    self_sufficiency_ratio REAL,
                    battery_efficiency REAL,
                    grid_independence_ratio REAL,
                    co2_emissions_kg REAL,
                    co2_avoided_kg REAL,
                    energy_cost_idr REAL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Tabel alerts dan events
            conn.execute("""
                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT,
                    alert_type TEXT,
                    severity TEXT,
                    message TEXT,
                    details TEXT, -- JSON
                    resolved BOOLEAN DEFAULT FALSE,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            conn.commit()
    
    def insert_energy_data(self, timestamp: str, pv_gen: float, wind_gen: float, 
                          load_cons: float, grid_imp: float, grid_exp: float,
                          battery_soc: float, battery_charge: float, battery_discharge: float):
        """Insert data energi harian."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO energy_data 
                (timestamp, pv_generation, wind_generation, load_consumption, 
                 grid_import, grid_export, battery_soc, battery_charge, battery_discharge)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (timestamp, pv_gen, wind_gen, load_cons, grid_imp, grid_exp, 
                  battery_soc, battery_charge, battery_discharge))
            conn.commit()
    
    def insert_battery_data(self, timestamp: str, pack_voltage: float, pack_current: float,
                           pack_temp: float, soc: float, soh: float = 100.0, cycle_count: int = 0,
                           cell_voltages: Optional[List[float]] = None, 
                           cell_temps: Optional[List[float]] = None, alerts: Optional[List[str]] = None):
        """Insert data battery detail."""
        cell_voltages_json = json.dumps(cell_voltages) if cell_voltages else "[]"
        cell_temps_json = json.dumps(cell_temps) if cell_temps else "[]"
        alerts_json = json.dumps(alerts) if alerts else "[]"
        
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO battery_data 
                (timestamp, pack_voltage, pack_current, pack_temperature, soc, soh, 
                 cycle_count, cell_voltages, cell_temperatures, alerts)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (timestamp, pack_voltage, pack_current, pack_temp, soc, soh, cycle_count,
                  cell_voltages_json, cell_temps_json, alerts_json))
            conn.commit()
    
    def insert_system_metrics(self, timestamp: str, scr: float, ssr: float, 
                             battery_eff: float, grid_indep: float, co2_emissions: float,
                             co2_avoided: float, energy_cost: float):
        """Insert system metrics."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO system_metrics 
                (timestamp, self_consumption_ratio, self_sufficiency_ratio, 
                 battery_efficiency, grid_independence_ratio, co2_emissions_kg, 
                 co2_avoided_kg, energy_cost_idr)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (timestamp, scr, ssr, battery_eff, grid_indep, co2_emissions, 
                  co2_avoided, energy_cost))
            conn.commit()
    
    def insert_alert(self, timestamp: str, alert_type: str, severity: str, 
                    message: str, details: Optional[Dict] = None):
        """Insert alert/event."""
        details_json = json.dumps(details) if details else "{}"
        
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO alerts (timestamp, alert_type, severity, message, details)
                VALUES (?, ?, ?, ?, ?)
            """, (timestamp, alert_type, severity, message, details_json))
            conn.commit()
    
    def get_energy_summary(self, start_date: str, end_date: str) -> pd.DataFrame:
        """Get energy summary for date range."""
        with sqlite3.connect(self.db_path) as conn:
            query = """
                SELECT * FROM energy_data 
                WHERE timestamp BETWEEN ? AND ?
                ORDER BY timestamp
            """
            return pd.read_sql_query(query, conn, params=(start_date, end_date))
    
    def get_battery_summary(self, start_date: str, end_date: str) -> pd.DataFrame:
        """Get battery summary for date range."""
        with sqlite3.connect(self.db_path) as conn:
            query = """
                SELECT * FROM battery_data 
                WHERE timestamp BETWEEN ? AND ?
                ORDER BY timestamp
            """
            return pd.read_sql_query(query, conn, params=(start_date, end_date))
    
    def get_system_metrics(self, start_date: str, end_date: str) -> pd.DataFrame:
        """Get system metrics for date range."""
        with sqlite3.connect(self.db_path) as conn:
            query = """
                SELECT * FROM system_metrics 
                WHERE timestamp BETWEEN ? AND ?
                ORDER BY timestamp
            """
            return pd.read_sql_query(query, conn, params=(start_date, end_date))
    
    def get_active_alerts(self) -> List[Dict]:
        """Get unresolved alerts."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("""
                SELECT * FROM alerts 
                WHERE resolved = FALSE 
                ORDER BY timestamp DESC
            """)
            return [dict(row) for row in cursor.fetchall()]
    
    def resolve_alert(self, alert_id: int):
        """Mark alert as resolved."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE alerts SET resolved = TRUE WHERE id = ?", (alert_id,))
            conn.commit()
    
    def get_daily_summary(self, date: str) -> Dict:
        """Get daily summary for specific date."""
        with sqlite3.connect(self.db_path) as conn:
            # Energy summary
            energy_query = """
                SELECT 
                    SUM(pv_generation) as total_pv,
                    SUM(wind_generation) as total_wind,
                    SUM(load_consumption) as total_load,
                    SUM(grid_import) as total_grid_import,
                    SUM(grid_export) as total_grid_export,
                    AVG(battery_soc) as avg_soc,
                    SUM(battery_charge) as total_charge,
                    SUM(battery_discharge) as total_discharge
                FROM energy_data 
                WHERE DATE(timestamp) = ?
            """
            energy_result = conn.execute(energy_query, (date,)).fetchone()
            
            # System metrics summary
            metrics_query = """
                SELECT 
                    AVG(self_consumption_ratio) as avg_scr,
                    AVG(self_sufficiency_ratio) as avg_ssr,
                    AVG(battery_efficiency) as avg_batt_eff,
                    AVG(grid_independence_ratio) as avg_grid_indep,
                    SUM(co2_emissions_kg) as total_co2_emissions,
                    SUM(co2_avoided_kg) as total_co2_avoided,
                    SUM(energy_cost_idr) as total_energy_cost
                FROM system_metrics 
                WHERE DATE(timestamp) = ?
            """
            metrics_result = conn.execute(metrics_query, (date,)).fetchone()
            
            # Alert summary
            alerts_query = """
                SELECT COUNT(*) as alert_count, severity
                FROM alerts 
                WHERE DATE(timestamp) = ?
                GROUP BY severity
            """
            alerts_result = conn.execute(alerts_query, (date,)).fetchall()
            
            return {
                "date": date,
                "energy": dict(energy_result) if energy_result else {},
                "metrics": dict(metrics_result) if metrics_result else {},
                "alerts": [{"severity": row[1], "count": row[0]} for row in alerts_result] if alerts_result else []
            }
    
    def cleanup_old_data(self, days_to_keep: int = 90):
        """Clean up data older than specified days."""
        cutoff_date = (datetime.now() - timedelta(days=days_to_keep)).strftime("%Y-%m-%d")
        
        with sqlite3.connect(self.db_path) as conn:
            # Clean energy data
            conn.execute("DELETE FROM energy_data WHERE timestamp < ?", (cutoff_date,))
            # Clean battery data  
            conn.execute("DELETE FROM battery_data WHERE timestamp < ?", (cutoff_date,))
            # Clean metrics
            conn.execute("DELETE FROM system_metrics WHERE timestamp < ?", (cutoff_date,))
            # Clean old resolved alerts
            conn.execute("DELETE FROM alerts WHERE timestamp < ? AND resolved = TRUE", (cutoff_date,))
            conn.commit()
    
    def get_database_stats(self) -> Dict:
        """Get database statistics."""
        with sqlite3.connect(self.db_path) as conn:
            stats = {}
            
            # Count records in each table
            for table in ["energy_data", "battery_data", "system_metrics", "alerts"]:
                result = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
                stats[f"{table}_count"] = result[0] if result else 0
            
            # Get date ranges
            for table in ["energy_data", "battery_data", "system_metrics"]:
                min_result = conn.execute(f"SELECT MIN(timestamp) FROM {table}").fetchone()
                max_result = conn.execute(f"SELECT MAX(timestamp) FROM {table}").fetchone()
                
                if min_result and min_result[0]:
                    stats[f"{table}_oldest"] = min_result[0]
                    stats[f"{table}_newest"] = max_result[0]
                else:
                    stats[f"{table}_oldest"] = None
                    stats[f"{table}_newest"] = None
            
            # Get active alerts count
            active_result = conn.execute("SELECT COUNT(*) FROM alerts WHERE resolved = FALSE").fetchone()
            stats["active_alerts"] = active_result[0] if active_result else 0
            
            return stats