import time
import logging
from typing import List, Dict, Any, Optional
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)

class ModbusAdapter:
    """
    Adapter Modbus TCP menggunakan pymodbus (opsional).
    Membaca holding registers sesuai konfigurasi dan mengembalikan DataFrame:
    timestamp, sensor_id, value
    """
    def __init__(self, host: str, port: int = 502, unit_id: int = 1):
        self.host = host
        self.port = int(port)
        self.unit_id = int(unit_id)
        self._client = None

    def _create_client(self):
        try:
            from pymodbus.client import ModbusTcpClient
        except Exception as e:
            raise ImportError("pymodbus not installed") from e
        client = ModbusTcpClient(host=self.host, port=self.port)
        return client

    def read(self, registers: List[Dict[str, Any]], n_samples: int = 1, sample_delay_s: float = 0.0) -> pd.DataFrame:
        """
        registers: list of dicts: {address: int, count: int, name: str, scale: float=1.0, offset: float=0.0}
        """
        self._client = self._create_client()
        if not self._client.connect():
            raise ConnectionError(f"Failed to connect Modbus TCP {self.host}:{self.port}")
        records = []
        try:
            for i in range(n_samples):
                ts = pd.Timestamp.utcnow()
                for reg in registers:
                    addr = int(reg.get("address", 0))
                    count = int(reg.get("count", 1))
                    name = str(reg.get("name", f"REG_{addr}"))
                    scale = float(reg.get("scale", 1.0))
                    offset = float(reg.get("offset", 0.0))
                    rr = self._client.read_holding_registers(addr, count=count, unit=self.unit_id)
                    if hasattr(rr, "registers") and isinstance(rr.registers, list) and len(rr.registers) > 0:
                        raw = rr.registers[0]
                        value = raw * scale + offset
                        records.append({"timestamp": ts, "sensor_id": name, "value": value})
                if sample_delay_s > 0 and i < (n_samples - 1):
                    time.sleep(sample_delay_s)
        finally:
            try:
                self._client.close()
            except Exception:
                pass
        df = pd.DataFrame(records)
        if "timestamp" in df.columns:
            df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
        return df
