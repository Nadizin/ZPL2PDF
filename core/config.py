# -*- coding: utf-8 -*-
"""Persistência de configurações do usuário em %APPDATA%\\ZPL2PDF\\config.json."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


DEFAULT_CONFIG: dict[str, Any] = {
    "printer_name": "",
    "size": "4x6",
    "dpmm": "8",
    "strengthen": True,
    "remove_blank": False,
    "copies": 1,
    "fit_mode": "fit",
    "save_copy_on_print": False,
    "last_dir": "",
    "watch_dir": "",
}


def get_config_path() -> Path:
    appdata = os.environ.get("APPDATA")
    base_dir = Path(appdata) if appdata else Path.home()
    return base_dir / "ZPL2PDF" / "config.json"


def load_config() -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    path = get_config_path()
    try:
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for key, default_val in DEFAULT_CONFIG.items():
                    if key in raw and isinstance(raw[key], type(default_val)):
                        cfg[key] = raw[key]
                    elif key in raw and key in ("copies",) and isinstance(raw[key], (int, float)):
                        cfg[key] = max(1, int(raw[key]))
    except Exception:
        pass
    return cfg


def save_config(cfg: dict[str, Any]) -> bool:
    path = get_config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        merged = dict(DEFAULT_CONFIG)
        for key in DEFAULT_CONFIG:
            if key in cfg:
                merged[key] = cfg[key]
        path.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
        return True
    except Exception:
        return False
