import os


def get_env(name: str, default: str) -> str:
    value = os.getenv(name, "").strip()
    return value if value else default


class Settings:
    def __init__(self) -> None:
        self.output_dir = get_env("ECOAIMS_OUTPUT_DIR", "output")
        self.supply_path = get_env("ECOAIMS_SUPPLY_PATH", "S_2006_2024.csv")
        self.demand_path = get_env("ECOAIMS_DEMAND_PATH", "D_2006_2024.csv")
        self.parquet_compression = get_env("ECOAIMS_PARQUET_COMPRESSION", "zstd")
        self.report_template = get_env("ECOAIMS_REPORT_TEMPLATE", "")
        self.preprocess_config = get_env("ECOAIMS_PREPROCESS_CONFIG", "")
        self.mqtt_host = get_env("ECOAIMS_MQTT_HOST", "")
        self.mqtt_port = int(get_env("ECOAIMS_MQTT_PORT", "1883"))
        self.mqtt_samples = int(get_env("ECOAIMS_MQTT_SAMPLES", "100"))
        self.mqtt_timeout = float(get_env("ECOAIMS_MQTT_TIMEOUT", "10"))


def load_settings() -> Settings:
    return Settings()
