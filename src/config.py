from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except ImportError:
    # GitHub Actions injects secrets directly as environment variables.
    pass

ROOT = Path(__file__).resolve().parents[1]


def load_config() -> dict[str, Any]:
    config_path = ROOT / "config.yaml"
    with config_path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    cfg.setdefault("pipeline", {})
    cfg.setdefault("news", {})
    cfg.setdefault("broker_reports", {})
    cfg.setdefault("market", {})
    cfg.setdefault("watchlist", [])
    return cfg


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()
