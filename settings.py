"""
settings.py - Preferências persistentes do usuário para o Ramaju Spec.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


def get_app_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = Path(base) / "RamajuSpec"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_default_reports_dir() -> str:
    docs = Path(os.path.expanduser("~")) / "Documents" / "RamajuSpec_Relatorios"
    return str(docs)


@dataclass
class UserPreferences:
    theme: str = "dark"
    refresh_interval_sec: int = 3
    auto_start_monitoring: bool = True
    notify_alerts: bool = True
    notify_reboot: bool = True
    notify_temp: bool = True
    notify_storage: bool = True
    notify_battery: bool = True
    reports_dir: str = ""
    privacy_mask_serial_in_whatsapp: bool = False
    privacy_store_local_history: bool = True
    sidebar_collapsed: bool = False
    technician_name: str = ""

    def __post_init__(self) -> None:
        if not self.reports_dir:
            self.reports_dir = get_default_reports_dir()
        if self.theme not in ("dark", "light"):
            self.theme = "dark"
        if self.refresh_interval_sec not in (2, 3, 5, 10, 15, 30):
            self.refresh_interval_sec = 3


def get_preferences_path() -> Path:
    return get_app_data_dir() / "preferences.json"


def load_preferences() -> UserPreferences:
    path = get_preferences_path()
    if not path.is_file():
        prefs = UserPreferences()
        save_preferences(prefs)
        return prefs
    try:
        raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        valid_fields = {f: raw[f] for f in UserPreferences.__dataclass_fields__ if f in raw}
        return UserPreferences(**valid_fields)
    except Exception:
        return UserPreferences()


def save_preferences(prefs: UserPreferences) -> None:
    path = get_preferences_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(prefs), ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
