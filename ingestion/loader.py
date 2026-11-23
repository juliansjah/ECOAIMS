
import pandas as pd
import numpy as np
import logging
from typing import Dict, Any, Optional, List, Union
from datetime import datetime, timezone
import json
import os

logger = logging.getLogger(__name__)

class DataIngestor:
    """
    Kelas utama untuk ingestion data dari berbagai sumber (CSV, Excel, API/Sensor Stub).
    Menangani normalisasi timestamp dan validasi dasar.
    """
    
    def __init__(self, timezone_target: str = 'Asia/Jakarta'):
        self.timezone_target = timezone_target
        self.metadata = []

    def load_csv(self, filepath: str, source_type: str = 'generic', timestamp_cols: List[str] = None) -> pd.DataFrame:
        """
        Memuat data dari file CSV dengan penanganan error dan logging.
        
        Args:
            filepath: Path ke file CSV.
            source_type: Tipe sumber data ('nasa', 'pln', 'sensor', 'generic').
            timestamp_cols: Daftar kolom yang membentuk timestamp (jika multiple columns) atau nama kolom timestamp tunggal.
        """
        logger.info(f"Memulai ingestion dari CSV: {filepath} (Type: {source_type})")
        
        if not os.path.exists(filepath):
            logger.error(f"File tidak ditemukan: {filepath}")
            raise FileNotFoundError(f"File not found: {filepath}")
            
        try:
            df = pd.read_csv(filepath)
            logger.info(f"Berhasil membaca {len(df)} baris dari {filepath}")
            
            # Timestamp Handling
            df = self._standardize_timestamp(df, source_type, timestamp_cols)
            
            # Log metadata
            self._log_metadata(source_type, filepath, len(df), "success")
            
            return df
            
        except Exception as e:
            logger.error("load_csv_failed path=%s source_type=%s", filepath, source_type, exc_info=True)
            self._log_metadata(source_type, filepath, 0, f"failed: {str(e)}")
            raise

    def load_excel(self, filepath: str, sheet_name: str = 0, source_type: str = 'generic') -> pd.DataFrame:
        """Memuat data dari file Excel."""
        logger.info(f"Memulai ingestion dari Excel: {filepath} (Sheet: {sheet_name})")
        try:
            df = pd.read_excel(filepath, sheet_name=sheet_name)
            logger.info(f"Berhasil membaca {len(df)} baris dari {filepath}")
            self._log_metadata(source_type, filepath, len(df), "success")
            return df
        except Exception as e:
            logger.error("load_excel_failed path=%s sheet=%s source_type=%s", filepath, sheet_name, source_type, exc_info=True)
            raise

    def connect_sensor(self, protocol: str, config: Dict[str, Any]) -> pd.DataFrame:
        """
        Simulasi koneksi ke sensor real-time (BACnet, Modbus, MQTT, OPC UA).
        Dalam implementasi nyata, ini akan menggunakan library khusus (pymodbus, paho-mqtt, dll).
        Disini kita return Mock Data atau Data kosong jika koneksi gagal (simulasi).
        """
        logger.info(f"Menghubungkan ke sensor via protocol: {protocol}")
        
        # Validasi Config
        if 'host' not in config or 'port' not in config:
            logger.error(f"Config tidak lengkap untuk {protocol}: {config}")
            raise ValueError("Host and Port required in config")

        try:
            # Simulasi Koneksi & Read
            # Disini kita hanya mensimulasikan delay dan potensi timeout
            import time
            time.sleep(0.5) # Simulasi latency
            
            logger.info(f"Koneksi berhasil ke {config['host']}:{config['port']}")
            
            if protocol.lower() == 'mqtt':
                try:
                    from ingestion.mqtt_adapter import MQTTAdapter
                    adapter = MQTTAdapter(
                        host=config['host'],
                        port=int(config['port']),
                        topics=config.get('topics', ['ecoaims/sensors/#']),
                        username=config.get('username'),
                        password=config.get('password'),
                        client_id=config.get('client_id'),
                        tls=bool(config.get('tls', False))
                    )
                    n_samples = int(config.get('n_samples', 10))
                    timeout = float(config.get('timeout_sec', 5.0))
                    df = adapter.read(n_samples=n_samples, timeout_sec=timeout)
                    if df.empty and config.get('allow_dummy', True):
                        df = pd.DataFrame({
                            'timestamp': pd.date_range(end=datetime.now(), periods=n_samples, freq='1min'),
                            'sensor_id': [config.get('sensor_id', 'MQTT_SENSOR')] * n_samples,
                            'value': np.random.normal(loc=220, scale=5, size=n_samples)
                        })
                except ImportError:
                    if config.get('allow_dummy', True):
                        n_samples = config.get('n_samples', 10)
                        df = pd.DataFrame({
                            'timestamp': pd.date_range(end=datetime.now(), periods=n_samples, freq='1min'),
                            'sensor_id': [config.get('sensor_id', 'MQTT_SENSOR')] * n_samples,
                            'value': np.random.normal(loc=220, scale=5, size=n_samples)
                        })
                    else:
                        raise
            else:
                proto = protocol.lower()
                if proto == 'modbus':
                    try:
                        from ingestion.modbus_adapter import ModbusAdapter
                        adapter = ModbusAdapter(
                            host=config['host'],
                            port=int(config['port']),
                            unit_id=int(config.get('unit_id', 1))
                        )
                        regs = config.get('registers', [{"address": 0, "count": 1, "name": config.get('sensor_id', 'MODBUS_REG')}])
                        df = adapter.read(registers=regs, n_samples=int(config.get('n_samples', 1)))
                        if df.empty and config.get('allow_dummy', True):
                            n_samples = config.get('n_samples', 10)
                            df = pd.DataFrame({
                                'timestamp': pd.date_range(end=datetime.now(), periods=n_samples, freq='1min'),
                                'sensor_id': [config.get('sensor_id', 'MODBUS_SENSOR')] * n_samples,
                                'value': np.random.normal(loc=220, scale=5, size=n_samples)
                            })
                    except ImportError:
                        if config.get('allow_dummy', True):
                            n_samples = config.get('n_samples', 10)
                            df = pd.DataFrame({
                                'timestamp': pd.date_range(end=datetime.now(), periods=n_samples, freq='1min'),
                                'sensor_id': [config.get('sensor_id', 'MODBUS_SENSOR')] * n_samples,
                                'value': np.random.normal(loc=220, scale=5, size=n_samples)
                            })
                        else:
                            raise
                elif proto == 'bacnet':
                    try:
                        from ingestion.bacnet_adapter import BacnetAdapter
                        adapter = BacnetAdapter(device_ip=config['host'])
                        objects = config.get('objects', [{"type": "analogInput", "instance": 1, "property": "presentValue", "name": config.get('sensor_id', 'BACNET_AI_1')}])
                        df = adapter.read(objects=objects)
                        if df.empty and config.get('allow_dummy', True):
                            n_samples = config.get('n_samples', 10)
                            df = pd.DataFrame({
                                'timestamp': pd.date_range(end=datetime.now(), periods=n_samples, freq='1min'),
                                'sensor_id': [config.get('sensor_id', 'BACNET_SENSOR')] * n_samples,
                                'value': np.random.normal(loc=220, scale=5, size=n_samples)
                            })
                    except ImportError:
                        if config.get('allow_dummy', True):
                            n_samples = config.get('n_samples', 10)
                            df = pd.DataFrame({
                                'timestamp': pd.date_range(end=datetime.now(), periods=n_samples, freq='1min'),
                                'sensor_id': [config.get('sensor_id', 'BACNET_SENSOR')] * n_samples,
                                'value': np.random.normal(loc=220, scale=5, size=n_samples)
                            })
                        else:
                            raise
                else:
                    n_samples = config.get('n_samples', 10)
                    df = pd.DataFrame({
                        'timestamp': pd.date_range(end=datetime.now(), periods=n_samples, freq='1min'),
                        'sensor_id': [config.get('sensor_id', 'S001')] * n_samples,
                        'value': np.random.normal(loc=220, scale=5, size=n_samples)
                    })
            self._log_metadata(f"sensor_{protocol}", f"{config['host']}:{config['port']}", len(df), "success")
            return df
            
        except Exception as e:
            logger.error("connect_sensor_failed protocol=%s host=%s port=%s", protocol, config.get("host"), config.get("port"), exc_info=True)
            raise

    def _standardize_timestamp(self, df: pd.DataFrame, source_type: str, cols: Union[List[str], str, None]) -> pd.DataFrame:
        """Standarisasi kolom timestamp ke format datetime pandas dan set timezone."""
        try:
            if source_type == 'nasa' and isinstance(cols, list):
                # NASA biasanya YEAR, MO, DY, HR
                # Mapping nama kolom jika perlu (disesuaikan dengan dataset user)
                rename_map = {c: c for c in cols} # Default identity
                # Coba deteksi nama kolom standar NASA jika cols diberikan generic
                # Asumsi user pass list kolom yang benar atau kita coba tebak
                
                # Logic sederhana: Gabungkan kolom menjadi datetime
                # Pastikan nama kolom sesuai dengan yang diharapkan pd.to_datetime (year, month, day, hour)
                # Contoh input cols: ['YEAR', 'MO', 'DY', 'HR']
                
                temp_df = df[cols].copy()
                # Rename ke standar pandas
                rename_map = {}
                for c in cols:
                    if 'YEAR' in c.upper(): rename_map[c] = 'year'
                    elif 'MO' in c.upper(): rename_map[c] = 'month'
                    elif 'DY' in c.upper() or 'DAY' in c.upper(): rename_map[c] = 'day'
                    elif 'HR' in c.upper() or 'HOUR' in c.upper(): rename_map[c] = 'hour'
                
                temp_df.rename(columns=rename_map, inplace=True)
                df['timestamp'] = pd.to_datetime(temp_df, errors="coerce", utc=(source_type == "nasa"))
                
            elif isinstance(cols, str):
                # Single column timestamp
                df['timestamp'] = pd.to_datetime(df[cols], errors="coerce", utc=(source_type == "nasa"))
            
            # Set Timezone jika belum ada, atau convert jika sudah ada
            if 'timestamp' in df.columns:
                ts = pd.to_datetime(df["timestamp"], errors="coerce")
                if getattr(ts.dt, "tz", None) is None:
                    if source_type == "nasa":
                        ts = ts.dt.tz_localize("UTC", ambiguous="NaT", nonexistent="NaT")
                    else:
                        ts = ts.dt.tz_localize(self.timezone_target, ambiguous="NaT", nonexistent="NaT")
                ts = ts.dt.tz_convert(self.timezone_target)
                df["timestamp"] = ts
            
            logger.info("Timestamp standardization complete.")
            return df
            
        except Exception as e:
            logger.warning("timestamp_standardization_failed source_type=%s", source_type, exc_info=True)
            return df

    def _log_metadata(self, source: str, path: str, row_count: int, status: str):
        entry = {
            "timestamp": datetime.now().isoformat(),
            "source": source,
            "path": path,
            "row_count": row_count,
            "status": status
        }
        self.metadata.append(entry)
        logger.info(f"Ingestion Log: {json.dumps(entry)}")

    def get_audit_trail(self) -> pd.DataFrame:
        return pd.DataFrame(self.metadata)

    def synchronize_timezones(self, dfs: List[pd.DataFrame], assume_source_tz: str = 'UTC') -> List[pd.DataFrame]:
        """
        Sinkronisasi timezone untuk beberapa DataFrame ke timezone target.
        """
        synced = []
        for df in dfs:
            d = df.copy()
            if 'timestamp' in d.columns:
                ts = pd.to_datetime(d['timestamp'], errors='coerce')
                try:
                    if ts.dt.tz is None:
                        ts = ts.dt.tz_localize(assume_source_tz).dt.tz_convert(self.timezone_target)
                    else:
                        ts = ts.dt.tz_convert(self.timezone_target)
                    d['timestamp'] = ts
                except Exception as e:
                    logger.warning(f"Gagal sinkronisasi timezone: {e}")
            synced.append(d)
        return synced
