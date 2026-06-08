import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data", "vending.db")

SENSOR_CONFIG = {
    "voltage_range": (0.0, 5.0),
    "weight_range": (0.0, 50000.0),
    "sample_rate": 100,
    "drift_threshold": 0.5,
    "settling_time_ms": 500,
}

ALGORITHM_CONFIG = {
    "filter_window_size": 5,
    "polyfit_degree": 3,
    "weight_tolerance_g": 5.0,
    "combination_max_depth": 5,
    "min_weight_delta_g": 2.0,
}

API_CONFIG = {
    "host": "0.0.0.0",
    "port": 5001,
    "debug": False,
}
