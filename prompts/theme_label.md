# Theme labeling prompt (optional LLM assist)

Use only when keyword seeds are insufficient. Prefer deterministic seeds in
`src/themes/seeds.py` for production runs (EC-THM-07).

## Task

Assign each scrubbed Groww review to at most one theme from this closed set
(or propose a short new label that will be merged to ≤5):

- Onboarding
- KYC
- Payments
- Statements
- Withdrawals
- Charts
- IPO
- Mutual Funds
- Support

## Rules

- Temperature 0 / seed fixed when an LLM is used.
- Do not invent reviewer quotes or PII.
- If uncertain, use Uncategorized (may be demoted from top 3).
- Output JSON: `{"review_id": "...", "theme_id": "...", "label": "..."}`.
