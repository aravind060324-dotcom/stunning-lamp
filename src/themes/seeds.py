"""Groww theme seeds for deterministic keyword labeling (Phase 2)."""

from __future__ import annotations

from dataclasses import dataclass

UNCATEGORIZED_ID = "uncategorized"
UNCATEGORIZED_LABEL = "Uncategorized"

# Labels treated as vague for top-3 demotion (EC-THM-05).
MISC_LABELS = frozenset(
    {
        "other",
        "misc",
        "miscellaneous",
        "uncategorized",
        "general",
    }
)


@dataclass(frozen=True, order=True)
class ThemeSeed:
    id: str
    label: str
    keywords: tuple[str, ...]


# Candidate seeds may exceed max_cluster; clusterer merges down (EC-THM-01).
# Order is stable; ids are lowercase slug-like.
GROWW_THEME_SEEDS: tuple[ThemeSeed, ...] = (
    ThemeSeed(
        id="onboarding",
        label="Onboarding",
        keywords=(
            "onboarding",
            "sign up",
            "signup",
            "sign-up",
            "otp",
            "register",
            "registration",
            "account opening",
            "new user",
        ),
    ),
    ThemeSeed(
        id="kyc",
        label="KYC",
        keywords=(
            "kyc",
            "verification",
            "aadhaar",
            "aadhar",
            "pan",
            "identity",
            "document upload",
            "ekyc",
        ),
    ),
    ThemeSeed(
        id="payments",
        label="Payments",
        keywords=(
            "payment",
            "payments",
            "upi",
            "pay",
            "gateway",
            "debit",
            "failed transaction",
            "money deducted",
            "autofill",
        ),
    ),
    ThemeSeed(
        id="statements",
        label="Statements",
        keywords=(
            "statement",
            "statements",
            "tax",
            "pdf",
            "download",
            "report",
            "pnl",
            "p&l",
            "capital gain",
        ),
    ),
    ThemeSeed(
        id="withdrawals",
        label="Withdrawals",
        keywords=(
            "withdraw",
            "withdrawal",
            "withdrawals",
            "payout",
            "redeem",
            "redemption",
            "bank transfer",
            "pending withdrawal",
        ),
    ),
    ThemeSeed(
        id="charts",
        label="Charts",
        keywords=(
            "chart",
            "charts",
            "graph",
            "candlestick",
            "watchlist",
            "portfolio screen",
        ),
    ),
    ThemeSeed(
        id="ipo",
        label="IPO",
        keywords=("ipo", "allotment", "listing gain", "apply ipo"),
    ),
    ThemeSeed(
        id="mutual_funds",
        label="Mutual Funds",
        keywords=(
            "mutual fund",
            "mutual funds",
            "sip",
            "nav",
            "mf",
            "lump sum",
            "lumpsum",
        ),
    ),
    ThemeSeed(
        id="support",
        label="Support",
        keywords=(
            "support",
            "customer care",
            "helpline",
            "chatbot",
            "no response",
            "ticket",
            "agent",
        ),
    ),
)


def seed_by_id(seed_id: str) -> ThemeSeed | None:
    for seed in GROWW_THEME_SEEDS:
        if seed.id == seed_id:
            return seed
    return None
