"""Load and validate config/pulse.yaml (EC-CFG-01–03)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from src.schemas.models import PulseConfig

# Repo root: .../Review Agent (parents: config -> src -> root)
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "pulse.yaml"
# Gitignored; holds private values (doc_id, email_to) merged over the default config.
LOCAL_CONFIG_PATH = REPO_ROOT / "config" / "pulse.local.yaml"


class ConfigError(Exception):
    """Raised when pulse config is missing or invalid."""

    def __init__(self, message: str, *, code: str | None = None) -> None:
        self.code = code
        super().__init__(message)


def load_pulse_config(path: Path | str | None = None) -> PulseConfig:
    """
    Load pulse.yaml and validate against PulseConfig.

    When no explicit path is given, config/pulse.local.yaml (if present) is
    deep-merged over the default config.

    Raises:
        ConfigError: missing file (EC-CFG-01) or invalid values (EC-CFG-02/03).
    """
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH

    if not config_path.is_file():
        raise ConfigError(
            f"config not found: {config_path}",
            code="EC-CFG-01",
        )

    raw = _read_yaml_mapping(config_path)
    if path is None and LOCAL_CONFIG_PATH.is_file():
        raw = _deep_merge(raw, _read_yaml_mapping(LOCAL_CONFIG_PATH))

    return validate_pulse_config(raw)


def _read_yaml_mapping(config_path: Path) -> dict[str, Any]:
    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {config_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError(f"config root must be a mapping: {config_path}")
    return raw


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def validate_pulse_config(data: dict[str, Any]) -> PulseConfig:
    """Validate an in-memory config dict (used by tests for bad fixtures)."""
    try:
        return PulseConfig.model_validate(data)
    except ValidationError as exc:
        code = _classify_config_error(exc)
        raise ConfigError(
            f"invalid pulse config ({code or 'EC-CFG'}): {exc}",
            code=code,
        ) from exc


def _classify_config_error(exc: ValidationError) -> str | None:
    """Map validation failures to edge-case codes where possible."""
    for err in exc.errors():
        loc = err.get("loc", ())
        if "window_weeks" in loc:
            return "EC-CFG-02"
        if "max_cluster" in loc or "top_themes" in loc:
            return "EC-CFG-03"
        if "package_id" in loc or "locale" in loc:
            return "EC-CFG-05"
    return None
