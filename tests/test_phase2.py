"""Phase 2 exit gate — cluster ≤5, rank top 3, deterministic persist (eval E2.*)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from src.config import load_pulse_config
from src.ingest.pipeline import write_processed
from src.schemas.models import Review
from src.themes import ThemeError, run_themes
from src.themes.clusterer import compute_signal
from src.themes.ranker import rank_themes
from src.themes.seeds import UNCATEGORIZED_LABEL

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "themes"


def _cfg(**theme_overrides):
    cfg = load_pulse_config()
    if theme_overrides:
        cfg = cfg.model_copy(
            update={"themes": cfg.themes.model_copy(update=theme_overrides)}
        )
    return cfg


def _reviews_from_fixture(name: str) -> list[Review]:
    payload = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return [Review.model_validate(row) for row in payload["reviews"]]


def _write_corpus(tmp_path: Path, name: str) -> Path:
    reviews = _reviews_from_fixture(name)
    path = tmp_path / "reviews.json"
    write_processed(reviews, path, meta={"fixture": name})
    return path


def test_e2_1_loads_processed_only(tmp_path: Path) -> None:
    reviews_path = _write_corpus(tmp_path, "corpus_ranked.json")
    themes_path = tmp_path / "themes.json"
    result = run_themes(
        config=_cfg(),
        reviews_path=reviews_path,
        themes_path=themes_path,
    )
    assert themes_path.is_file()
    assert all(isinstance(r, Review) for r in result.reviews)
    # No raw export fields leaked into theme artifacts
    payload = json.loads(themes_path.read_text(encoding="utf-8"))
    assert "package_id" not in payload.get("theme_set", {})


def test_e2_2_theme_count_in_range(tmp_path: Path) -> None:
    result = run_themes(
        config=_cfg(),
        reviews_path=_write_corpus(tmp_path, "corpus_ranked.json"),
        themes_path=tmp_path / "themes.json",
    )
    n = len(result.theme_set.themes)
    assert 1 <= n <= 5


def test_e2_3_merge_over_five(tmp_path: Path) -> None:
    result = run_themes(
        config=_cfg(max_cluster=5),
        reviews_path=_write_corpus(tmp_path, "EC-THM-01_too_many.json"),
        themes_path=tmp_path / "themes.json",
    )
    assert len(result.theme_set.themes) <= 5
    assert result.stats["merges"] >= 1


def test_e2_4_theme_id_coverage(tmp_path: Path) -> None:
    result = run_themes(
        config=_cfg(),
        reviews_path=_write_corpus(tmp_path, "corpus_ranked.json"),
        themes_path=tmp_path / "themes.json",
    )
    assert all(r.theme_id for r in result.reviews)


def test_e2_5_top_three_when_enough(tmp_path: Path) -> None:
    result = run_themes(
        config=_cfg(),
        reviews_path=_write_corpus(tmp_path, "corpus_ranked.json"),
        themes_path=tmp_path / "themes.json",
    )
    assert len(result.theme_set.themes) >= 3
    assert len(result.top_themes) == 3


def test_e2_6_signal_orders_volume_severity(tmp_path: Path) -> None:
    result = run_themes(
        config=_cfg(),
        reviews_path=_write_corpus(tmp_path, "corpus_ranked.json"),
        themes_path=tmp_path / "themes.json",
    )
    # KYC: 3 reviews ratings 1,1,2 → signal = 3 + (4+4+3) = 14
    # Payments: 2 reviews 1,2 → 2 + (4+3) = 9
    by_id = {t.id: t for t in result.theme_set.themes}
    assert "kyc" in by_id and "payments" in by_id
    assert by_id["kyc"].signal > by_id["payments"].signal
    assert result.top_themes[0].id == "kyc"


def test_e2_7_determinism(tmp_path: Path) -> None:
    reviews_path = _write_corpus(tmp_path, "corpus_ranked.json")
    a = run_themes(
        config=_cfg(),
        reviews_path=reviews_path,
        themes_path=tmp_path / "themes_a.json",
    )
    b = run_themes(
        config=_cfg(),
        reviews_path=reviews_path,
        themes_path=tmp_path / "themes_b.json",
    )
    assert a.theme_set.model_dump() == b.theme_set.model_dump()
    assert [t.id for t in a.top_themes] == [t.id for t in b.top_themes]


def test_e2_8_persist_themes_and_reviews(tmp_path: Path) -> None:
    reviews_path = _write_corpus(tmp_path, "corpus_ranked.json")
    themes_path = tmp_path / "themes.json"
    result = run_themes(
        config=_cfg(),
        reviews_path=reviews_path,
        themes_path=themes_path,
    )
    assert themes_path.is_file()
    payload = json.loads(themes_path.read_text(encoding="utf-8"))
    assert "theme_set" in payload and "top_themes" in payload
    updated = json.loads(reviews_path.read_text(encoding="utf-8"))
    assert all(row.get("theme_id") for row in updated["reviews"])
    assert result.stats["theme_count"] == len(payload["theme_set"]["themes"])


def test_e2_sparse_allow_fewer(tmp_path: Path) -> None:
    result = run_themes(
        config=_cfg(sparse_policy="allow_fewer"),
        reviews_path=_write_corpus(tmp_path, "EC-THM-02_sparse.json"),
        themes_path=tmp_path / "themes.json",
    )
    assert len(result.theme_set.themes) >= 1
    assert len(result.top_themes) < 3
    assert all(t.id == "kyc" for t in result.theme_set.themes) or any(
        t.id == "kyc" for t in result.theme_set.themes
    )


def test_e2_sparse_abort(tmp_path: Path) -> None:
    with pytest.raises(ThemeError) as exc_info:
        run_themes(
            config=_cfg(sparse_policy="abort"),
            reviews_path=_write_corpus(tmp_path, "EC-THM-02_sparse.json"),
            themes_path=tmp_path / "themes.json",
        )
    assert exc_info.value.code == "EC-THM-02"


def test_tie_break_deterministic() -> None:
    from src.schemas.models import Theme

    themes = [
        Theme(id="b", label="Beta", review_ids=["1"], signal=10.0),
        Theme(id="a", label="Alpha", review_ids=["2"], signal=10.0),
    ]
    ranked = rank_themes(themes, top_n=2, ban_misc_in_top=False)
    assert [t.id for t in ranked] == ["a", "b"]


def test_misc_demoted_from_top() -> None:
    from src.schemas.models import Theme

    themes = [
        Theme(
            id="uncategorized",
            label=UNCATEGORIZED_LABEL,
            review_ids=["1", "2", "3"],
            signal=30.0,
        ),
        Theme(id="kyc", label="KYC", review_ids=["4"], signal=5.0),
        Theme(id="payments", label="Payments", review_ids=["5"], signal=4.0),
        Theme(id="ipo", label="IPO", review_ids=["6"], signal=3.0),
    ]
    top = rank_themes(themes, top_n=3, ban_misc_in_top=True)
    assert all(t.label.lower() != "uncategorized" for t in top)
    assert len(top) == 3


def test_compute_signal() -> None:
    reviews = [
        Review(
            id="1",
            rating=1,
            title=None,
            text="x",
            date=date(2026, 12, 1),
            theme_id="kyc",
        ),
        Review(
            id="2",
            rating=5,
            title=None,
            text="y",
            date=date(2026, 12, 1),
            theme_id="kyc",
        ),
    ]
    # count 2 + severity (4 + 0) = 6
    assert compute_signal(reviews) == 6.0
