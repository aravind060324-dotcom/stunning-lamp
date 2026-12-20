"""ThemeRanker — signal sort + top N with deterministic tie-break (Phase 2 Block C)."""

from __future__ import annotations

from src.schemas.models import Theme
from src.themes.errors import ThemeError
from src.themes.seeds import MISC_LABELS


def rank_themes(
    themes: list[Theme],
    *,
    top_n: int = 3,
    sparse_policy: str = "allow_fewer",
    ban_misc_in_top: bool = True,
) -> list[Theme]:
    """
    Sort by signal desc; ties by label asc, then id (EC-THM-04).

    When ban_misc_in_top, demote Misc/Uncategorized if alternatives exist (EC-THM-05).
    """
    if not themes:
        raise ThemeError("no themes to rank", code="EC-THM-02")

    ranked = sorted(
        themes,
        key=lambda t: (-t.signal, t.label.lower(), t.id),
    )

    if ban_misc_in_top:
        ranked = _demote_misc(ranked)

    if len(ranked) < top_n:
        if sparse_policy == "abort":
            raise ThemeError(
                f"only {len(ranked)} themes; need {top_n} (EC-THM-02)",
                code="EC-THM-02",
            )
        return list(ranked)

    return ranked[:top_n]


def _demote_misc(themes: list[Theme]) -> list[Theme]:
    preferred = [t for t in themes if t.label.lower() not in MISC_LABELS]
    misc = [t for t in themes if t.label.lower() in MISC_LABELS]
    if not preferred:
        return themes
    # Keep relative order within each group (already signal-sorted).
    return preferred + misc
