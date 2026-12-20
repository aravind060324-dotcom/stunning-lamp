# Edge Cases & Bug Resolution Plan — Groww Review Pulse Agent

Catalog of edge cases to design for **from day one**, plus a detailed plan to detect, triage, and fix bugs against [`architecture.md`](./architecture.md) and [`phasewiseimpplan.md`](./phasewiseimpplan.md).

Use this file as:

1. **Build-time checklist** — each phase must cover its edge cases before exit
2. **Fixture backlog** — every row should eventually have a failing-then-passing test or dry-run script
3. **Incident playbook** — how to resolve bugs when a weekly run fails or produces bad output

---

## 1. Severity & response model

| Severity | Meaning | Response |
| --- | --- | --- |
| **S0 — Blocker** | Wrong/unsafe delivery (PII leaked, invented quotes, Docs/email of invalid pulse) | Stop pipeline; fix before any publish; add regression fixture |
| **S1 — High** | Run fails or aborts incorrectly; stakeholders get no pulse | Fix in same milestone; orchestrator must surface clear error |
| **S2 — Medium** | Degraded quality (bad theme merge, weak actions, over-long note caught late) | Fix before phase exit; validator should catch where possible |
| **S3 — Low** | Cosmetic / logging / non-user-facing | Fix when touching the area |

**Default rule:** Prefer **fail closed** (abort, do not publish) over publishing a bad pulse.

```mermaid
flowchart TB
  BUG["Bug / edge case observed"] --> CLASS{"Classify severity"}
  CLASS -->|S0| STOP["Halt delivery<br/>scrub / recall if needed"]
  CLASS -->|S1| ABORT["Fail run with structured error"]
  CLASS -->|S2–S3| TRACK["Log + fixture + fix in phase"]
  STOP --> FIX["Root cause + regression test"]
  ABORT --> FIX
  TRACK --> FIX
  FIX --> GATE["Re-run phase exit criteria"]
```

---

## 2. Bug resolution plan (process)

### 2.1 From the beginning (Phase 0 onward)

| Step | Action | Owner artifact |
| --- | --- | --- |
| 1 | For each edge case below, add an ID (`EC-ING-01`, …) to the phase task list | This file + phase plan |
| 2 | Before coding a component, write the **expected behavior** as a test name or fixture note | `tests/fixtures/` or `data/fixtures/` |
| 3 | Implement happy path + edge handling together — do not defer S0/S1 | Component PR |
| 4 | Phase exit requires: all S0/S1 cases for that phase handled or explicitly waived | Phase checklist |
| 5 | Any production/dry-run failure → open bug with edge-case ID or new ID | Bug log (see §8) |

### 2.2 When a bug is found

1. **Reproduce** with smallest fixture (raw JSON/CSV slice or pulse JSON).
2. **Classify** severity (table above) and map to pipeline stage (Ingest → Deliver).
3. **Contain**
   - S0: do not call MCP; if already published, note Doc/email contents and scrub/append correction if required.
   - S1: ensure orchestrator exits non-zero with structured error (no silent empty Doc).
4. **Root cause** against component boundary (importer vs scrubber vs composer vs MCP).
5. **Fix** in the owning component; avoid patching symptoms in delivery.
6. **Regress** — add fixture named after edge-case ID; assert expected abort or output.
7. **Verify** full phase exit criteria + one end-to-end dry run if Deliver was involved.
8. **Log** resolution in §8 bug log template.

### 2.3 Definition of “resolved”

- [ ] Expected behavior matches this catalog
- [ ] Automated or scripted fixture passes
- [ ] No S0 path can reach Docs/Gmail
- [ ] Run metadata / error message is actionable

---

## 3. Edge-case catalog by phase

IDs: `EC-<AREA>-<nn>`. Areas: `CFG`, `ING`, `PII`, `THM`, `SYN`, `VAL`, `MCP`, `ORCH`.

### 3.1 Phase 0 — Foundation / config (`CFG`)

| ID | Edge case | Sev | Expected behavior | Detection | Resolution plan |
| --- | --- | --- | --- | --- | --- |
| EC-CFG-01 | Missing `pulse.yaml` | S1 | Abort with “config not found” | Startup load | Fail fast; document path |
| EC-CFG-02 | Invalid `window_weeks` (e.g. 0, 20, non-int) | S1 | Abort; only allow 8–12 (or configured bounds) | Schema validation | Clamp rejected; validate on load |
| EC-CFG-03 | `max_cluster` > 5 or `top_themes` ≠ 3 | S0/S1 | Reject config that violates problem constraints | Config schema | Hard-code ceilings in schema |
| EC-CFG-04 | Empty `email_to` / missing `doc_id` at deliver time | S1 | Abort before MCP if required fields blank | Pre-deliver check | Phase 5 gate; placeholders fail closed in prod mode |
| EC-CFG-05 | Wrong `package_id` / locale | S2 | Warn or abort if export metadata mismatches Groww | Importer cross-check | Compare export metadata to config |

**Phase 0 exit:** EC-CFG-01–03 covered by config loader tests.

---

### 3.2 Phase 1 — Ingest + sanitize (`ING`, `PII`)

| ID | Edge case | Sev | Expected behavior | Detection | Resolution plan |
| --- | --- | --- | --- | --- | --- |
| EC-ING-01 | Empty export file | S1 | Abort: “no reviews” | Row count == 0 | No invented reviews |
| EC-ING-02 | All reviews outside 8–12 week window | S1 | Abort: empty window | Post-filter count | Clear message with window dates |
| EC-ING-03 | Thin corpus (e.g. &lt; N usable texts) | S1 | Abort or warn per config; never invent themes/quotes | Threshold check | Define `min_reviews` in config; default abort |
| EC-ING-04 | Missing columns (no text/date/rating) | S1 | Abort with column list | Schema map | Adapter per export shape; fail if required missing |
| EC-ING-05 | Malformed dates / mixed timezones | S2 | Parse with explicit TZ policy; drop unparseable with count | Parse errors logged | Normalize to UTC/date-only; report dropped % |
| EC-ING-06 | Duplicate review ids / near-duplicates | S2 | Dedupe by `id`; optional text-hash dedupe | Id set size | Keep latest by date |
| EC-ING-07 | Empty title + empty text | S2 | Drop as junk | Filter | Do not feed clusterer |
| EC-ING-08 | Rating out of range / non-numeric | S2 | Coerce or drop; log | Validator | Keep text if rating null only if schema allows |
| EC-ING-09 | Non-English / Hinglish / emoji-only | S2 | Keep if in locale export; emoji-only → junk drop | Heuristic | Document; do not translate quotes |
| EC-ING-10 | Extremely long review text | S2 | Cap stored length for clustering; full text available for quote slice | Length guard | Truncate for embedding; quotes from original scrubbed |
| EC-ING-11 | Export from wrong app | S0 | Abort if package ≠ `com.nextbillion.groww` when metadata present | Metadata check | Hard fail |
| EC-PII-01 | Email / phone in review body | S0 | Scrub before any downstream artifact | Regex + validator re-scan | Redact to `[REDACTED]` |
| EC-PII-02 | Username / “contact me @…” patterns | S0 | Scrub | Pattern list | Extend scrub dictionary |
| EC-PII-03 | Device ID / order ID looking patterns | S0 | Scrub | Pattern list | Conservative redaction |
| EC-PII-04 | PII only in title, not body | S0 | Scrub both fields | Field coverage test | Title included in scrubber |
| EC-PII-05 | Scrub empties the only usable text | S1 | Drop review; if too many dropped → thin corpus abort | Post-scrub length | Count toward EC-ING-03 |

**Phase 1 exit:** Fixtures for empty window, bad columns, and at least one PII scrub case.

---

### 3.3 Phase 2 — Themes (`THM`)

| ID | Edge case | Sev | Expected behavior | Detection | Resolution plan |
| --- | --- | --- | --- | --- | --- |
| EC-THM-01 | Natural clusters &gt; 5 | S1 | Merge to ≤5 (never emit &gt;5) | Theme count assert | Hierarchical merge by similarity/signal |
| EC-THM-02 | Only 1–2 real themes in data | S2 | Emit 1–2 themes; pulse top_themes may be &lt;3 **or** pad only with honest “insufficient signal” — **never invent themes** | Theme count | Prefer abort or explicit “only N themes” in composer policy (document choice in config) |
| EC-THM-03 | All reviews identical / one spam phrase | S2 | Single theme; thin-signal abort if quotes not diverse enough | Entropy / unique text | Orchestrator policy |
| EC-THM-04 | Tie in ranking scores | S2 | Deterministic tie-break (e.g. label asc, then id) | Stable sort test | Document comparator |
| EC-THM-05 | Theme label too vague (“Other”, “Misc”) | S2 | Avoid as top-3 if alternatives exist; rename or merge | Label allow/deny list | Seed Groww labels; ban Misc in top 3 when possible |
| EC-THM-06 | Reviews with null `theme_id` after cluster | S1 | Assign to smallest theme or “Uncategorized” within ≤5; none left null | Null count | Post-cluster assert |
| EC-THM-07 | Non-deterministic LLM clustering | S2 | Temperature 0 / seed; cache by corpus hash | Flaky test detect | Snapshot ThemeSet for fixture corpus |

**Phase 2 exit:** EC-THM-01 and EC-THM-04 covered; policy for EC-THM-02 written in config.

---

### 3.4 Phase 3 — Synthesize (`SYN`)

| ID | Edge case | Sev | Expected behavior | Detection | Resolution plan |
| --- | --- | --- | --- | --- | --- |
| EC-SYN-01 | Model invents / paraphrases quote | S0 | Reject; quotes must be verbatim substrings of scrubbed text | Substring assert | Re-select from corpus; never publish paraphrases |
| EC-SYN-02 | Fewer than 3 usable quotes | S1 | Abort or reduce with explicit flag — default **abort** | Quote count | Do not pad with synthetic quotes |
| EC-SYN-03 | All best quotes from one theme | S2 | Prefer one quote per top theme when possible | Diversity check | Selection heuristic |
| EC-SYN-04 | Quote still contains PII after scrub miss | S0 | Validator catches; fail closed | PII re-scan | Fix scrubber; drop quote |
| EC-SYN-05 | Actions generic / not grounded | S2 | Require action ↔ theme id link | Schema field | Prompt + validate theme_id on each action |
| EC-SYN-06 | Actions recommend illegal/ToS-violating steps | S0 | Blocklist / review; reject pulse | Policy check | Regenerate actions |
| EC-SYN-07 | Pulse body &gt; 250 words | S2 | Composer trim pass; else fail at validate | Word count | Iterative tighten (max N attempts) |
| EC-SYN-08 | Pulse body empty sections | S1 | Fail compose | Section presence | Template must include themes, quotes, actions |
| EC-SYN-09 | Markdown/injection weirdness in review text | S2 | Escape or plain-text quotes in Doc/email | Render test | Sanitize `*` `_` etc. in quotes as plain |
| EC-SYN-10 | Conflicting reviews (love vs hate same feature) | S2 | Theme summary acknowledges split; quotes may show both sides if top themes allow | Manual quality | Composer prompt: note polarity if material |

**Phase 3 exit:** Verbatim quote assertion tests; word-budget trim path stubbed.

---

### 3.5 Phase 4 — Validate (`VAL`)

| ID | Edge case | Sev | Expected behavior | Detection | Resolution plan |
| --- | --- | --- | --- | --- | --- |
| EC-VAL-01 | Themes &gt; 5 slip through | S0 | Validator reject; no deliver | Gate C1 | Fix clusterer; never bypass |
| EC-VAL-02 | Wrong counts (≠3 quotes/actions/top themes) | S0 | Reject with structured violations | Gate C2 | List missing fields |
| EC-VAL-03 | Word budget fail after max trims | S1 | Reject; do not publish | Gate C3 | Manual edit or stricter prompt |
| EC-VAL-04 | PII found in final body | S0 | Reject | Gate C4 | Scrub + recompose |
| EC-VAL-05 | Validator false positive on PII | S2 | Tunable patterns; allowlist product terms (“KYC”) | Fixture corpus | Adjust patterns carefully |
| EC-VAL-06 | Bypass flag / “force publish” | S0 | **Disallow** in default config | Code review | No force flag for S0 gates |

**Phase 4 exit:** Unit tests for all four gates (pass + fail).

---

### 3.6 Phase 5 — MCP deliver (`MCP`)

| ID | Edge case | Sev | Expected behavior | Detection | Resolution plan |
| --- | --- | --- | --- | --- | --- |
| EC-MCP-01 | MCP auth expired / needsAuth | S1 | Abort with “re-auth Google Workspace MCP” | Tool error | Do not partial-write silently |
| EC-MCP-02 | Docs append fails | S1 | Retry once/twice; then stop; **do not** send email claiming success | Error type | Exponential backoff for transient |
| EC-MCP-03 | Docs succeeds, email fails | S1 | Report Doc URL + mail error; exit degraded success/fail code | Partial status | Orchestrator run report |
| EC-MCP-04 | Email succeeds, Docs failed (if ordered wrong) | S0 | **Prevent** by Docs-first ordering | Sequence assert | Always Docs then Mail |
| EC-MCP-05 | Duplicate weekly append (re-run same week) | S2 | Idempotent section header with `week_of` or overwrite policy | Doc structure | Config: append vs replace section |
| EC-MCP-06 | Wrong Doc / wrong recipient | S0 | Confirm config in dry-run; prod checklist | Preflight print | Echo doc id + email_to before write |
| EC-MCP-07 | Tool schema mismatch (`send_email` vs draft) | S1 | Adapter to available MCP tool; document limitation | Integration smoke | Probe tools at startup |
| EC-MCP-08 | Oversized email body | S2 | Prefer Doc link + short summary | Size check | Truncate email; full text in Doc |
| EC-MCP-09 | MCP timeout mid-write | S1 | Treat as unknown; verify Doc before retry append | Timeout | Avoid duplicate full dumps without week marker |

**Phase 5 exit:** Dry-run proves Docs-first; EC-MCP-02/03 simulated.

---

### 3.7 Phase 6 — Orchestrator (`ORCH`)

| ID | Edge case | Sev | Expected behavior | Detection | Resolution plan |
| --- | --- | --- | --- | --- | --- |
| EC-ORCH-01 | Mid-pipeline crash after partial processed files | S1 | Leave clear run status; next run safe to re-ingest | Run lock / status file | Write `run_status.json` per stage |
| EC-ORCH-02 | Concurrent two weekly runs | S2 | Lockfile; second run aborts | Lock exists | Single-flight |
| EC-ORCH-03 | Stale processed data used instead of new export | S2 | Bind run to export checksum + window | Checksum in metadata | Invalidate cache on new raw file |
| EC-ORCH-04 | Silent success with empty Doc | S0 | Post-condition: Doc URL + non-empty body ack | Delivery receipt | Fail if MCP returns OK without content confirmation when available |
| EC-ORCH-05 | Operator runs without validation step | S0 | Orchestrator always calls validator before deliver | Code path review | No public API that skips VAL |

**Phase 6 exit:** Lockfile + run_status + Docs-then-Mail ordering tested.

---

## 4. Cross-cutting edge cases

| ID | Edge case | Sev | Expected behavior |
| --- | --- | --- | --- |
| EC-X-01 | ToS / login scraping attempted | S0 | Out of scope; importer only accepts public exports |
| EC-X-02 | Leadership asks for raw reviewer names | S0 | Refuse; architecture forbids PII in artifacts |
| EC-X-03 | Week with app outage → rating spike | S2 | Themes/actions reflect spike; do not smooth away |
| EC-X-04 | Legal/compliance copy-paste of full review dump into Doc | S0 | Only pulse artifact; not full corpus dump |
| EC-X-05 | Clock skew / “today” across TZ breaks window | S2 | Window computed in configured timezone (`Asia/Kolkata` for `en_IN` ops) |

---

## 5. Fixture & test plan (from the beginning)

### 5.1 Directory convention

```text
data/fixtures/
  EC-ING-01_empty_export/
  EC-ING-02_outside_window/
  EC-PII-01_email_in_body/
  EC-THM-01_too_many_clusters/
  EC-SYN-01_paraphrased_quote/
  EC-VAL-02_wrong_counts/
  EC-MCP-02_docs_fail/          # mocked MCP responses if applicable
tests/
  test_edge_ingest.py
  test_edge_pii.py
  test_edge_themes.py
  test_edge_synthesize.py
  test_edge_validate.py
  test_edge_orchestrator.py
```

### 5.2 Minimum fixtures before first real Groww dry-run

| Priority | IDs | Why |
| --- | --- | --- |
| P0 | EC-ING-01, EC-ING-02, EC-PII-01, EC-SYN-01, EC-VAL-01–04, EC-MCP-04 | Safety + constraint compliance |
| P1 | EC-ING-03, EC-THM-01, EC-SYN-02, EC-MCP-02, EC-MCP-03 | Run reliability |
| P2 | Remaining S2 rows | Quality |

### 5.3 Assertion library (shared)

| Assert | Used by |
| --- | --- |
| `assert_no_pii(text)` | PII, VAL, SYN |
| `assert_verbatim_quote(quote, corpus)` | SYN, VAL |
| `assert_theme_count(themes, max=5)` | THM, VAL |
| `assert_pulse_shape(pulse)` | SYN, VAL |
| `assert_word_budget(body, max=250)` | SYN, VAL |
| `assert_docs_before_mail(event_log)` | MCP, ORCH |

---

## 6. Phase-gated edge-case plan (execution timeline)

| When | What to do |
| --- | --- |
| **Phase 0 start** | Copy S0/S1 IDs for CFG into task tracker; implement config validation first |
| **Phase 1** | Build fixtures EC-ING-*, EC-PII-*; scrubber before any sample pulse experiments |
| **Phase 2** | Add EC-THM-01/04 tests; decide EC-THM-02 policy in `pulse.yaml` |
| **Phase 3** | Mandatory verbatim checker before composer considered done |
| **Phase 4** | Full gate matrix green; no deliver code yet |
| **Phase 5** | Mock/simulate MCP failures; Docs-first enforced |
| **Phase 6** | Concurrent run + crash recovery; end-to-end against fixture + one live dry-run |
| **Every bug** | New ID if missing → fixture → fix → log in §8 |

```mermaid
flowchart LR
  subgraph Always
    F["Add fixture first"]
    H["Handle edge in component"]
    T["Assert in tests"]
  end
  F --> H --> T
  T --> X{"Phase exit?"}
  X -->|S0/S1 open| BLOCK["Do not advance phase"]
  X -->|cleared| NEXT["Next phase"]
```

---

## 7. Triage cheat sheet (symptoms → likely EC)

| Symptom | Likely IDs | First check |
| --- | --- | --- |
| Doc has a username/email | EC-PII-*, EC-VAL-04, EC-SYN-04 | Scrubber + validator |
| Quote doesn’t appear in any review | EC-SYN-01 | Verbatim assert |
| Run “succeeds” but Doc empty | EC-ORCH-04, EC-MCP-09 | Delivery receipt |
| Email sent, no Doc | EC-MCP-04 | Ordering bug |
| 0 themes / crash in cluster | EC-ING-02/03, EC-THM-02 | Corpus size |
| &gt;5 themes in output JSON | EC-THM-01, EC-VAL-01 | Cluster merge + gate |
| Config loads but wrong app data | EC-ING-11, EC-CFG-05 | package_id |
| MCP errors | EC-MCP-01–03, 07 | Auth + tool schema |

---

## 8. Bug log template

Append resolved/open bugs here during the project:

| Date | ID (EC-… or BUG-…) | Sev | Stage | Summary | Fixture | Status |
| --- | --- | --- | --- | --- | --- | --- |
| _YYYY-MM-DD_ | EC-… | S0–S3 | ING/… | short | path or — | open / fixed |

**Write-up fields (per bug):** reproduce steps → root cause → fix PR/commit → regression fixture → residual risk.

---

## 9. Sign-off checklist (project start)

Before calling Phase 1 complete:

- [ ] This catalog reviewed against problem constraints (public-only, ≤5 themes, top 3, verbatim, ≤250 words, no PII, MCP-first)
- [ ] S0 cases have named owners/components
- [ ] Fixture directory created; P0 fixtures listed in tracker
- [ ] Fail-closed rule agreed (no force-publish for S0)
- [ ] Docs-then-Mail ordering agreed
- [ ] Bug log (§8) started

---

## Source

Aligned with [`architecture.md`](./architecture.md) (failure modes §11, privacy gates §8) and [`phasewiseimpplan.md`](./phasewiseimpplan.md). Update this catalog when new failure modes appear in dry-runs.
