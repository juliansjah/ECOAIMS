from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException


def register_contract_routes(
    app: FastAPI,
    *,
    contracts: dict[str, dict[str, Any]],
    endpoint_map: dict[str, dict[str, str]],
    contract_version: str,
    contract_hash: str,
    registry_manifest_id: str,
) -> None:
    @app.get("/api/contracts/index")
    def contracts_index():
        return {
            "registry_version": contract_version,
            "manifests": [
                {"manifest_id": registry_manifest_id, "manifest_version": contract_version, "manifest_hash": contract_hash},
            ],
            "endpoint_map": endpoint_map,
            "count": len(endpoint_map),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    @app.get("/api/contracts/{manifest_id}")
    def contract_by_id(manifest_id: str):
        key = str(manifest_id or "").strip()
        if key == registry_manifest_id:
            legacy_endpoint_map: dict[str, Any] = {
                "GET /api/energy-data": {
                    "response": {
                        "required_fields": [
                            "contract_manifest_id",
                            "contract_manifest_version",
                            "contract_manifest_hash",
                            "timestamp",
                            "source",
                            "records",
                            "battery",
                            "solar",
                            "wind",
                            "grid",
                            "biofuel",
                        ]
                    }
                },
                "GET /api/reports/precooling-impact": {"response": {"required_fields": ["basis", "summary", "scenarios", "quality"]}},
                "GET /api/reports/precooling-impact/history": {"response": {"required_fields": ["rows"]}},
                "GET /api/reports/precooling-impact/filter-options": {"response": {"required_fields": ["zones", "streams"]}},
                "GET /api/reports/precooling-impact/session-detail": {"response": {"required_fields": ["record", "quality", "before_fidelity", "after_fidelity"]}},
                "GET /api/reports/precooling-impact/session-timeseries": {"response": {"required_fields": ["timestamps", "series"]}},
                "GET /api/precooling/settings": {
                    "response": {
                        "required_fields": [
                            "contract_manifest_id",
                            "contract_manifest_version",
                            "contract_manifest_hash",
                            "active",
                            "saved",
                            "draft",
                            "dirty",
                            "applied_at",
                            "updated_at",
                        ]
                    }
                },
                "GET /api/precooling/settings/default": {
                    "response": {"required_fields": ["contract_manifest_id", "contract_manifest_version", "contract_manifest_hash", "default"]}
                },
                "POST /api/precooling/settings": {
                    "response": {"required_fields": ["contract_manifest_id", "contract_manifest_version", "contract_manifest_hash", "status"]}
                },
                "POST /api/precooling/settings/validate": {
                    "response": {"required_fields": ["contract_manifest_id", "contract_manifest_version", "contract_manifest_hash", "ok", "valid", "errors"]}
                },
                "POST /api/precooling/settings/reset": {
                    "response": {"required_fields": ["contract_manifest_id", "contract_manifest_version", "contract_manifest_hash", "status"]}
                },
                "POST /api/precooling/settings/apply": {
                    "response": {"required_fields": ["contract_manifest_id", "contract_manifest_version", "contract_manifest_hash", "ok", "status", "errors"]}
                },
                "POST /api/precooling/apply": {
                    "response": {"required_fields": ["contract_manifest_id", "contract_manifest_version", "contract_manifest_hash", "status", "zone_id"]}
                },
                "POST /api/precooling/simulate": {
                    "response": {
                        "required_fields": [
                            "contract_manifest_id",
                            "contract_manifest_version",
                            "contract_manifest_hash",
                            "status",
                            "zone_id",
                            "schedule",
                            "comparison",
                            "kpi",
                            "explainability",
                            "constraint_check",
                            "alerts",
                            "audit_trail",
                        ]
                    }
                },
            }
            legacy_nested_shape: dict[str, Any] = {
                "records": "list",
                "battery": "object",
                "solar": "object",
                "wind": "object",
                "grid": "object",
                "biofuel": "object",
                "active": "object",
                "saved": "object",
                "draft": "object",
                "default": "object",
                "bundle": "object",
                "warnings": "list",
                "errors": "list",
                "basis": "string",
                "summary": "object",
                "scenarios": "list",
                "quality": "object",
                "rows": "list",
                "record": "object",
                "timestamps": "list",
                "series": "object",
                "schedule": "object",
                "comparison": "object",
                "kpi": "object",
                "explainability": "object",
                "constraint_check": "object",
                "alerts": "list",
                "audit_trail": "list",
            }
            endpoints: dict[str, Any] = {
                "GET /api/energy-data": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "timestamp": {"type": "string"},
                        "source": {"type": "string"},
                        "records": {"type": "list"},
                        "battery": {"type": "object", "required": {}},
                        "solar": {"type": "object", "required": {}},
                        "wind": {"type": "object", "required": {}},
                        "grid": {"type": "object", "required": {}},
                        "biofuel": {"type": "object", "required": {}},
                    },
                },
                "GET /api/reports/precooling-impact": {
                    "type": "object",
                    "required": {
                        "basis": {"type": "string"},
                        "summary": {"type": "object", "required": {}},
                        "scenarios": {"type": "list"},
                        "quality": {"type": "object", "required": {}},
                    },
                },
                "GET /api/reports/precooling-impact/history": {"type": "object", "required": {"rows": {"type": "list"}}},
                "GET /api/reports/precooling-impact/filter-options": {"type": "object", "required": {"zones": {"type": "list"}, "streams": {"type": "list"}}},
                "GET /api/reports/precooling-impact/session-detail": {
                    "type": "object",
                    "required": {
                        "record": {"type": "object", "required": {}},
                        "quality": {"type": "object", "required": {}},
                        "before_fidelity": {"type": "string"},
                        "after_fidelity": {"type": "string"},
                    },
                },
                "GET /api/reports/precooling-impact/session-timeseries": {"type": "object", "required": {"timestamps": {"type": "list"}, "series": {"type": "object", "required": {}}}},
                "GET /api/precooling/settings": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "active": {"type": "object", "required": {}},
                        "saved": {"type": "object", "required": {}},
                        "draft": {"type": "object", "required": {}},
                        "dirty": {"type": "bool"},
                        "applied_at": {"type": "string"},
                        "updated_at": {"type": "string"},
                    },
                },
                "GET /api/precooling/settings/default": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "default": {"type": "object", "required": {}},
                    },
                },
                "POST /api/precooling/settings": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "status": {"type": "string"},
                    },
                },
                "POST /api/precooling/settings/validate": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "ok": {"type": "bool"},
                        "valid": {"type": "bool"},
                        "errors": {"type": "list"},
                    },
                },
                "POST /api/precooling/settings/reset": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "status": {"type": "string"},
                    },
                },
                "POST /api/precooling/settings/apply": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "ok": {"type": "bool"},
                        "status": {"type": "string"},
                        "errors": {"type": "list"},
                    },
                },
                "GET /api/precooling/status_v2": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "active": {"type": "bool"},
                        "mode": {"type": "string", "nullable": True},
                        "zone_id": {"type": "string"},
                    },
                },
                "GET /api/precooling/schedule": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "zone_id": {"type": "string"},
                        "schedule": {"type": "object", "nullable": True, "required": {}},
                    },
                },
                "GET /api/precooling/scenarios": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "zone_id": {"type": "string"},
                        "comparison": {"type": "object", "required": {}},
                    },
                },
                "GET /api/precooling/kpi": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "zone_id": {"type": "string"},
                        "kpi": {"type": "object", "nullable": True, "required": {}},
                    },
                },
                "GET /api/precooling/alerts": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "zone_id": {"type": "string"},
                        "alerts": {"type": "list"},
                    },
                },
                "GET /api/precooling/audit": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "items": {"type": "list"},
                        "count": {"type": "number"},
                    },
                },
                "GET /api/precooling/zones": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "zones": {"type": "list"},
                        "count": {"type": "number"},
                    },
                },
                "POST /api/precooling/apply": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "status": {"type": "string"},
                        "zone_id": {"type": "string"},
                    },
                },
                "POST /api/precooling/simulate": {
                    "type": "object",
                    "required": {
                        "contract_manifest_id": {"type": "string"},
                        "contract_manifest_version": {"type": "string"},
                        "contract_manifest_hash": {"type": "string"},
                        "status": {"type": "string"},
                        "zone_id": {"type": "string"},
                        "schedule": {"type": "object", "required": {}},
                        "comparison": {"type": "object", "required": {}},
                        "kpi": {"type": "object", "required": {}},
                        "explainability": {"type": "object", "required": {}},
                        "constraint_check": {"type": "object", "required": {}},
                    },
                },
                "GET /diag/monitoring": {
                    "type": "object",
                    "required": {
                        "status": {"type": "string"},
                        "history": {"type": "object", "nullable": True, "required": {}},
                    },
                },
            }
            return {
                "manifest_id": registry_manifest_id,
                "manifest_version": contract_version,
                "manifest_hash": contract_hash,
                "contract_manifest_id": registry_manifest_id,
                "contract_manifest_version": contract_version,
                "contract_manifest_hash": contract_hash,
                "endpoints": endpoints,
                "endpoint_map": legacy_endpoint_map,
                "manifest": {"nested_shape": legacy_nested_shape},
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }
        item = contracts.get(key)
        if item is None:
            raise HTTPException(status_code=404, detail="contract manifest not found")
        return item

