"""
Legacy settings service (Flask, port 5000).

Source of truth untuk Precooling Engine + Settings adalah FastAPI Main API (port 8008):
- /api/precooling/*
- /api/precooling/settings*
"""

from flask import Flask, request, jsonify
from pathlib import Path
from datetime import datetime, timezone
import json

app = Flask(__name__)
BASE_DIR = Path(__file__).resolve().parents[1]
STORE_DIR = BASE_DIR / "output" / "config"
STORE_FILE = STORE_DIR / "settings.json"

def load_settings():
    if STORE_FILE.exists():
        with open(STORE_FILE, "r") as f:
            return json.load(f)
    return {}

def save_settings(data):
    STORE_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "settings": data,
        "saved_at": datetime.now(timezone.utc).isoformat(),
    }
    with open(STORE_FILE, "w") as f:
        json.dump(payload, f, indent=2)
    return payload

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "time": datetime.now(timezone.utc).isoformat()})

@app.route("/settings", methods=["POST"])
def settings_post():
    try:
        data = request.get_json(force=True, silent=False)
        if not isinstance(data, dict):
            return jsonify({"status": "error", "error": "Invalid JSON payload"}), 400
        payload = save_settings(data)
        return jsonify({"status": "success", "store_file": str(STORE_FILE), "saved": payload})
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 500

@app.route("/settings", methods=["GET"])
def settings_get():
    current = load_settings()
    return jsonify({"status": "success", "store_file": str(STORE_FILE), "data": current})

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
