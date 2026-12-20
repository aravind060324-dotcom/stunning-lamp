# Phase-Wise Implementation Plan — Groww Review Pulse Agent

Incremental build plan derived from [`architecture.md`](./architecture.md). Each phase has a clear exit criterion; later phases must not start until the prior phase’s exit gate passes.

---

## Master pipeline (all phases)

End-to-end block diagram: every phase as a stage, with the artifact that must exist before the next stage starts.

```mermaid
flowchart TB
  subgraph P0["PHASE 0 — Foundation"]
    P0A["0.1 Create repo layout"] --> P0B["0.2 Write pulse.yaml"]
    P0B --> P0C["0.3 Define Review / ThemeSet / WeeklyPulse schemas"]
    P0C --> P0D["0.4 Gitignore + public-export docs"]
    P0D --> P0E["0.5 EXIT: config loads + schemas checked in"]
  end

  subgraph P1["PHASE 1 — Ingest + Sanitize"]
    P1A["1.1 Import public export"] --> P1B["1.2 Normalize fields"]
    P1B --> P1C["1.3 Window filter 8–12 weeks"]
    P1C --> P1D["1.4 Drop junk + dedupe"]
    P1D --> P1E["1.5 Scrub PII"]
    P1E --> P1F["1.6 Write data/processed"]
    P1F --> P1G["1.7 EXIT: clean Review corpus"]
  end

  subgraph P2["PHASE 2 — Themes"]
    P2A["2.1 Load clean corpus"] --> P2B["2.2 Cluster ≤5 themes"]
    P2B --> P2C["2.3 Assign theme_id"]
    P2C --> P2D["2.4 Merge if >5"]
    P2D --> P2E["2.5 Score signal + rank"]
    P2E --> P2F["2.6 Select top 3"]
    P2F --> P2G["2.7 EXIT: ThemeSet persisted"]
  end

  subgraph P3["PHASE 3 — Synthesize"]
    P3A["3.1 Select 3 verbatim quotes"] --> P3B["3.2 Ideate 3 actions"]
    P3B --> P3C["3.3 Compose ≤250-word note"]
    P3C --> P3D["3.4 Build WeeklyPulse object"]
    P3D --> P3E["3.5 EXIT: draft on disk"]
  end

  subgraph P4["PHASE 4 — Validate"]
    P4A["4.1 Gate: theme counts"] --> P4B["4.2 Gate: quotes + actions"]
    P4B --> P4C["4.3 Gate: word budget"]
    P4C --> P4D["4.4 Gate: PII + verbatim"]
    P4D --> P4E["4.5 Pass → deliverable / Fail → violations"]
    P4E --> P4F["4.6 EXIT: only valid pulses"]
  end

  subgraph P5["PHASE 5 — MCP Deliver"]
    P5A["5.1 Preflight doc_id + email_to"] --> P5B["5.2 Docs via MCP"]
    P5B --> P5C["5.3 Capture doc_url"]
    P5C --> P5D["5.4 Gmail draft via MCP"]
    P5D --> P5E["5.5 EXIT: Doc + draft"]
  end

  subgraph P6["PHASE 6 — Orchestrate + Harden"]
    P6A["6.1 Single run_pulse entry"] --> P6B["6.2 Sequence P1→P5"]
    P6B --> P6C["6.3 Run metadata + locks"]
    P6D["6.4 Failure modes"] --> P6E["6.5 E2E dry run"]
    P6C --> P6D
    P6E --> P6F["6.6 EXIT: weekly-ready"]
  end

  P0 --> P1 --> P2 --> P3 --> P4 --> P5 --> P6
```

---

## Phase overview

> **MCP handoff — COMPLETE (2026-03-14):** External Google Docs / Gmail MCP is ready. Wire Phase **5** against it (no more stubs as the primary path). Phases **0–4** remain MCP-free.

| | |
| --- | --- |
| **Repo** | [aravind060324-dotcom/reimagined-spoon](https://github.com/aravind060324-dotcom/reimagined-spoon) |
| **Railway private URL** | `http://reimagined-spoon.railway.internal/mcp` (reachable only inside Railway private networking) |
| **Tools** | `append_to_google_doc` (`document_id`, `content`, `add_timestamp?`) · `send_email` (`to`, `subject`, `body`, `cc?`) |
| **Auth** | HTTP Bearer `MCP_AUTH_TOKEN` (env only; never commit) |
| **Local / Cursor** | Prefer public `https://<app>.up.railway.app/mcp` or stdio spawn of the same repo; override with `PULSE_MCP_URL` |

| Phase | Name | Architecture stages | Primary components | Outcome | MCP needed? |
| --- | --- | --- | --- | --- | --- |
| **0** | Foundation | — | Repo layout, `pulse.yaml`, schemas | Project skeleton + config | No |
| **1** | Ingest + Sanitize | S1–S2 | ReviewImporter, Normalizer, PiiScrubber | Clean 8–12 week review corpus | No |
| **2** | Themes | S3 | ThemeClusterer, ThemeRanker | ≤5 themes, top 3 ranked | No |
| **3** | Synthesize | S4 | QuoteSelector, ActionIdeator, PulseComposer | One-page pulse draft | No |
| **4** | Validate | S5 (gate) | PulseValidator | Constraint-safe artifact only | No |
| **5** | MCP Deliver | S5 | DocsMcpClient, GmailMcpClient | Doc published + email draft | **Yes — wired** |
| **6** | Orchestrate + Harden | Full pipeline | Orchestrator, failure modes | Single weekly run entrypoint | Yes (uses Phase 5 MCP) |

---

## Phase 0 — Foundation

**Goal:** Stand up the repo, config surface, and shared data contracts so every later phase plugs into the same shapes.

### Block-by-block diagram (every step)

```mermaid
flowchart TB
  START(["START Phase 0"]) --> S01

  subgraph B1["Block A — Repository skeleton"]
    S01["Step 0.1 Create root folders:<br/>docs/, data/, src/, prompts/, config/"]
    S01 --> S02["Step 0.2 Create data/raw/ and data/processed/"]
    S02 --> S03["Step 0.3 Create src packages:<br/>orchestrator, ingest, privacy,<br/>themes, synthesize, validate, deliver"]
    S03 --> S04["Step 0.4 Create empty module stubs<br/>per package __init__ / index"]
  end

  S04 --> S05

  subgraph B2["Block B — Configuration"]
    S05["Step 0.5 Create config/pulse.yaml"]
    S05 --> S06["Step 0.6 Set product.name = Groww"]
    S06 --> S07["Step 0.7 Set package_id =<br/>com.nextbillion.groww"]
    S07 --> S08["Step 0.8 Set locale = en_IN"]
    S08 --> S09["Step 0.9 Set ingest.window_weeks<br/>in 8..12"]
    S09 --> S10["Step 0.10 Set themes.max_cluster = 5"]
    S10 --> S11["Step 0.11 Set pulse.top_themes = 3<br/>quote_count = 3, action_count = 3"]
    S11 --> S12["Step 0.12 Set pulse.max_words = 250"]
    S12 --> S13["Step 0.13 Add deliver.doc_id / title<br/>and deliver.email_to placeholders"]
    S13 --> S14{"Step 0.14 Config schema valid?"}
    S14 -->|no| S05
    S14 -->|yes| S15
  end

  subgraph B3["Block C — Shared contracts"]
    S15["Step 0.15 Define Review schema<br/>id, rating, title, text, date, theme_id"]
    S15 --> S16["Step 0.16 Define Theme / ThemeSet schema<br/>≤5 themes, signal, review_ids"]
    S16 --> S17["Step 0.17 Define WeeklyPulse schema<br/>week_of, top_themes, quotes,<br/>actions, body_markdown, doc_url"]
    S17 --> S18["Step 0.18 Check schemas into repo<br/>(JSON Schema / types)"]
  end

  S18 --> S19

  subgraph B4["Block D — Safety docs"]
    S19["Step 0.19 Add .gitignore for large raw exports"]
    S19 --> S20["Step 0.20 Document public-export-only<br/>ingest (no login scraping)"]
    S20 --> S21["Step 0.21 Link problemstatement + architecture<br/>from README/docs index"]
  end

  S21 --> S22{"Step 0.22 EXIT GATE<br/>layout + yaml load + schemas?"}
  S22 -->|fail| S01
  S22 -->|pass| DONE(["Phase 0 COMPLETE<br/>→ unlock Phase 1"])
```

### Step definition table

| Step | Block | Action | Output |
| --- | --- | --- | --- |
| 0.1–0.4 | A | Create dirs + stubs | Empty package tree |
| 0.5–0.14 | B | Author + validate `pulse.yaml` | Loadable config |
| 0.15–0.18 | C | Define three core schemas | Shared contracts |
| 0.19–0.21 | D | Gitignore + public-source docs | Safe onboarding |
| 0.22 | Exit | Gate checklist | Phase 1 unlocked |

### Tasks (summary)

1. Create directory layout per architecture §9.
2. Add `config/pulse.yaml` with all keys from architecture §10.
3. Define `Review`, `ThemeSet` / `Theme`, `WeeklyPulse` schemas.
4. Add `.gitignore` for large `data/raw` exports if needed.
5. Document how to place a **public** review export (no login scraping).

### Exit criteria

- [ ] Layout and `pulse.yaml` exist and load
- [ ] Schemas for Review / ThemeSet / WeeklyPulse are checked in
- [ ] README or docs note: public exports only; package id + locale documented

### Depends on

- [`architecture.md`](./architecture.md), [`problemstatement.md`](./problemstatement.md)

---

## Phase 1 — Ingest + Sanitize

**Goal:** Load ~8–12 weeks of Groww public reviews into a canonical, PII-scrubbed corpus.

### Block-by-block diagram (every step)

```mermaid
flowchart TB
  START(["START Phase 1"]) --> S01

  subgraph B1["Block A — Import"]
    S01["Step 1.1 Locate public export<br/>in data/raw/ or allowed feed"]
    S01 --> S02{"Step 1.2 File exists<br/>and readable?"}
    S02 -->|no| E1(["ABORT: missing export"])
    S02 -->|yes| S03["Step 1.3 Read raw rows"]
    S03 --> S04{"Step 1.4 Package metadata<br/>matches Groww if present?"}
    S04 -->|no| E2(["ABORT: wrong app EC-ING-11"])
    S04 -->|yes| S05
  end

  subgraph B2["Block B — Normalize"]
    S05["Step 1.5 Map columns →<br/>id, rating, title, text, date"]
    S05 --> S06{"Step 1.6 Required fields present?"}
    S06 -->|no| E3(["ABORT: bad columns EC-ING-04"])
    S06 -->|yes| S07["Step 1.7 Stable id =<br/>export id or hash content+date"]
    S07 --> S08["Step 1.8 Parse dates;<br/>drop unparseable + count"]
    S08 --> S09["Step 1.9 Coerce ratings;<br/>log out-of-range"]
  end

  S09 --> S10

  subgraph B3["Block C — Window + junk"]
    S10["Step 1.10 Apply window_weeks<br/>filter (8–12)"]
    S10 --> S11{"Step 1.11 Any reviews<br/>in window?"}
    S11 -->|no| E4(["ABORT: empty window EC-ING-02"])
    S11 -->|yes| S12["Step 1.12 Drop empty title+text junk"]
    S12 --> S13["Step 1.13 Dedupe by id<br/>(keep latest date)"]
    S13 --> S14{"Step 1.14 Count ≥ min_reviews?"}
    S14 -->|no| E5(["ABORT: thin corpus EC-ING-03"])
    S14 -->|yes| S15
  end

  subgraph B4["Block D — PII scrub"]
    S15["Step 1.15 Scrub emails / phones in title+text"]
    S15 --> S16["Step 1.16 Scrub usernames / contact handles"]
    S16 --> S17["Step 1.17 Scrub device / order-like ids"]
    S17 --> S18["Step 1.18 Drop reviews emptied by scrub"]
    S18 --> S19{"Step 1.19 Still enough reviews?"}
    S19 -->|no| E5
    S19 -->|yes| S20
  end

  subgraph B5["Block E — Persist + verify"]
    S20["Step 1.20 Validate each row vs Review schema"]
    S20 --> S21["Step 1.21 Write data/processed/reviews.json"]
    S21 --> S22["Step 1.22 Smoke: sample scrub spot-check"]
    S22 --> S23{"Step 1.23 EXIT GATE<br/>schema + window + no PII?"}
    S23 -->|fail| S15
    S23 -->|pass| DONE(["Phase 1 COMPLETE<br/>→ unlock Phase 2"])
  end
```

### Step definition table

| Step | Block | Action | Fail closed? |
| --- | --- | --- | --- |
| 1.1–1.4 | A Import | Load public Groww export; verify app | Yes — abort |
| 1.5–1.9 | B Normalize | Canonical fields + stable ids | Yes — bad columns |
| 1.10–1.14 | C Window | 8–12 weeks; junk; dedupe; min size | Yes — empty/thin |
| 1.15–1.19 | D PII | Scrub title+text; drop emptied | Yes — thin after scrub |
| 1.20–1.23 | E Persist | Schema write + smoke | Exit gate |

### Tasks (summary)

1. **ReviewImporter** — public export, window filter, empty-window abort.
2. **ReviewNormalizer** — map to canonical fields; stable `id`.
3. Sanitize — drop junk; dedupe by `id`.
4. **PiiScrubber** — strip identifiers; write `data/processed/`.
5. Smoke test importer → normalizer → scrubber.

### Exit criteria

- [ ] Processed reviews match `Review` schema
- [ ] Window filter works (8–12 weeks)
- [ ] No PII fields retained in processed artifacts
- [ ] Empty/thin corpus aborts with a clear message

### Depends on

- Phase 0 schemas + config

---

## Phase 2 — Themes

**Goal:** Cluster clean reviews into at most 5 Groww-relevant themes and rank the top 3 for the pulse.

### Block-by-block diagram (every step)

```mermaid
flowchart TB
  START(["START Phase 2"]) --> S01

  subgraph B1["Block A — Load"]
    S01["Step 2.1 Load processed reviews"]
    S01 --> S02["Step 2.2 Load theme seeds optional<br/>onboarding, KYC, payments,<br/>statements, withdrawals"]
    S02 --> S03["Step 2.3 Load prompts/ if LLM labeling"]
  end

  S03 --> S04

  subgraph B2["Block B — Cluster"]
    S04["Step 2.4 Embed or label each review text"]
    S04 --> S05["Step 2.5 Group into candidate themes"]
    S05 --> S06["Step 2.6 Assign provisional theme_id"]
    S06 --> S07{"Step 2.7 theme_count ≤ 5?"}
    S07 -->|no| S08["Step 2.8 Merge lowest-signal / nearest themes"]
    S08 --> S07
    S07 -->|yes| S09["Step 2.9 Ensure no null theme_id<br/>EC-THM-06"]
    S09 --> S10["Step 2.10 Build Theme objects<br/>id, label, review_ids"]
  end

  S10 --> S11

  subgraph B3["Block C — Rank"]
    S11["Step 2.11 Compute signal =<br/>volume ± severity from ratings"]
    S11 --> S12["Step 2.12 Sort by signal;<br/>deterministic tie-break"]
    S12 --> S13{"Step 2.13 Enough themes<br/>for top 3?"}
    S13 -->|no| S14["Step 2.14 Apply EC-THM-02 policy<br/>abort or honest &lt;3 themes"]
    S13 -->|yes| S15["Step 2.15 Select top 3 themes"]
    S14 --> S16
    S15 --> S16
  end

  subgraph B4["Block D — Persist"]
    S16["Step 2.16 Assemble ThemeSet"]
    S16 --> S17["Step 2.17 Write data/processed/themes.json"]
    S17 --> S18["Step 2.18 Update reviews with final theme_id"]
    S18 --> S19{"Step 2.19 EXIT GATE<br/>1..5 themes + ranked top?"}
    S19 -->|fail| S08
    S19 -->|pass| DONE(["Phase 2 COMPLETE<br/>→ unlock Phase 3"])
  end
```

### Step definition table

| Step | Block | Action | Output |
| --- | --- | --- | --- |
| 2.1–2.3 | A Load | Corpus + seeds + prompts | Inputs ready |
| 2.4–2.10 | B Cluster | Label/group; hard merge to ≤5 | Themes with review_ids |
| 2.11–2.15 | C Rank | Signal + top 3 (or policy) | Ranked themes |
| 2.16–2.19 | D Persist | ThemeSet + updated reviews | Exit unlock Phase 3 |

### Tasks (summary)

1. **ThemeClusterer** — ≤5 themes; assign `theme_id`; merge if over.
2. **ThemeRanker** — signal; top 3 for pulse.
3. Persist `ThemeSet`.
4. Add `prompts/` if LLM-assisted labeling.

### Exit criteria

- [ ] Theme count ∈ [1, 5]
- [ ] Top 3 themes selected with non-empty `review_ids` where data allows
- [ ] Ranking is deterministic given the same corpus + config

### Depends on

- Phase 1 clean corpus

---

## Phase 3 — Synthesize

**Goal:** Produce the one-page weekly note content: top themes, 3 verbatim quotes, 3 action ideas.

### Block-by-block diagram (every step)

```mermaid
flowchart TB
  START(["START Phase 3"]) --> S01

  subgraph B1["Block A — Quotes"]
    S01["Step 3.1 Load top themes + scrubbed texts"]
    S01 --> S02["Step 3.2 Candidate snippets per top theme"]
    S02 --> S03["Step 3.3 Prefer diversity across themes"]
    S03 --> S04["Step 3.4 Pick 3 verbatim snippets"]
    S04 --> S05{"Step 3.5 Each quote ⊆ scrubbed corpus?"}
    S05 -->|no| S06["Step 3.6 Reject paraphrase EC-SYN-01<br/>re-select"]
    S06 --> S04
    S05 -->|yes| S07{"Step 3.7 Exactly 3 quotes?"}
    S07 -->|no| E1(["ABORT: EC-SYN-02<br/>do not invent quotes"])
    S07 -->|yes| S08
  end

  subgraph B2["Block B — Actions"]
    S08["Step 3.8 For each top theme context,<br/>draft concrete next steps"]
    S08 --> S09["Step 3.9 Bind each action to theme_id"]
    S09 --> S10["Step 3.10 Audience lens:<br/>Product / Growth / Support"]
    S10 --> S11{"Step 3.11 Exactly 3 actions<br/>and policy-safe?"}
    S11 -->|no| S08
    S11 -->|yes| S12
  end

  subgraph B3["Block C — Compose"]
    S12["Step 3.12 Draft section: Top themes"]
    S12 --> S13["Step 3.13 Draft section: User quotes"]
    S13 --> S14["Step 3.14 Draft section: Action ideas"]
    S14 --> S15["Step 3.15 Assemble body_markdown"]
    S15 --> S16{"Step 3.16 Word count ≤ max_words?"}
    S16 -->|no| S17["Step 3.17 Tighten prose trim pass"]
    S17 --> S15
    S16 -->|yes| S18["Step 3.18 Fill WeeklyPulse:<br/>week_of, product, top_themes,<br/>quotes, actions, body_markdown"]
  end

  S18 --> S19

  subgraph B4["Block D — Save draft"]
    S19["Step 3.19 Escape/plain-text quotes for safety"]
    S19 --> S20["Step 3.20 Write data/processed/pulse_draft.json"]
    S20 --> S21["Step 3.21 Write pulse_draft.md for humans"]
    S21 --> S22{"Step 3.22 EXIT GATE<br/>3+3+3 + verbatim + budget?"}
    S22 -->|fail| S04
    S22 -->|pass| DONE(["Phase 3 COMPLETE<br/>→ unlock Phase 4"])
  end
```

### Step definition table

| Step | Block | Action | Hard rule |
| --- | --- | --- | --- |
| 3.1–3.7 | A Quotes | Select 3 verbatim snippets | Never invent wording |
| 3.8–3.11 | B Actions | 3 grounded, theme-linked ideas | Policy-safe |
| 3.12–3.18 | C Compose | One-page note ≤250 words | Scannable sections |
| 3.19–3.22 | D Save | JSON + MD draft | Exit before validate |

### Tasks (summary)

1. **QuoteSelector** — 3 verbatim, theme-tied snippets.
2. **ActionIdeator** — 3 concrete next steps.
3. **PulseComposer** — themes → quotes → actions; fill `WeeklyPulse`.
4. Save draft under `data/processed/`.

### Exit criteria

- [ ] Pulse draft has exactly 3 themes highlighted, 3 quotes, 3 actions
- [ ] Quotes are substring matches of scrubbed review text (verbatim check)
- [ ] Word count within budget (or documented trim path for Phase 4)

### Depends on

- Phase 2 ThemeSet + ranked themes

---

## Phase 4 — Validate

**Goal:** Block delivery unless architecture §8 gates pass.

### Block-by-block diagram (every step)

```mermaid
flowchart TB
  START(["START Phase 4"]) --> S01

  S01["Step 4.1 Load pulse_draft + ThemeSet + corpus"] --> S02

  subgraph G1["Gate 1 — Theme counts"]
    S02{"Step 4.2 Clustered themes ≤ 5?"}
    S02 -->|no| V1["Violation: EC-VAL-01"]
    S02 -->|yes| S03{"Step 4.3 Pulse top_themes count OK<br/>per policy usually 3?"}
    S03 -->|no| V2["Violation: wrong top theme count"]
    S03 -->|yes| S04
  end

  subgraph G2["Gate 2 — Quotes + actions"]
    S04{"Step 4.4 Exactly 3 quotes?"}
    S04 -->|no| V3["Violation: EC-VAL-02 quotes"]
    S04 -->|yes| S05{"Step 4.5 Exactly 3 actions?"}
    S05 -->|no| V4["Violation: EC-VAL-02 actions"]
    S05 -->|yes| S06{"Step 4.6 Each quote verbatim in corpus?"}
    S06 -->|no| V5["Violation: EC-SYN-01"]
    S06 -->|yes| S07
  end

  subgraph G3["Gate 3 — Word budget"]
    S07{"Step 4.7 words body ≤ max_words?"}
    S07 -->|yes| S10
    S07 -->|no| S08{"Step 4.8 Trim attempts &lt; max?"}
    S08 -->|yes| S09["Step 4.9 Call composer tighten<br/>then re-enter gates"]
    S09 --> S02
    S08 -->|no| V6["Violation: EC-VAL-03"]
  end

  subgraph G4["Gate 4 — Privacy"]
    S10{"Step 4.10 PII scan clean on<br/>body + quotes?"}
    S10 -->|no| V7["Violation: EC-VAL-04"]
    S10 -->|yes| S11{"Step 4.11 Quotes anonymous<br/>no usernames?"}
    S11 -->|no| V7
    S11 -->|yes| S12
  end

  subgraph OUT["Result"]
    S12["Step 4.12 Mark pulse DELIVERABLE"]
    S12 --> S13["Step 4.13 Write pulse_validated.json"]
    V1 & V2 & V3 & V4 & V5 & V6 & V7 --> S14["Step 4.14 Collect structured violations"]
    S14 --> S15["Step 4.15 Mark NOT deliverable<br/>do not call MCP"]
    S13 --> S16{"Step 4.16 EXIT GATE<br/>tests green for all gates?"}
    S15 --> S16
    S16 -->|fail fixtures| S02
    S16 -->|pass| DONE(["Phase 4 COMPLETE<br/>→ unlock Phase 5"])
  end
```

### Step definition table

| Step | Gate | Check | On fail |
| --- | --- | --- | --- |
| 4.2–4.3 | Themes | ≤5 clustered; top themes OK | Structured violation |
| 4.4–4.6 | Quotes/actions | Counts + verbatim | Structured violation |
| 4.7–4.9 | Words | ≤250; trim loop | Reject after max trims |
| 4.10–4.11 | PII | Body + quotes clean | Fail closed |
| 4.12–4.16 | Result | Deliverable flag or violations | Exit / no MCP |

### Tasks (summary)

1. Implement all PulseValidator gates.
2. Word-budget fail → tighten → re-validate.
3. Return structured violations; never publish on failure.
4. Unit tests for each gate (pass + fail fixtures).

### Exit criteria

- [ ] Invalid pulses never marked deliverable
- [ ] Structured violation list returned on failure
- [ ] Gate tests green

### Depends on

- Phase 3 pulse draft

---

## Phase 5 — MCP Deliver

> **MCP ready:** Use [reimagined-spoon](https://github.com/aravind060324-dotcom/reimagined-spoon) over Streamable HTTP. Default in-cluster endpoint: `http://reimagined-spoon.railway.internal/mcp`. Stubs remain for unit tests only (`deliver.mcp.mode: stub`). Phase 6 reuses these clients.

**Goal:** Publish the validated pulse via Google Docs and create a Gmail draft — MCP-first only.

### Block-by-block diagram (every step)

```mermaid
flowchart TB
  START(["START Phase 5"]) --> S01

  subgraph B1["Block A — Preflight"]
    S01["Step 5.1 Load pulse_validated.json only"]
    S01 --> S02{"Step 5.2 deliverable == true?"}
    S02 -->|no| E0(["ABORT: nothing to deliver"])
    S02 -->|yes| S03["Step 5.3 Read deliver.doc_id / title<br/>and deliver.email_to"]
    S03 --> S04{"Step 5.4 Required deliver fields set?"}
    S04 -->|no| E1(["ABORT: EC-CFG-04"])
    S04 -->|yes| S05["Step 5.5 Echo preflight:<br/>doc target + recipient"]
    S05 --> S06{"Step 5.6 MCP workspace auth OK?"}
    S06 -->|no| E2(["ABORT: EC-MCP-01 re-auth"])
    S06 -->|yes| S07
  end

  subgraph B2["Block B — Google Docs FIRST"]
    S07["Step 5.7 Build Docs payload<br/>from body_markdown"]
    S07 --> S08["Step 5.8 Call MCP append_to_google_doc<br/>(document_id + content + add_timestamp)"]
    S08 --> S09{"Step 5.9 Docs call success?"}
    S09 -->|no| S10{"Step 5.10 Transient? retries left?"}
    S10 -->|yes| S11["Step 5.11 Backoff + retry Docs"]
    S11 --> S08
    S10 -->|no| E3(["ABORT: EC-MCP-02<br/>DO NOT send email"])
    S09 -->|yes| S12["Step 5.12 Capture doc_url / confirmation"]
    S12 --> S13["Step 5.13 Persist doc_url on WeeklyPulse"]
  end

  S13 --> S14

  subgraph B3["Block C — Gmail AFTER Docs"]
    S14["Step 5.14 Build email:<br/>Doc link + short summary (EC-MCP-08)"]
    S14 --> S15["Step 5.15 Call MCP send_email<br/>to self/alias"]
    S15 --> S16{"Step 5.16 Mail success?"}
    S16 -->|no| S17["Step 5.17 Report doc_url + mail error<br/>EC-MCP-03 degraded"]
    S16 -->|yes| S18["Step 5.18 Record mail status = ok"]
    S17 --> S19
    S18 --> S19
  end

  subgraph B4["Block D — Verify"]
    S19["Step 5.19 Write delivery_receipt.json"]
    S19 --> S20["Step 5.20 Manual dry-run checklist<br/>test Doc + inbox"]
    S20 --> S21{"Step 5.21 EXIT GATE<br/>Docs done; mail ok or reported?"}
    S21 -->|fail| S07
    S21 -->|pass| DONE(["Phase 5 COMPLETE<br/>→ unlock Phase 6"])
  end
```

### Ordering invariant (critical)

```mermaid
flowchart LR
  V["Validated pulse"] --> D["Docs MCP"]
  D -->|"success + doc_url"| M["Gmail MCP"]
  D -->|failure| X["STOP — no email"]
  M -->|failure| R["Return doc_url + error"]
  M -->|success| OK["Full delivery"]
```

### Step definition table

| Step | Block | Action | Rule |
| --- | --- | --- | --- |
| 5.1–5.6 | A Preflight | Validated only; config; auth | Fail closed |
| 5.7–5.13 | B Docs | `append_to_google_doc` + retries | Docs before mail |
| 5.14–5.18 | C Mail | `send_email` with Doc link + summary | Degrade with Doc URL |
| 5.19–5.21 | D Verify | Receipt + dry-run | Exit gate |

### Tasks (summary)

1. **DocsMcpClient** — Streamable HTTP → `append_to_google_doc` (`document_id`); capture `url`.
2. **GmailMcpClient** — Streamable HTTP → `send_email` to self/alias.
3. MCP auth via Bearer `MCP_AUTH_TOKEN` only (no bespoke OAuth in this repo).
4. Failure handling: Docs fail → no email; mail fail → report Doc URL (`EC-MCP-03`).
5. Config: `deliver.doc_id`, `deliver.email_to`, `deliver.mcp.url` (+ `PULSE_MCP_URL` override).
6. Manual dry-run against Railway MCP.

### Exit criteria

- [ ] Validated pulse appears in Google Docs via MCP
- [ ] Email reaches self or alias with Doc link (or short note body)
- [ ] No direct Google API client code in this repo’s happy path
- [ ] Partial failure behavior matches architecture §11

### Depends on

- Phase 4 validated pulse (`pulse_validated.json`, `deliverable=true`)
- MCP server [reimagined-spoon](https://github.com/aravind060324-dotcom/reimagined-spoon) reachable + `MCP_AUTH_TOKEN` set

---

## Phase 6 — Orchestrate + Harden

**Goal:** Single “run weekly pulse” entrypoint with run metadata, failure modes, and repeatable weekly use.

### Block-by-block diagram (every step)

```mermaid
flowchart TB
  START(["START Phase 6 / weekly run"]) --> S01

  subgraph B1["Block A — Entrypoint"]
    S01["Step 6.1 Invoke run_pulse<br/>CLI or agent"]
    S01 --> S02["Step 6.2 Load config/pulse.yaml"]
    S02 --> S03{"Step 6.3 Acquire run lockfile?"}
    S03 -->|no| E1(["ABORT: concurrent run EC-ORCH-02"])
    S03 -->|yes| S04["Step 6.4 Create run_id + run_status.json"]
    S04 --> S05["Step 6.5 Record export checksum + window"]
  end

  S05 --> S06

  subgraph B2["Block B — Pipeline sequence"]
    S06["Step 6.6 Run Phase 1 Ingest+Sanitize"]
    S06 --> S06a{"ok?"}
    S06a -->|no| FAIL["Write status failed<br/>release lock → EXIT"]
    S06a -->|yes| S07["Step 6.7 Run Phase 2 Themes"]
    S07 --> S07a{"ok?"}
    S07a -->|no| FAIL
    S07a -->|yes| S08["Step 6.8 Run Phase 3 Synthesize"]
    S08 --> S08a{"ok?"}
    S08a -->|no| FAIL
    S08a -->|yes| S09["Step 6.9 Run Phase 4 Validate"]
    S09 --> S09a{"deliverable?"}
    S09a -->|no| FAIL
    S09a -->|yes| S10["Step 6.10 Run Phase 5 Docs"]
    S10 --> S10a{"ok?"}
    S10a -->|no| FAIL
    S10a -->|yes| S11["Step 6.11 Run Phase 5 Mail"]
    S11 --> S11a{"ok?"}
    S11a -->|no| DEG["Step 6.12 Degraded:<br/>doc_url + mail error"]
    S11a -->|yes| S13
    DEG --> S13
  end

  subgraph B3["Block C — Metadata + harden"]
    S13["Step 6.13 Write run metadata:<br/>counts, themes, doc_url, mail status"]
    S13 --> S14["Step 6.14 Release lockfile"]
    S14 --> S15["Step 6.15 Configure MCP retry policy<br/>for transient errors"]
    S15 --> S16["Step 6.16 Ensure validator cannot be skipped<br/>EC-ORCH-05"]
    S16 --> S17["Step 6.17 E2E dry run on real public export"]
    S17 --> S18["Step 6.18 Verify problem-statement<br/>success checklist"]
    S18 --> S19{"Step 6.19 EXIT GATE<br/>one run → Doc + draft?"}
    S19 -->|fail| S06
    S19 -->|pass| DONE(["Phase 6 COMPLETE<br/>system weekly-ready"])
  end
```

### Full runtime swimlane (operator → artifacts)

```mermaid
flowchart LR
  OP["Operator"] --> ENT["run_pulse"]
  ENT --> LOCK["Lock + run_status"]
  LOCK --> RAW["data/raw export"]
  RAW --> CLEAN["processed reviews"]
  CLEAN --> TH["themes.json"]
  TH --> DR["pulse_draft"]
  DR --> VAL["pulse_validated"]
  VAL --> DOC["Google Doc"]
  DOC --> MAIL["Gmail draft"]
  MAIL --> META["run metadata"]
  META --> OP
```

### Step definition table

| Step | Block | Action | Output |
| --- | --- | --- | --- |
| 6.1–6.5 | A Entrypoint | Config, lock, run_id, checksum | Safe single flight |
| 6.6–6.12 | B Sequence | P1→P5 with abort/degrade | Doc + optional mail |
| 6.13–6.19 | C Harden | Metadata, retries, E2E, checklist | Weekly-ready system |

### Tasks (summary)

1. Orchestrator sequences Ingest → … → Docs → Mail.
2. CLI/agent entrypoint reading `pulse.yaml`.
3. Run metadata + empty/thin abort.
4. MCP retries; terminal errors for permanent fails.
5. E2E dry run; final success checklist.

### Exit criteria

- [ ] One command/agent run produces Docs pulse + Gmail draft
- [ ] Failure modes behave as architecture §11
- [ ] Success checklist from problem statement satisfied:
  - Reviews 8–12 weeks (public only)
  - ≤5 themes; top 3 + 3 quotes + 3 actions
  - Scannable ≤250 words; no PII
  - Docs + Gmail via MCP

### Depends on

- Phases 1–5 complete

---

## Cross-phase rules (apply always)

| Rule | Enforcement |
| --- | --- |
| Public reviews only | Importer policy; no login scraping |
| Max 5 themes / top 3 in pulse | Clusterer + Validator |
| Verbatim quotes, anonymous | QuoteSelector + PII scrub + Validator |
| ≤250 words | Composer + Validator |
| MCP-first Docs/Gmail | Deliver clients only call MCP tools |
| No invented content on thin data | Orchestrator abort |
| Docs before Mail | Phase 5 ordering invariant |
| Fail closed on S0 | Validator + orchestrator |

---

## Suggested build order (milestones)

| Milestone | Phases | Demoable result |
| --- | --- | --- |
| **M1 — Corpus ready** | 0–1 | Scrubbed Groww reviews on disk |
| **M2 — Insight ready** | 2–3 | Local weekly note (Markdown/JSON) |
| **M3 — Gate ready** | 4 | Only valid pulses pass |
| **M4 — Delivered** | 5–6 | Doc + email from one run — **MCP handoff done** (reimagined-spoon) |

```mermaid
flowchart TB
  M1["M1 Corpus ready<br/>Phases 0–1"] --> M2["M2 Insight ready<br/>Phases 2–3"]
  M2 --> M3["M3 Gate ready<br/>Phase 4"]
  M3 --> M4["M4 Delivered<br/>Phases 5–6"]
```

### Milestone block map

```mermaid
flowchart LR
  subgraph M1["M1"]
    A0["P0 Foundation"] --> A1["P1 Clean corpus"]
  end
  subgraph M2["M2"]
    A2["P2 Themes"] --> A3["P3 Pulse draft"]
  end
  subgraph M3["M3"]
    A4["P4 Validator gates"]
  end
  subgraph M4["M4"]
    A5["P5 MCP Docs+Mail"] --> A6["P6 Orchestrator"]
  end
  M1 --> M2 --> M3 --> M4
```

---

## Risk register (by phase)

| Phase | Risk | Mitigation |
| --- | --- | --- |
| 1 | Unclear/public-export format varies | Adapter per export shape; normalize early |
| 1 | Accidental PII leakage | Scrub before any theme/quote artifact; re-scan in Phase 4 |
| 2 | >5 natural themes or noisy labels | Hard merge cap; seed Groww-relevant labels |
| 3 | Model invents quotes | Verbatim substring assertion against scrubbed corpus |
| 5 | MCP auth / tool mismatch | Bindings locked: snake_case `document_id` / `add_timestamp`; Bearer on `/mcp`; probe tools at startup (`EC-MCP-07`) |
| 5 | `*.railway.internal` unreachable locally | Use public Railway URL or stdio locally; keep internal URL for in-cluster runs via `PULSE_MCP_URL` |
| 6 | Partial delivery confusion | Docs-first then mail; surface Doc URL on mail failure |

---

## Source

Phased from [`docs/architecture.md`](./architecture.md). Edge-case IDs referenced from [`edgecases.md`](./edgecases.md). Update this plan when component boundaries, MCP tools, or constraint gates change.
