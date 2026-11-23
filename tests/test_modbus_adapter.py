import pandas as pd
from ingestion.modbus_adapter import ModbusAdapter

class _FakeRR:
    def __init__(self, value):
        self.registers = [value]

class _FakeClient:
    def __init__(self):
        self._connected = True
    def connect(self): return True
    def close(self): pass
    def read_holding_registers(self, address, count=1, unit=1):
        return _FakeRR(address + 100)

def test_modbus_adapter_read(monkeypatch):
    adapter = ModbusAdapter(host="localhost", port=502, unit_id=1)
    monkeypatch.setattr(ModbusAdapter, "_create_client", lambda self: _FakeClient())
    regs = [{"address": 0, "count": 1, "name": "REG0", "scale": 1.0}]
    df = adapter.read(registers=regs, n_samples=3)
    assert len(df) == 3
    assert "sensor_id" in df.columns and "value" in df.columns
