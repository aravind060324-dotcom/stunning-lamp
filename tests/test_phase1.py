"""Phase 1 exit gate — ingest, normalize, window, scrub, persist (eval E1.*)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from src.config import load_pulse_config
from src.ingest import IngestError, run_ingest
from src.privacy import REDACTED, contains_pii
from src.schemas.models import Review

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = REPO_ROOT / "tests" / "fixtures"
AS_OF = date(2026, 12, 13)


def _cfg(**ingest_overrides):
    cfg = load_pulse_config()
    if ingest_overrides:
        cfg = cfg.model_copy(
            update={"ingest": cfg.ingest.model_copy(update=ingest_overrides)}
        )
    return cfg


def test_e1_1_import_and_e1_2_normalize(tmp_path: Path) -> None:
    out = tmp_path / "reviews.json"
    result = run_ingest(
        config=_cfg(),
        export_path=FIXTURES / "happy" / "groww_reviews.json",
        output_path=out,
        as_of=AS_OF,
    )
    assert len(result.reviews) >= 5
    sample = result.reviews[0]
    assert sample.id
    assert 1 <= sample.rating <= 5
    assert sample.text
    assert isinstance(sample.date, date)
    Review.model_validate(sample.model_dump())


def test_e1_3_window_bounds(tmp_path: Path) -> None:
    cfg = _cfg(window_weeks=10)
    result = run_ingest(
        config=cfg,
        export_path=FIXTURES / "happy" / "groww_reviews.json",
        output_path=tmp_path / "reviews.json",
        as_of=AS_OF,
    )
    start = date.fromisoformat(result.stats["window"]["window_start"])
    end = date.fromisoformat(result.stats["window"]["window_end"])
    assert end == AS_OF
    assert all(start <= r.date <= end for r in result.reviews)
    assert all(r.id != "old1" for r in result.reviews)


def test_e1_4_empty_window_aborts(tmp_path: Path) -> None:
    with pytest.raises(IngestError) as exc_info:
        run_ingest(
            config=_cfg(),
            export_path=FIXTURES / "EC-ING-02_outside_window" / "groww_reviews.json",
            output_path=tmp_path / "reviews.json",
            as_of=AS_OF,
        )
    assert exc_info.value.code == "EC-ING-02"
    assert "empty window" in str(exc_info.value).lower()


def test_e1_5_junk_and_dedupe(tmp_path: Path) -> None:
    result = run_ingest(
        config=_cfg(),
        export_path=FIXTURES / "happy" / "groww_reviews.json",
        output_path=tmp_path / "reviews.json",
        as_of=AS_OF,
    )
    assert result.stats["normalize"]["dropped_junk"] >= 1
    assert result.stats["deduped"] >= 1
    ids = [r.id for r in result.reviews]
    assert len(ids) == len(set(ids))
    # Latest duplicate for r2 kept
    r2 = next(r for r in result.reviews if r.id == "r2")
    assert r2.date == date(2026, 12, 12)
    assert "Still broken" in r2.text


def test_e1_6_pii_scrub(tmp_path: Path) -> None:
    result = run_ingest(
        config=_cfg(),
        export_path=FIXTURES / "EC-PII-01_email_in_body" / "groww_reviews.json",
        output_path=tmp_path / "reviews.json",
        as_of=AS_OF,
    )
    scrubbed = next(r for r in result.reviews if r.id == "p1")
    assert "leak@groww-test.example" not in (scrubbed.title or "")
    assert "99887" not in scrubbed.text
    assert "@trader_joe99" not in scrubbed.text
    assert REDACTED in (scrubbed.title or "") or REDACTED in scrubbed.text
    assert not contains_pii(scrubbed.title)
    assert not contains_pii(scrubbed.text)
    assert result.stats["scrub"]["scrub_hits"] >= 1


def test_e1_7_wrong_package(tmp_path: Path) -> None:
    with pytest.raises(IngestError) as exc_info:
        run_ingest(
            config=_cfg(),
            export_path=FIXTURES / "EC-ING-11_wrong_package" / "groww_reviews.json",
            output_path=tmp_path / "reviews.json",
            as_of=AS_OF,
        )
    assert exc_info.value.code == "EC-ING-11"


def test_e1_8_processed_write(tmp_path: Path) -> None:
    out = tmp_path / "processed" / "reviews.json"
    result = run_ingest(
        config=_cfg(),
        export_path=FIXTURES / "happy" / "groww_reviews.json",
        output_path=out,
        as_of=AS_OF,
    )
    assert out.is_file()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["count"] == len(result.reviews)
    for row in payload["reviews"]:
        Review.model_validate(row)
        assert "email" not in row
        assert "username" not in row
        assert not contains_pii(row.get("title"))
        assert not contains_pii(row.get("text"))


def test_e1_9_thin_corpus(tmp_path: Path) -> None:
    with pytest.raises(IngestError) as exc_info:
        run_ingest(
            config=_cfg(min_reviews=5),
            export_path=FIXTURES / "EC-ING-03_thin" / "groww_reviews.json",
            output_path=tmp_path / "reviews.json",
            as_of=AS_OF,
        )
    assert exc_info.value.code == "EC-ING-03"


def test_empty_export(tmp_path: Path) -> None:
    with pytest.raises(IngestError) as exc_info:
        run_ingest(
            config=_cfg(),
            export_path=FIXTURES / "EC-ING-01_empty_export" / "groww_reviews.json",
            output_path=tmp_path / "reviews.json",
            as_of=AS_OF,
        )
    assert exc_info.value.code == "EC-ING-01"


def test_bad_columns(tmp_path: Path) -> None:
    with pytest.raises(IngestError) as exc_info:
        run_ingest(
            config=_cfg(),
            export_path=FIXTURES / "EC-ING-04_bad_columns" / "groww_reviews.json",
            output_path=tmp_path / "reviews.json",
            as_of=AS_OF,
        )
    assert exc_info.value.code == "EC-ING-04"


def test_csv_export(tmp_path: Path) -> None:
    csv_path = tmp_path / "groww.csv"
    csv_path.write_text(
        "\n".join(
            [
                "id,rating,title,text,date,package_id,locale",
                "c1,2,KYC,KYC failed again,2026-12-01,com.nextbillion.groww,en_IN",
                "c2,1,Pay,UPI failed,2026-12-02,com.nextbillion.groww,en_IN",
                "c3,3,Withdraw,Pending payout,2026-12-03,com.nextbillion.groww,en_IN",
                "c4,2,Stmt,No PDF,2026-12-04,com.nextbillion.groww,en_IN",
                "c5,4,App,Works mostly,2026-12-05,com.nextbillion.groww,en_IN",
            ]
        ),
        encoding="utf-8",
    )
    result = run_ingest(
        config=_cfg(min_reviews=5),
        export_path=csv_path,
        output_path=tmp_path / "reviews.json",
        as_of=AS_OF,
    )
    assert len(result.reviews) == 5
