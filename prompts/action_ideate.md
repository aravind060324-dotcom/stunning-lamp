# Action ideation prompt (optional LLM assist)

Prefer deterministic templates in `src/synthesize/actions.py` for production
runs. Use this prompt only when templates need enrichment.

## Task

Given three ranked Groww themes (id, label, signal, sample scrubbed reviews),
draft **exactly three** concrete next steps.

## Audience lens (rotate)

1. Product
2. Growth
3. Support

## Rules

- Bind each action to one `theme_id` from the top themes (EC-SYN-05).
- Be specific and shippable within a week — no vague “improve UX”.
- Never invent user quotes or PII.
- Do not recommend illegal, ToS-violating, or scrape/bypass steps (EC-SYN-06).
- Output JSON array:
  `[{"text": "...", "theme_id": "..."}, ...]` (length 3).
