import pytest
from utils.config import load_settings

def test_load_settings():
    cfg = load_settings()
    assert cfg.output_dir == "output"
    assert cfg.supply_path == "S_2006_2024.csv"
    assert cfg.demand_path == "D_2006_2024.csv"
    assert cfg.mqtt_port == 1883