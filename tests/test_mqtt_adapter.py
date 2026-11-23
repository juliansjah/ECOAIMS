import json
import time
import types
from ingestion.mqtt_adapter import MQTTAdapter

class _FakeMsg:
    def __init__(self, payload_dict):
        self.payload = json.dumps(payload_dict).encode("utf-8")

class _FakeClient:
    def __init__(self, adapter: MQTTAdapter):
        self._adapter = adapter
        self.on_message = None
    def username_pw_set(self, u, p): pass
    def tls_set(self): pass
    def connect(self, host, port, keepalive=30): pass
    def subscribe(self, t, qos=0): pass
    def loop_start(self):
        for i in range(10):
            msg = _FakeMsg({
                "timestamp": f"2023-01-01T00:{i:02d}:00Z",
                "sensor_id": "MQTT_TEST",
                "value": i
            })
            self._adapter._on_message(self, None, msg)
    def loop_stop(self): pass
    def disconnect(self): pass

def test_adapter_collects_messages(monkeypatch):
    adapter = MQTTAdapter(host="localhost", port=1883, topics=["ecoaims/sensors/test"])
    def fake_create_client():
        return _FakeClient(adapter)
    monkeypatch.setattr(MQTTAdapter, "_create_client", lambda self: fake_create_client())
    df = adapter.read(n_samples=5, timeout_sec=1.0)
    assert len(df) >= 5
    assert "sensor_id" in df.columns and "value" in df.columns
