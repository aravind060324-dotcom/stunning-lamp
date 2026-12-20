"""Phase 6 exit gate — one run_pulse entrypoint, lock, validator always on (E6.*)."""

from __future__ import annotations

import inspect
import json
import shutil
from pathlib import Path

import pytest

from src.config import load_pulse_config
from src.orchestrator import OrchestratorError, run_pulse
from src.orchestrator.lock import RunLock
from src.orchestrator.pipeline import run_pulse as run_pulse_fn

REPO_ROOT = Path(__file__).resolve().parents[1]
HAPPY = REPO_ROOT / "tests" / "fixtures" / "happy" / "groww_reviews.json"
EMPTY = REPO_ROOT / "tests" / "fixtures" / "EC-ING-01_empty_export" / "groww_reviews.json"


def _cfg(**deliver_overrides):
    cfg = load_pulse_config()
    updates = {
        "doc_id": "doc-orch-1",
        "email_to": "ops@example.com",
        "mcp": cfg.deliver.mcp.model_copy(update={"mode": "stub"}),
    }
    updates.update(deliver_overrides)
    return cfg.model_copy(update={"deliver": cfg.deliver.model_copy(update=updates)})


def test_e6_1_entrypoint_completes(tmp_path: Path) -> None:
    export = tmp_path / "groww_reviews.json"
    shutil.copy(HAPPY, export)
    # Isolate processed artifacts under tmp by monkeypatching via export only;
    # run writes to default processed paths — use skip_deliver + cwd-safe tmp
    # by patching REPO paths through env-free absolute outputs in stages.
    # For unit test: skip_deliver avoids MCP; still full P1–P4.
    result = run_pulse(
        config=_cfg(),
        export_path=export,
        lock_path=tmp_path / "run.lock",
        status_path=tmp_path / "run_status.json",
        skip_deliver=True,
    )
    assert result.status == "ok"
    assert result.run_id
    assert (tmp_path / "run_status.json").is_file()
    status = json.loads((tmp_path / "run_status.json").read_text(encoding="utf-8"))
    assert status["status"] == "ok"
    assert "ingest" in status["stages_done"]
    assert "validate" in status["stages_done"]


def test_e6_2_sequence_order(tmp_path: Path) -> None:
    export = tmp_path / "groww_reviews.json"
    shutil.copy(HAPPY, export)
    result = run_pulse(
        config=_cfg(),
        export_path=export,
        lock_path=tmp_path / "run.lock",
        status_path=tmp_path / "run_status.json",
        dry_run=True,
    )
    status = json.loads((tmp_path / "run_status.json").read_text(encoding="utf-8"))
    stages = status["stages_done"]
    assert stages.index("ingest") < stages.index("themes")
    assert stages.index("themes") < stages.index("synthesize")
    assert stages.index("synthesize") < stages.index("validate")
    assert stages.index("validate") < stages.index("deliver")
    assert result.status == "ok"


def test_e6_3_concurrent_lock_aborts(tmp_path: Path) -> None:
    lock_path = tmp_path / "run.lock"
    with RunLock(lock_path, run_id="holder"):
        with pytest.raises(OrchestratorError) as exc_info:
            run_pulse(
                config=_cfg(),
                export_path=HAPPY,
                lock_path=lock_path,
                status_path=tmp_path / "run_status.json",
                skip_deliver=True,
            )
    assert exc_info.value.code == "EC-ORCH-02"


def test_e6_4_empty_export_aborts(tmp_path: Path) -> None:
    export = tmp_path / "empty.json"
    shutil.copy(EMPTY, export)
    with pytest.raises(OrchestratorError) as exc_info:
        run_pulse(
            config=_cfg(),
            export_path=export,
            lock_path=tmp_path / "run.lock",
            status_path=tmp_path / "run_status.json",
            skip_deliver=True,
        )
    assert exc_info.value.code.startswith("EC-ING")


def test_e6_5_validator_always_on() -> None:
    src = inspect.getsource(run_pulse_fn)
    assert "run_validate" in src
    assert "skip_validate" not in inspect.signature(run_pulse_fn).parameters


def test_e6_6_metadata_written(tmp_path: Path) -> None:
    export = tmp_path / "groww_reviews.json"
    shutil.copy(HAPPY, export)
    result = run_pulse(
        config=_cfg(),
        export_path=export,
        lock_path=tmp_path / "run.lock",
        status_path=tmp_path / "run_status.json",
        dry_run=True,
    )
    status = json.loads((tmp_path / "run_status.json").read_text(encoding="utf-8"))
    meta = status["meta"]
    assert meta.get("export_checksum")
    assert meta.get("review_count", 0) >= 5
    assert meta.get("top_theme_ids")
    assert "mail_status" in meta
    assert result.stats.get("review_count") == meta["review_count"]
