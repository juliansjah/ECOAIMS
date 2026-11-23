import pandas as pd
from validation.physical_constraints_validator import validate_physical_constraints


def test_validate_physical_constraints_default_rules():
    df = pd.DataFrame({
        "GHI": [0.2, -0.1, 0.5],
        "wind_speed": [2.0, 3.0, -1.0],
        "total_energy_kWh": [10.0, 11.0, 12.0]
    })
    report = validate_physical_constraints(df)
    assert report["is_valid"] is False
    assert report["violations"]["GHI"]["count"] == 1
    assert report["violations"]["wind_speed"]["count"] == 1


def test_validate_physical_constraints_custom_rules():
    df = pd.DataFrame({"x": [1, 2, 3], "y": [5, 6, 7]})
    rules = [{"column": "x", "min": 0, "max": 3}, {"column": "y", "max": 10}]
    report = validate_physical_constraints(df, rules=rules)
    assert report["is_valid"] is True
    assert report["violations"] == {}
