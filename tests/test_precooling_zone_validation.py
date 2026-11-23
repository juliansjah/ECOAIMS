import pytest


fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")
testclient = pytest.importorskip("fastapi.testclient")

from precooling.api import router as precooling_router


def _client():
    app = fastapi.FastAPI()
    app.include_router(precooling_router)
    return testclient.TestClient(app)


def test_precooling_status_valid_zone_id():
    client = _client()
    r = client.get("/api/precooling/status?zone_id=floor1_a")
    assert r.status_code == 200
    data = r.json()
    assert data["contract_manifest_id"] == "precooling_status_contract"
    assert data["zone_id"] == "floor1_a"


def test_precooling_status_invalid_zone_id_400():
    client = _client()
    r = client.get("/api/precooling/status?zone_id=floor9_z")
    assert r.status_code == 400
    data = r.json()
    assert data["contract_manifest_id"] == "precooling_error_contract"
    assert data["error_code"] == "invalid_zone_id"


def test_precooling_apply_invalid_zone_id_400():
    client = _client()
    r = client.post("/api/precooling/apply", json={"zone_id": "office_a", "user": "t", "note": ""})
    assert r.status_code == 400
    data = r.json()
    assert data["contract_manifest_id"] == "precooling_error_contract"
    assert data["error_code"] == "invalid_zone_id"


def test_precooling_schedule_invalid_zone_id_400():
    client = _client()
    r = client.get("/api/precooling/schedule?zone_id=floor0_a")
    assert r.status_code == 400
    data = r.json()
    assert data["contract_manifest_id"] == "precooling_error_contract"
    assert data["error_code"] == "invalid_zone_id"


def test_precooling_simulate_invalid_zone_id_400():
    client = _client()
    r = client.post("/api/precooling/simulate", json={"zone_id": "floor2_z", "scenario": "optimized", "payload": {}})
    assert r.status_code == 400
    data = r.json()
    assert data["contract_manifest_id"] == "precooling_error_contract"
    assert data["error_code"] == "invalid_zone_id"


def test_precooling_zones_only_floor_1_to_3():
    client = _client()
    r = client.get("/api/precooling/zones")
    assert r.status_code == 200
    data = r.json()
    zone_ids = {z["zone_id"] for z in (data.get("zones") or [])}
    assert data["contract_manifest_id"] == "precooling_zones_contract"
    assert data["count"] == 9
    assert all(not zid.startswith("floor4_") for zid in zone_ids)


def test_precooling_selector_preview_endpoint_structure():
    client = _client()
    r = client.post(
        "/api/precooling/selector/preview",
        json={
            "zone_id": "floor1_a",
            "return_candidates": False,
            "payload": {
                "scenario": "optimized",
                "optimizer_backend": "grid",
                "selector_enabled": True,
                "selector_backend": "bandit",
                "selector_min_candidates": 3,
                "selector_epsilon": 0.0,
            },
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["contract_manifest_id"] == "precooling_selector_preview_contract"
    assert data.get("ok") in (True, False)
    if data.get("ok") is True:
        assert isinstance(data.get("selector_snapshot"), dict)
        assert isinstance(data.get("selected_candidate"), dict)


def test_precooling_simulate_includes_selector_snapshot_when_enabled():
    client = _client()
    r = client.post(
        "/api/precooling/simulate",
        json={
            "zone_id": "floor1_a",
            "scenario": "optimized",
            "payload": {
                "optimizer_backend": "grid",
                "selector_enabled": True,
                "selector_backend": "bandit",
                "selector_min_candidates": 999,
                "selector_epsilon": 0.0,
            },
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["contract_manifest_id"] == "precooling_simulate_contract"
    audit = data.get("audit_trail") or []
    selector_notes = [a for a in audit if isinstance(a, dict) and a.get("status") == "selector_snapshot"]
    assert len(selector_notes) >= 1
    snap = selector_notes[-1].get("selector_snapshot")
    assert isinstance(snap, dict)
    assert snap.get("backend") == "bandit"
    assert snap.get("fallback_used") is True
