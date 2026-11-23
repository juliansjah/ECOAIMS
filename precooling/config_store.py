from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from precooling.config_models import PrecoolingSettings
from api.database import SessionLocal
from api.models import AppConfig

logger = logging.getLogger(__name__)


class PrecoolingConfigStore:
    def __init__(self, base_dir: str = "output/precooling") -> None:
        self._base_dir = Path(base_dir)
        self._base_dir.mkdir(parents=True, exist_ok=True)
        self._saved_path = self._base_dir / "settings.json"
        self._active_path = self._base_dir / "settings_active.json"

    @property
    def saved_path(self) -> Path:
        return self._saved_path

    @property
    def active_path(self) -> Path:
        return self._active_path

    def _sanitize_zone_id(self, zone_id: str) -> str:
        raw = str(zone_id or "").strip()
        if not raw:
            return ""
        out = []
        for ch in raw:
            if ch.isalnum() or ch in {"_", "-"}:
                out.append(ch.lower())
            else:
                out.append("_")
        token = "".join(out).strip("_")
        return token[:80]

    def _db_key(self, base: str, zone_id: str | None) -> str:
        zid = self._sanitize_zone_id(str(zone_id or ""))
        if not zid:
            return base
        return f"{base}::{zid}"

    def _path_for(self, base_name: str, zone_id: str | None) -> Path:
        zid = self._sanitize_zone_id(str(zone_id or ""))
        if not zid:
            return self._base_dir / base_name
        zdir = self._base_dir / "zones" / zid
        zdir.mkdir(parents=True, exist_ok=True)
        return zdir / base_name

    def load_saved(self, zone_id: str | None = None) -> PrecoolingSettings | None:
        key = self._db_key("precooling_saved", zone_id)
        path = self._path_for("settings.json", zone_id)
        loaded = self._load_db(key) or self._load(path)
        return loaded

    def load_active(self, zone_id: str | None = None) -> PrecoolingSettings | None:
        key = self._db_key("precooling_active", zone_id)
        path = self._path_for("settings_active.json", zone_id)
        loaded = self._load_db(key) or self._load(path)
        return loaded

    def save_saved(self, settings: PrecoolingSettings, zone_id: str | None = None) -> None:
        key = self._db_key("precooling_saved", zone_id)
        path = self._path_for("settings.json", zone_id)
        self._save_db(key, settings)
        self._save(path, settings)

    def save_active(self, settings: PrecoolingSettings, zone_id: str | None = None) -> None:
        key = self._db_key("precooling_active", zone_id)
        path = self._path_for("settings_active.json", zone_id)
        self._save_db(key, settings)
        self._save(path, settings)

    def _load_db(self, key: str) -> PrecoolingSettings | None:
        try:
            with SessionLocal() as db:
                config = db.query(AppConfig).filter(AppConfig.key == key).first()
                if config and config.value:
                    return PrecoolingSettings.model_validate(config.value)
        except Exception:
            logger.warning("precooling_settings_db_load_failed key=%s", key, exc_info=True)
        return None

    def _save_db(self, key: str, settings: PrecoolingSettings) -> None:
        try:
            with SessionLocal() as db:
                payload = settings.model_dump(mode="json")
                config = db.query(AppConfig).filter(AppConfig.key == key).first()
                if config:
                    config.value = payload
                else:
                    config = AppConfig(key=key, value=payload)
                    db.add(config)
                db.commit()
        except Exception:
            logger.warning("precooling_settings_db_save_failed key=%s", key, exc_info=True)

    def _load(self, path: Path) -> PrecoolingSettings | None:
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return PrecoolingSettings.model_validate(raw)
        except Exception:
            logger.warning("precooling_settings_load_failed path=%s", str(path), exc_info=True)
            return None

    def _save(self, path: Path, settings: PrecoolingSettings) -> None:
        payload: dict[str, Any] = settings.model_dump(mode="json")
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
