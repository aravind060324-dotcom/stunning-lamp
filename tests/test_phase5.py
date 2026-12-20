"""Phase 5 exit gate — Docs-first MCP deliver + failure modes (EC-MCP-*)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from src.config import load_pulse_config
from src.config.loader import DEFAULT_CONFIG_PATH
from src.deliver import DeliverError, StubMcp, run_deliver
from src.deliver.gmail_client import build_email_body
from src.deliver.pipeline import resolve_mcp_url
from src.schemas.models import ActionIdea, Quote, ThemeSummary, WeeklyPulse
from src.validate.pipeline import write_validated
from src.validate.validator import ValidationResult


REPO_ROOT = Path(__file__).resolve().parents[1]


def _pulse() -> WeeklyPulse:
    return WeeklyPulse(
        week_of=date(2026, 12, 7),
        product="Groww",
        top_themes=[
            ThemeSummary(id="t1", label="KYC", signal=3.0),
            ThemeSummary(id="t2", label="Payments", signal=2.0),
            ThemeSummary(id="t3", label="Withdrawals", signal=1.0),
        ],
        quotes=[
            Quote(text="kyc stuck", review_id="r1", theme_id="t1"),
            Quote(text="upi failed", review_id="r2", theme_id="t2"),
            Quote(text="withdraw delay", review_id="r3", theme_id="t3"),
        ],
        actions=[
            ActionIdea(text="Product: fix KYC retry UX.", theme_id="t1"),
            ActionIdea(text="Growth: clarify UPI errors.", theme_id="t2"),
            ActionIdea(text="Support: publish withdraw SLA.", theme_id="t3"),
        ],
        body_markdown=(
            "# Groww Weekly Review Pulse — week of 2026-12-07\n\n"
            "## Top themes\n1. KYC\n2. Payments\n3. Withdrawals\n\n"
            "## User quotes\n1. kyc stuck\n2. upi failed\n3. withdraw delay\n\n"
            "## Action ideas\n1. a\n2. a\n3. a\n"
        ),
    )


def _write_validated(tmp_path: Path, *, deliverable: bool = True) -> Path:
    path = tmp_path / "pulse_validated.json"
    pulse = _pulse() if deliverable else None
    result = ValidationResult(
        deliverable=deliverable,
        pulse=pulse,
        violations=[],
        word_count=40,
        trim_attempts=0,
        log=[],
    )
    write_validated(result, path)
    return path


def _cfg(**deliver_overrides):
    cfg = load_pulse_config()
    updates = {
        "doc_id": "doc-groww-pulse-1",
        "email_to": "ops@example.com",
        "mcp": cfg.deliver.mcp.model_copy(update={"mode": "stub"}),
    }
    updates.update(deliver_overrides)
    deliver = cfg.deliver.model_copy(update=updates)
    return cfg.model_copy(update={"deliver": deliver})


def test_happy_path_docs_then_mail(tmp_path: Path):
    validated = _write_validated(tmp_path)
    stub = StubMcp()
    receipt = tmp_path / "delivery_receipt.json"
    run = run_deliver(
        config=_cfg(),
        validated_path=validated,
        receipt_path=receipt,
        transport=stub,
    )
    assert run.status == "ok"
    assert run.doc_url and "doc-groww-pulse-1" in run.doc_url
    assert run.mail_status == "sent"
    assert [name for name, _ in stub.calls] == ["append_to_google_doc", "send_email"]
    # Docs before mail
    assert stub.calls[0][0] == "append_to_google_doc"
    assert stub.calls[0][1]["document_id"] == "doc-groww-pulse-1"
    assert "add_timestamp" in stub.calls[0][1]
    payload = json.loads(receipt.read_text(encoding="utf-8"))
    assert payload["status"] == "ok"
    assert payload["doc_url"] == run.doc_url


def test_docs_fail_skips_mail_ec_mcp_02(tmp_path: Path):
    validated = _write_validated(tmp_path)
    stub = StubMcp(fail_docs=True)
    run = run_deliver(
        config=_cfg(),
        validated_path=validated,
        receipt_path=tmp_path / "receipt.json",
        transport=stub,
    )
    assert run.status == "failed"
    assert run.error_code == "EC-MCP-02"
    assert run.doc_url is None
    names = [name for name, _ in stub.calls]
    assert names and all(n == "append_to_google_doc" for n in names)
    assert "send_email" not in names
    # retries=2 → up to 3 Docs attempts, never mail
    assert 1 <= len(names) <= 3


def test_mail_fail_degraded_ec_mcp_03(tmp_path: Path):
    validated = _write_validated(tmp_path)
    stub = StubMcp(fail_mail=True)
    run = run_deliver(
        config=_cfg(),
        validated_path=validated,
        receipt_path=tmp_path / "receipt.json",
        transport=stub,
    )
    assert run.status == "degraded"
    assert run.error_code == "EC-MCP-03"
    assert run.doc_url
    assert [name for name, _ in stub.calls] == ["append_to_google_doc", "send_email"]


def test_missing_deliver_fields_ec_cfg_04(tmp_path: Path):
    validated = _write_validated(tmp_path)
    cfg = load_pulse_config(DEFAULT_CONFIG_PATH)
    with pytest.raises(DeliverError) as exc:
        run_deliver(
            config=cfg,
            validated_path=validated,
            receipt_path=tmp_path / "receipt.json",
            transport=StubMcp(),
        )
    assert exc.value.code == "EC-CFG-04"


def test_not_deliverable_aborts(tmp_path: Path):
    path = tmp_path / "bad.json"
    path.write_text(
        json.dumps(
            {
                "generated_at": "2026-12-14T00:00:00Z",
                "deliverable": False,
                "violations": [
                    {
                        "code": "EC-VAL-01",
                        "gate": "themes",
                        "message": "too many themes",
                    }
                ],
                "pulse": None,
                "meta": {},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(DeliverError) as exc:
        run_deliver(
            config=_cfg(),
            validated_path=path,
            receipt_path=tmp_path / "receipt.json",
            transport=StubMcp(),
        )
    assert exc.value.code == "EC-ORCH-05"


def test_email_prefers_doc_link(tmp_path: Path):
    pulse = _pulse()
    body = build_email_body(
        pulse=pulse,
        doc_url="https://docs.google.com/document/d/abc/edit",
        title="Groww Weekly Review Pulse",
    )
    assert "https://docs.google.com/document/d/abc/edit" in body
    assert "KYC" in body
    assert pulse.body_markdown not in body  # EC-MCP-08: not full dump


def test_pulse_mcp_url_env_override(monkeypatch: pytest.MonkeyPatch):
    cfg = load_pulse_config()
    monkeypatch.setenv("PULSE_MCP_URL", "https://example.up.railway.app/mcp")
    assert resolve_mcp_url(cfg) == "https://example.up.railway.app/mcp"


def test_dry_run_no_mcp_calls(tmp_path: Path):
    validated = _write_validated(tmp_path)
    stub = StubMcp()
    run = run_deliver(
        config=_cfg(),
        validated_path=validated,
        receipt_path=tmp_path / "receipt.json",
        transport=stub,
        dry_run=True,
    )
    assert run.status == "ok"
    assert stub.calls == []
    assert run.mail_status == "skipped_dry_run"


def test_config_loads_mcp_defaults():
    cfg = load_pulse_config()
    assert cfg.deliver.mcp.mode == "http"
    assert cfg.deliver.mcp.url == "https://reimagined-spoon-production.up.railway.app/mcp"
