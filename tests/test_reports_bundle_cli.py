from pathlib import Path

import pytest


fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")
testclient = pytest.importorskip("fastapi.testclient")

from api.qa_scorecard_fastapi import create_app
from scripts.generate_reports_bundle import generate_bundle

pytestmark = pytest.mark.skip(reason='TensorFlow/Metal GPU hang in pytest on Apple M1 — run standalone only')


def test_generate_reports_bundle_creates_csvs(tmp_path):
    out_dir = tmp_path / "output" / "reports"
    paths = generate_bundle(
        out_dir=str(out_dir),
        periods=120,
        seed=19,
        nasa_lat=None,
        nasa_lon=None,
        nasa_timeout_s=2.0,
    )
    for p in paths.__dict__.values():
        assert Path(p).exists()


def test_reports_files_routes_list_and_download(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    reports_dir = Path("output") / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("ECOAIMS_REPORTS_DIR", str(reports_dir.resolve()))
    (reports_dir / "weather_timeseries.csv").write_text("timestamp,temperature_c\n2026-01-01T00:00:00Z,25\n", encoding="utf-8")

    app = create_app()
    client = testclient.TestClient(app)

    r = client.get("/api/reports/list")
    assert r.status_code == 200
    data = r.json()
    assert data["count"] == 1
    assert data["reports"][0]["filename"] == "weather_timeseries.csv"

    d = client.get("/api/reports/download/weather_timeseries.csv")
    assert d.status_code == 200
    assert "timestamp,temperature_c" in d.text