"""Phase 0 exit gate — layout, config load, schemas, invalid reject (eval E0.*)."""

from __future__ import annotations

import copy
import json
from datetime import date
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from src.config import ConfigError, load_pulse_config
from src.config.loader import DEFAULT_CONFIG_PATH, validate_pulse_config
from src.schemas.models import (
    ActionIdea,
    Quote,
    Review,
    Theme,
    ThemeSet,
    ThemeSummary,
    WeeklyPulse,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = REPO_ROOT / "src" / "schemas"


# --- E0.1 Layout ------------------------------------------------------------


@pytest.mark.parametrize(
    "rel",
    [
        "docs",
        "data/raw",
        "data/processed",
        "src/orchestrator",
        "src/ingest",
        "src/privacy",
        "src/themes",
        "src/synthesize",
        "src/validate",
        "src/deliver",
        "prompts",
        "config",
        "config/pulse.yaml",
    ],
)
def test_e0_1_layout(rel: str) -> None:
    path = REPO_ROOT / rel
    assert path.exists(), f"missing required path: {rel}"


# --- E0.2 / E0.3 / E0.4 Config ----------------------------------------------


def test_e0_2_config_loads() -> None:
    cfg = load_pulse_config()
    assert cfg is not None


def test_e0_3_product_keys() -> None:
    cfg = load_pulse_config()
    assert cfg.product.package_id == "com.nextbillion.groww"
    assert cfg.product.locale == "en_IN"
    assert cfg.product.name == "Groww"


def test_e0_4_caps() -> None:
    cfg = load_pulse_config()
    assert cfg.themes.max_cluster == 5
    assert cfg.pulse.top_themes == 3
    assert cfg.pulse.quote_count == 3
    assert cfg.pulse.action_count == 3
    assert cfg.pulse.max_words == 250
    assert 8 <= cfg.ingest.window_weeks <= 12


def test_default_config_path_points_at_repo_yaml() -> None:
    assert DEFAULT_CONFIG_PATH == REPO_ROOT / "config" / "pulse.yaml"
    assert DEFAULT_CONFIG_PATH.is_file()


# --- E0.5 Schemas -----------------------------------------------------------


def test_e0_5_json_schemas_present() -> None:
    for name in (
        "review.schema.json",
        "theme_set.schema.json",
        "weekly_pulse.schema.json",
        "pulse_config.schema.json",
    ):
        path = SCHEMA_DIR / name
        assert path.is_file(), f"missing schema: {name}"
        schema = json.loads(path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)


def test_e0_5_review_model_validates() -> None:
    Review(
        id="r1",
        rating=4,
        title="OK",
        text="App is fine",
        date=date(2026, 3, 1),
        theme_id=None,
    )


def test_e0_5_theme_set_model_validates() -> None:
    ThemeSet(
        themes=[
            Theme(id="t1", label="KYC", review_ids=["r1"], signal=10.0),
        ]
    )


def test_e0_5_theme_set_rejects_more_than_five() -> None:
    themes = [
        Theme(id=f"t{i}", label=f"T{i}", review_ids=[], signal=float(i))
        for i in range(6)
    ]
    with pytest.raises(Exception):
        ThemeSet(themes=themes)


def test_e0_5_weekly_pulse_model_validates() -> None:
    WeeklyPulse(
        week_of=date(2026, 3, 10),
        product="Groww",
        top_themes=[
            ThemeSummary(id="t1", label="KYC", signal=10),
            ThemeSummary(id="t2", label="Payments", signal=8),
            ThemeSummary(id="t3", label="Withdrawals", signal=5),
        ],
        quotes=[
            Quote(text="KYC took forever", review_id="r1", theme_id="t1"),
            Quote(text="Payment failed twice", review_id="r2", theme_id="t2"),
            Quote(text="Withdrawal pending", review_id="r3", theme_id="t3"),
        ],
        actions=[
            ActionIdea(text="Clarify KYC steps", theme_id="t1"),
            ActionIdea(text="Retry UX for payments", theme_id="t2"),
            ActionIdea(text="Status for withdrawals", theme_id="t3"),
        ],
        body_markdown="## Top themes\n...",
        doc_url=None,
    )


def test_pulse_yaml_matches_json_schema() -> None:
    schema = json.loads(
        (SCHEMA_DIR / "pulse_config.schema.json").read_text(encoding="utf-8")
    )
    raw = yaml.safe_load(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(raw)


# --- E0.6 Public-only docs --------------------------------------------------


def test_e0_6_public_only_docs() -> None:
    public_doc = (REPO_ROOT / "docs" / "public-export.md").read_text(encoding="utf-8")
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "public" in public_doc.lower()
    assert "login" in public_doc.lower() or "scrap" in public_doc.lower()
    assert "public" in readme.lower()


# --- E0.7 Invalid config reject (EC-CFG-01–03) ------------------------------


def _base_config() -> dict:
    return copy.deepcopy(
        yaml.safe_load(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
    )


def test_local_override_merged_over_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import src.config.loader as loader

    local = tmp_path / "pulse.local.yaml"
    local.write_text(
        "deliver:\n  doc_id: doc-local\n  email_to: me@example.com\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(loader, "LOCAL_CONFIG_PATH", local)

    cfg = load_pulse_config()
    assert cfg.deliver.doc_id == "doc-local"
    assert cfg.deliver.email_to == "me@example.com"
    assert cfg.deliver.title == "Groww Weekly Review Pulse"
    assert cfg.ingest.window_weeks == 10

    explicit = load_pulse_config(DEFAULT_CONFIG_PATH)
    assert explicit.deliver.doc_id == ""


def test_e0_7_missing_config_file(tmp_path: Path) -> None:
    missing = tmp_path / "nope.yaml"
    with pytest.raises(ConfigError) as exc_info:
        load_pulse_config(missing)
    assert exc_info.value.code == "EC-CFG-01"


@pytest.mark.parametrize("bad_weeks", [0, 7, 13, 20])
def test_e0_7_bad_window_weeks(bad_weeks: int) -> None:
    data = _base_config()
    data["ingest"]["window_weeks"] = bad_weeks
    with pytest.raises(ConfigError) as exc_info:
        validate_pulse_config(data)
    assert exc_info.value.code == "EC-CFG-02"


def test_e0_7_max_cluster_over_five() -> None:
    data = _base_config()
    data["themes"]["max_cluster"] = 6
    with pytest.raises(ConfigError) as exc_info:
        validate_pulse_config(data)
    assert exc_info.value.code == "EC-CFG-03"


def test_e0_7_top_themes_not_three() -> None:
    data = _base_config()
    data["pulse"]["top_themes"] = 4
    with pytest.raises(ConfigError) as exc_info:
        validate_pulse_config(data)
    assert exc_info.value.code == "EC-CFG-03"
