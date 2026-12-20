"""Locate the project and read YAML config files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = PROJECT_ROOT / "config"
# Written by the bulletin's "Đề xuất theo dõi" buttons. Curated files stay untouched; this overlay is
# merged on top of them, so a decision can be undone by removing its entry.
OVERRIDES = "watch_overrides.yaml"


def merge_overrides(name: str, data: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Apply followed companies and indicators on top of entities.yaml / indicators.yaml."""
    if name == "entities.yaml":
        rows = {row["id"]: row for row in data.get("entities", [])}
        for row in overrides.get("entities") or []:
            if isinstance(row, dict) and row.get("id"):
                if row["id"] in rows:
                    rows[row["id"]].update({key: value for key, value in row.items() if key != "id"})
                else:
                    data.setdefault("entities", []).append(dict(row))
                    rows[row["id"]] = data["entities"][-1]
    elif name == "indicators.yaml":
        known = {row["id"] for row in data.get("indicators", [])}
        for row in overrides.get("indicators") or []:
            if isinstance(row, dict) and row.get("id") and row["id"] not in known:
                data.setdefault("indicators", []).append(dict(row))
                known.add(row["id"])
        topics = {row["id"]: row for row in data.get("topics", [])}
        for row in overrides.get("topics") or []:
            if not isinstance(row, dict) or not row.get("id"):
                continue
            if row["id"] in topics:
                listed = topics[row["id"]].setdefault("indicators", [])
                listed.extend(item for item in row.get("indicators") or [] if item not in listed)
            else:
                data.setdefault("topics", []).append(dict(row, rules=row.get("rules") or []))
                topics[row["id"]] = data["topics"][-1]
    return data


def load_overrides(config_dir: Path | None = None) -> dict[str, Any]:
    path = (config_dir or CONFIG_DIR) / OVERRIDES
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_yaml(name: str, config_dir: Path | None = None) -> dict[str, Any]:
    path = (config_dir or CONFIG_DIR) / name
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if name in {"entities.yaml", "indicators.yaml"}:
        data = merge_overrides(name, data, load_overrides(config_dir))
    return data


def load_settings(config_dir: Path | None = None) -> dict[str, Any]:
    return load_yaml("settings.yaml", config_dir)
