import os
import pandas as pd
import numpy as np
from ingestion.loader import DataIngestor
from ingestion.mqtt_adapter import MQTTAdapter

def test_ingestion_multi_source(tmp_path, monkeypatch):
    nasa_path = tmp_path / "nasa.csv"
    pln_path = tmp_path / "pln.csv"
    nasa_df = pd.DataFrame({
        "YEAR": [2023, 2023],
        "MO": [1, 1],
        "DY": [1, 1],
        "HR": [0, 1],
        "GHI": [100, 200]
    })
    pln_df = pd.DataFrame({
        "PERIODE": ["202301", "202302"],
        "PEMAKAIAN_KWH": [300, 320]
    })
    nasa_df.to_csv(nasa_path, index=False)
    pln_df.to_csv(pln_path, index=False)
    ing = DataIngestor(timezone_target="Asia/Jakarta")
    df_supply = ing.load_csv(str(nasa_path), source_type="nasa", timestamp_cols=["YEAR","MO","DY","HR"])
    df_pln = ing.load_csv(str(pln_path), source_type="pln", timestamp_cols="PERIODE")
    class _FakeClient:
        def __init__(self, adapter): self.adapter = adapter
        def username_pw_set(self,u,p): pass
        def tls_set(self): pass
        def connect(self,host,port,keepalive=30): pass
        def subscribe(self,t,qos=0): pass
        def loop_start(self):
            for i in range(5):
                msg = type("M", (), {"payload": bytes(f'{ {"timestamp":"2023-01-01T00:{i:02d}:00Z","sensor_id":"MQTT_TEST","value":{i}} }', 'utf-8')})
                self.adapter._on_message(self, None, msg)
        def loop_stop(self): pass
        def disconnect(self): pass
    def fake_create_client(self):
        return _FakeClient(self)
    monkeypatch.setattr(MQTTAdapter, "_create_client", fake_create_client)
    df_mqtt = ing.connect_sensor("mqtt", {"host":"localhost","port":1883,"topics":["ecoaims/sensors/test"],"n_samples":5,"timeout_sec":1.0})
    synced = ing.synchronize_timezones([df_supply, df_pln, df_mqtt], assume_source_tz="UTC")
    for d in synced:
        assert "timestamp" in d.columns
        assert isinstance(d["timestamp"].dtype, pd.DatetimeTZDtype)
    audit = ing.get_audit_trail()
    assert len(audit) >= 3
