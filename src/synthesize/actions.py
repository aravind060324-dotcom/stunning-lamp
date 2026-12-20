"""ActionIdeator — 3 concrete, theme-linked next steps (Phase 3 Block B)."""

from __future__ import annotations

import re
from typing import Literal

from src.schemas.models import ActionIdea, Theme
from src.synthesize.errors import SynthesizeError

Audience = Literal["Product", "Growth", "Support"]

_AUDIENCE_ROTATION: tuple[Audience, ...] = ("Product", "Growth", "Support")

# EC-SYN-06 — reject illegal / ToS-violating action wording.
_POLICY_BLOCKLIST = re.compile(
    r"(?i)\b("
    r"hack|exploit|scrape\s+login|bypass\s+(?:kyc|auth|authentication)|"
    r"bribe|insider\s+trading|manipulate\s+market|steal\s+data|"
    r"phishing|malware|ransomware"
    r")\b"
)

# Concrete templates keyed by theme id; fallback uses the theme label.
_ACTION_BY_THEME: dict[str, dict[Audience, str]] = {
    "onboarding": {
        "Product": (
            "Product: instrument the signup/OTP funnel and fix the top drop-off step "
            "with clearer empty and error states."
        ),
        "Growth": (
            "Growth: A/B test a shorter first-run checklist that surfaces mutual-fund "
            "and stocks paths after account creation."
        ),
        "Support": (
            "Support: publish a one-screen onboarding FAQ for OTP and registration "
            "failures with deep links into recovery."
        ),
    },
    "kyc": {
        "Product": (
            "Product: audit Aadhaar/PAN/eKYC failure codes and ship actionable in-app "
            "retry copy for the top three blockers."
        ),
        "Growth": (
            "Growth: measure KYC completion rate by entry channel and prioritize the "
            "segment with the largest unfinished funnel."
        ),
        "Support": (
            "Support: add a KYC status explainer with document checklist and estimated "
            "verification time in help center macros."
        ),
    },
    "payments": {
        "Product": (
            "Product: trace UPI/gateway timeouts on buy and SIP flows; add idempotent "
            "retry plus a clear pending-state banner."
        ),
        "Growth": (
            "Growth: reduce payment-abandonment by surfacing trusted payment methods "
            "first and confirming charge timing before submit."
        ),
        "Support": (
            "Support: equip agents with a payment-failure playbook covering deducted-"
            "but-not-credited cases and refund SLAs."
        ),
    },
    "statements": {
        "Product": (
            "Product: fix statement/tax PDF generation and download reliability; "
            "surface progress and a regenerate control when exports stall."
        ),
        "Growth": (
            "Growth: promote year-end statement access in-app before tax season with "
            "a one-tap export reminder."
        ),
        "Support": (
            "Support: document statement download steps and known PDF issues so "
            "tickets resolve without escalation."
        ),
    },
    "withdrawals": {
        "Product": (
            "Product: expose withdrawal/payout status timelines in-app and alert when "
            "a transfer exceeds the promised window."
        ),
        "Growth": (
            "Growth: clarify redemption expectations pre-submit to cut churn from "
            "surprise pending payouts."
        ),
        "Support": (
            "Support: create a pending-withdrawal triage macro with bank-ref lookup "
            "and standard update cadences."
        ),
    },
    "charts": {
        "Product": (
            "Product: profile chart/watchlist load times and fix the slowest view "
            "path reported in recent reviews."
        ),
        "Growth": (
            "Growth: highlight reliable chart defaults for new traders to reduce "
            "early confusion after first funding."
        ),
        "Support": (
            "Support: add a short charts troubleshooting guide for blank/graph lag "
            "reports."
        ),
    },
    "ipo": {
        "Product": (
            "Product: clarify IPO apply/allotment status screens and failure reasons "
            "before the next open issue window."
        ),
        "Growth": (
            "Growth: nudge eligible users with IPO readiness checks (KYC + funds) "
            "ahead of open."
        ),
        "Support": (
            "Support: prepare IPO allotment macros covering apply failures and "
            "listing-day status questions."
        ),
    },
    "mutual_funds": {
        "Product": (
            "Product: harden SIP setup and NAV confirmation UX where payment or "
            "mandate steps fail mid-flow."
        ),
        "Growth": (
            "Growth: test a simplified SIP starter path with clearer expected debit "
            "dates and mandate status."
        ),
        "Support": (
            "Support: publish SIP/mandate failure FAQs tied to the most common "
            "gateway and bank errors."
        ),
    },
    "support": {
        "Product": (
            "Product: reduce ticket volume by fixing the top self-serve dead-end "
            "linked from in-app help."
        ),
        "Growth": (
            "Growth: track CSAT on review-driven themes and prioritize product fixes "
            "that cut repeat contacts."
        ),
        "Support": (
            "Support: tighten chatbot handoff rules so unresolved KYC/payment cases "
            "reach a human within SLA."
        ),
    },
}


def ideate_actions(
    top_themes: list[Theme],
    *,
    action_count: int = 3,
) -> list[ActionIdea]:
    """
    Draft one concrete next step per top theme, rotating Product/Growth/Support.

    Each action carries theme_id (EC-SYN-05). Policy-unsafe wording is rejected
    (EC-SYN-06).
    """
    if len(top_themes) < action_count:
        raise SynthesizeError(
            f"need {action_count} top themes for actions; got {len(top_themes)}",
            code="EC-SYN-08",
        )

    actions: list[ActionIdea] = []
    for i, theme in enumerate(top_themes[:action_count]):
        audience = _AUDIENCE_ROTATION[i % len(_AUDIENCE_ROTATION)]
        text = _action_text(theme, audience)
        if _POLICY_BLOCKLIST.search(text):
            raise SynthesizeError(
                f"action failed policy check for theme {theme.id}",
                code="EC-SYN-06",
            )
        actions.append(ActionIdea(text=text, theme_id=theme.id))

    if len(actions) != action_count:
        raise SynthesizeError(
            f"expected {action_count} actions; got {len(actions)}",
            code="EC-SYN-08",
        )

    return actions


def _action_text(theme: Theme, audience: Audience) -> str:
    by_audience = _ACTION_BY_THEME.get(theme.id)
    if by_audience and audience in by_audience:
        return by_audience[audience]
    label = theme.label.strip() or theme.id
    return (
        f"{audience}: review the '{label}' theme in recent Groww feedback and ship "
        f"one concrete fix for the highest-severity path this week."
    )
