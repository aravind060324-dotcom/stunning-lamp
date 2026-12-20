# Public review export — ingest rules

**Public exports only.** The Review Pulse Agent must never scrape Google Play behind a login, automate ToS-violating capture, or pull reviewer identity beyond what a public export already contains.

## Allowed sources

| Allowed | Not allowed |
| --- | --- |
| Manual / public Play Store review exports you already have | Login-gated scraping or unofficial private APIs |
| Allowed feeds / dumps that mirror **public** listing reviews | Any automation that violates Google Play Terms of Service |
| Files placed under `data/raw/` by an operator | Storing usernames, emails, device IDs, or other PII in artifacts |

## Target product

| Field | Value |
| --- | --- |
| Product | Groww |
| Package id | `com.nextbillion.groww` |
| Locale | `en_IN` |
| Listing | https://play.google.com/store/apps/details?id=com.nextbillion.groww&hl=en_IN |

Configured in [`config/pulse.yaml`](../config/pulse.yaml). Importers must abort if export metadata disagrees with this package/locale (see EC-ING-11 / EC-CFG-05).

## How to place an export

1. Obtain a **public** review export for Groww (`com.nextbillion.groww`, locale `en_IN`) covering roughly the last **8–12 weeks**.
2. Copy the file into `data/raw/` (for example `data/raw/groww_reviews.csv` or `.json`).
3. Large raw exports are **gitignored** — do not commit them.
4. Run ingest:

```bash
python -m src.ingest --export data/raw/groww_reviews.json
```

Processed, PII-scrubbed output lands in `data/processed/reviews.json`.

## Expected export shape

**JSON (preferred)** — object with metadata + `reviews` array:

```json
{
  "package_id": "com.nextbillion.groww",
  "locale": "en_IN",
  "reviews": [
    {
      "id": "optional-stable-id",
      "rating": 1,
      "title": "optional",
      "text": "review body",
      "date": "2026-12-01"
    }
  ]
}
```

A bare JSON array of review objects is also accepted (no package check if metadata absent).

**CSV** — header row with aliased columns:

| Canonical | Aliases |
| --- | --- |
| `id` | `reviewId`, `review_id` |
| `rating` | `starRating`, `score`, `stars` |
| `title` | `reviewTitle`, `heading` |
| `text` | `content`, `body`, `review`, `reviewText` |
| `date` | `at`, `reviewDate`, `created_at`, `submittedAt` |

Optional CSV columns `package_id` / `locale` are checked when present. Sample fixtures used by tests live under `tests/fixtures/`.

## Privacy

- Strip or redact reviewer PII before any Docs/email artifact.
- Quotes in the weekly pulse must be **verbatim** and **anonymous**.
- See [`architecture.md`](./architecture.md) §8 and [`problemstatement.md`](./problemstatement.md) constraints.
