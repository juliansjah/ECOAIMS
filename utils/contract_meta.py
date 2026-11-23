from __future__ import annotations

from typing import Any

CONTRACT_VERSION = "2026-03-13"
CONTRACT_HASH = "sha256-ecoaims-v1d"
REGISTRY_MANIFEST_ID = "ecoaims-contract-v1"


def contract_meta(manifest_id: str) -> dict[str, Any]:
    mid = str(manifest_id or "").strip()
    return {
        "contract_manifest_id": mid,
        "contract_manifest_version": CONTRACT_VERSION,
        "contract_manifest_hash": CONTRACT_HASH,
    }
