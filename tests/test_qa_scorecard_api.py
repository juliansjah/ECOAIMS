import json
import threading
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer
import pandas as pd

from qa_scorecard_api import _find_latest_date, _resolve_scorecard_path, create_handler


def test_find_latest_date_and_resolve(tmp_path):
    d = Path(tmp_path)
    (d / "qa_scorecard_20260306.json").write_text("[]", encoding="utf-8")
    (d / "qa_scorecard_20260307.csv").write_text("run_date,source\n20260307,merged\n", encoding="utf-8")
    latest = _find_latest_date(d)
    assert latest == "20260307"
    p = _resolve_scorecard_path(d, "20260307", "json")
    assert p.name == "qa_scorecard_20260307.csv"
    p2 = _resolve_scorecard_path(d, None, "csv")
    assert p2.name == "qa_scorecard_20260307.csv"


def test_api_latest_endpoint_json(tmp_path):
    d = Path(tmp_path)
    payload = [{"run_date": "20260307", "source": "merged", "flag_total": 10}]
    (d / "qa_scorecard_20260307.json").write_text(json.dumps(payload), encoding="utf-8")
    handler = create_handler(str(d))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/qa/scorecard/latest?format=json") as r:
            body = r.read().decode("utf-8")
            data = json.loads(body)
            assert isinstance(data, list)
            assert data[0]["source"] == "merged"
            assert data[0]["flag_total"] == 10
    finally:
        server.shutdown()
        server.server_close()


def test_api_date_endpoint_csv(tmp_path):
    d = Path(tmp_path)
    df = pd.DataFrame([{"run_date": "20260307", "source": "merged", "flag_total": 5}])
    df.to_csv(d / "qa_scorecard_20260307.csv", index=False)
    handler = create_handler(str(d))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/qa/scorecard/20260307?format=csv") as r:
            body = r.read().decode("utf-8")
            assert "run_date,source,flag_total" in body
            assert "20260307,merged,5" in body
    finally:
        server.shutdown()
        server.server_close()


def test_api_dates_endpoint(tmp_path):
    d = Path(tmp_path)
    (d / "qa_scorecard_20260306.json").write_text("[]", encoding="utf-8")
    (d / "qa_scorecard_20260307.csv").write_text("run_date,source\n20260307,merged\n", encoding="utf-8")
    handler = create_handler(str(d))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/qa/scorecard/dates") as r:
            body = r.read().decode("utf-8")
            data = json.loads(body)
            assert data["count"] == 2
            assert data["dates"] == ["20260307", "20260306"]
    finally:
        server.shutdown()
        server.server_close()


def test_api_metadata_endpoint(tmp_path):
    d = Path(tmp_path)
    (d / "qa_scorecard_20260306.json").write_text("[]", encoding="utf-8")
    (d / "qa_scorecard_20260306.csv").write_text("run_date,source\n20260306,merged\n", encoding="utf-8")
    handler = create_handler(str(d))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/qa/scorecard/metadata") as r:
            body = r.read().decode("utf-8")
            data = json.loads(body)
            assert data["count"] == 1
            assert data["items"][0]["date"] == "20260306"
            assert "json" in data["items"][0]["formats"]
            assert "csv" in data["items"][0]["formats"]
            assert data["items"][0]["formats"]["json"]["size_bytes"] > 0
    finally:
        server.shutdown()
        server.server_close()


def test_api_metadata_endpoint_with_date_filter(tmp_path):
    d = Path(tmp_path)
    (d / "qa_scorecard_20260306.json").write_text("[]", encoding="utf-8")
    (d / "qa_scorecard_20260307.csv").write_text("run_date,source\n20260307,merged\n", encoding="utf-8")
    handler = create_handler(str(d))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/qa/scorecard/metadata?date=20260306") as r:
            body = r.read().decode("utf-8")
            data = json.loads(body)
            assert data["count"] == 1
            assert data["items"][0]["date"] == "20260306"
    finally:
        server.shutdown()
        server.server_close()
