import json
import time
import logging
from typing import List, Dict, Any, Optional
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)

class MQTTAdapter:
    """
    Adapter koneksi MQTT untuk membaca data sensor real-time.
    Menggunakan paho-mqtt jika tersedia. Payload diharapkan berupa JSON:
    { "timestamp": "...", "sensor_id": "...", "value": <numeric> }
    """
    def __init__(self, host: str, port: int = 1883, topics: Optional[List[str]] = None,
                 username: Optional[str] = None, password: Optional[str] = None,
                 client_id: Optional[str] = None, tls: bool = False):
        self.host = host
        self.port = int(port)
        self.topics = topics or ["ecoaims/sensors/#"]
        self.username = username
        self.password = password
        self.client_id = client_id
        self.tls = tls
        self._messages: List[Dict[str, Any]] = []
        self._client = None

    def _create_client(self):
        try:
            import paho.mqtt.client as mqtt
        except Exception as e:
            raise ImportError("paho-mqtt not installed") from e
        client = mqtt.Client(client_id=self.client_id or "ecoaims_adapter")
        if self.username and self.password:
            client.username_pw_set(self.username, self.password)
        if self.tls:
            client.tls_set()
        client.on_message = self._on_message
        return client

    def _on_message(self, client, userdata, msg):
        try:
            payload = msg.payload.decode("utf-8")
            data = json.loads(payload)
            self._messages.append(data)
        except Exception as e:
            logger.warning(f"Gagal parsing pesan MQTT: {e}")

    def read(self, n_samples: int = 50, timeout_sec: float = 5.0) -> pd.DataFrame:
        """
        Terhubung ke broker, subscribe topics, kumpulkan n_samples atau hingga timeout.
        Mengembalikan DataFrame berisi timestamp, sensor_id, value.
        """
        self._client = self._create_client()
        self._client.connect(self.host, self.port, keepalive=30)
        for t in self.topics:
            self._client.subscribe(t, qos=0)
        self._messages.clear()
        start = time.time()
        self._client.loop_start()
        try:
            while len(self._messages) < n_samples and (time.time() - start) < timeout_sec:
                time.sleep(0.05)
        finally:
            self._client.loop_stop()
            try:
                self._client.disconnect()
            except Exception:
                pass
        if not self._messages:
            return pd.DataFrame(columns=["timestamp", "sensor_id", "value"])
        df = pd.DataFrame(self._messages)
        if "timestamp" in df.columns:
            df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
        return df
