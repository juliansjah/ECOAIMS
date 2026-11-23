# forecasting/ensemble/config.py
CONFIG = {
    "weights": {
        "short_horizon": {"DLinear": 0.4, "LightGBM": 0.4, "TCN": 0.2},  # <=6 jam
        "long_horizon":  {"DLinear": 0.5, "LightGBM": 0.5, "TCN": 0.0},   # >6 jam (TCN tidak dipakai)
    },
    "horizon_threshold": 24,  # steps, 24 steps = 6 jam (asumsi resolusi 15 menit)
    "fallback_ram_gb": 1.5,   # jika RAM free < 1.5 GB, skip TCN
    "tcn_max_horizon": 24,    # TCN hanya dipakai jika horizon <= 24 steps
}
