# Evaluation Plan — Groww Review Pulse Agent

Detailed evaluation guide to judge whether each phase of [`phasewiseimpplan.md`](./phasewiseimpplan.md) is done correctly, and whether the end-to-end weekly pulse meets [`problemstatement.md`](./problemstatement.md). Cross-check failures against [`edgecases.md`](./edgecases.md) and [`architecture.md`](./architecture.md).

---

## 1. Purpose & eval modes

| Mode | When | Question answered |
| --- | --- | --- |
| **Phase gate eval** | After each phase 0–6 | Can we unlock the next phase? |
| **Milestone eval** | After M1–M4 | Is the demoable outcome real? |
| **Constraint eval** | Continuous | Public-only, ≤5 themes, top 3, verbatim, ≤250 words, no PII, MCP-first? |
| **Quality eval** | After Phase 3+ | Is the pulse useful for Product / Support / Leadership? |
| **E2E acceptance eval** | After Phase 6 | One run → Docs + Gmail draft that stakeholders can use? |
| **Regression eval** | After every bugfix | Does the EC fixture still pass? |

```mermaid
flowchart TB
  BUILD["Implement phase N"] --> GATE["Phase gate eval §4"]
  GATE -->|FAIL| FIX["Fix + re-eval"]
  GATE -->|PASS| NEXT["Unlock phase N+1"]
  NEXT --> BUILD
  NEXT --> M["Milestone eval §5"]
  M --> E2E["E2E acceptance §7"]
  E2E --> SCORE["Scorecard §9"]
```

---

## 2. Scoring model

### 2.1 Result grades

| Grade | Meaning | Advance? |
| --- | --- | --- |
| **PASS** | All must-pass checks green | Yes |
| **PASS WITH NOTES** | Must-pass green; quality notes only | Yes (log notes) |
| **FAIL** | Any must-pass red | No — fix before next phase |
| **BLOCKED** | Env/MCP/auth prevents eval | Unblock env; do not waive S0 |

### 2.2 Points (optional rollup)

Use for progress reporting; **must-pass checks override score**.

| Category | Max pts | Source |
| --- | --- | --- |
| Phase gates (0–6) | 70 | §4 (10 pts each; binary or partial per checklist) |
| Constraint compliance | 15 | §3 |
| Pulse quality | 10 | §6 |
| Delivery + orchestration | 5 | §7 |
| **Total** | **100** | |

| Band | Score | Interpretation |
| --- | --- | --- |
| Excellent | 90–100 | Weekly-ready; minor notes only |
| Acceptable | 75–89 | Ship with tracked quality debt |
| Insufficient | &lt;75 | Not acceptance-ready |

**Hard rule:** Any S0 failure (PII leak, invented quote, invalid pulse delivered, Docs skipped before mail claiming success) ⇒ overall **FAIL** regardless of points.

---

## 3. Constraint eval (must-pass, all phases)

Evaluate these on every milestone and on final acceptance.

| ID | Constraint | How to evaluate | Pass criteria | Evidence |
| --- | --- | --- | --- | --- |
| C-01 | Public reviews only | Inspect importer + raw source | No login scrape; export/allowed feed only | Code path + docs note |
| C-02 | Window 8–12 weeks | Compare review dates to config window | All kept reviews in window; empty window aborts | `reviews.json` date range |
| C-03 | ≤5 themes clustered | Count themes in ThemeSet | `1 ≤ n ≤ 5` | `themes.json` |
| C-04 | Top 3 in pulse | Count `top_themes` in pulse | Exactly 3 when data allows; policy documented if fewer | `pulse_*.json` |
| C-05 | 3 verbatim quotes | Substring match vs scrubbed corpus | Every quote ⊆ some review `text`/`title` | Script assert |
| C-06 | 3 action ideas | Count + theme grounding | Exactly 3; each linked to a theme | Pulse JSON |
| C-07 | ≤250 words | Word count `body_markdown` | `words ≤ pulse.max_words` | Counter output |
| C-08 | No PII | Pattern + manual spot check | No emails, phones, usernames, device IDs in artifacts | Scrub log + scan |
| C-09 | MCP-first Docs/Gmail | Inspect deliver clients | Only MCP tools; no bespoke OAuth REST primary path | `src/deliver/` |
| C-10 | Fail closed | Try invalid pulse deliver | Validator/orchestrator blocks MCP | Test or dry-run |

```mermaid
flowchart LR
  C01[C-01 Public] --> C02[C-02 Window]
  C02 --> C03[C-03 ≤5 themes]
  C03 --> C04[C-04 Top 3]
  C04 --> C05[C-05 Verbatim]
  C05 --> C06[C-06 Actions]
  C06 --> C07[C-07 ≤250]
  C07 --> C08[C-08 No PII]
  C08 --> C09[C-09 MCP]
  C09 --> C10[C-10 Fail closed]
```

---

## 4. Phase gate evaluations

For each phase: **inputs → procedure → must-pass checklist → artifacts → score**.

### 4.0 Phase 0 — Foundation

**Eval goal:** Config and schemas exist and load; layout matches plan.

| Check | Type | Procedure | Pass |
| --- | --- | --- | --- |
| E0.1 Layout | Must | Verify `docs/`, `data/raw/`, `data/processed/`, `src/{orchestrator,ingest,privacy,themes,synthesize,validate,deliver}/`, `prompts/`, `config/` | All present |
| E0.2 Config load | Must | Load `config/pulse.yaml` | No parse error |
| E0.3 Product keys | Must | Assert `package_id=com.nextbillion.groww`, `locale=en_IN` | Exact match |
| E0.4 Caps | Must | `max_cluster=5`, `top_themes=3`, `quote_count=3`, `action_count=3`, `max_words=250`, window ∈ [8,12] | All true |
| E0.5 Schemas | Must | Review / ThemeSet / WeeklyPulse schemas or types present | Validatable |
| E0.6 Public-only docs | Must | Docs state public export only | Written |
| E0.7 Invalid config reject | Must | Feed bad `window_weeks` / `max_cluster>5` | Abort (EC-CFG-02/03) |

**Artifacts:** tree listing, config dump, schema files.

**Phase score:** 10 if all must-pass; else 0 (FAIL).

---

### 4.1 Phase 1 — Ingest + Sanitize

**Eval goal:** Clean Groww corpus for 8–12 weeks with PII removed.

| Check | Type | Procedure | Pass |
| --- | --- | --- | --- |
| E1.1 Import | Must | Run importer on public sample export | Rows loaded |
| E1.2 Normalize | Must | Spot-check mapped `id,rating,title,text,date` | Schema-valid |
| E1.3 Window | Must | Min/max dates within configured weeks | In range |
| E1.4 Empty window | Must | Fixture outside window | Abort + clear message |
| E1.5 Junk/dedupe | Must | Empty text dropped; duplicate ids collapsed | Counts logged |
| E1.6 PII scrub | Must | Inject email/phone/username fixture | Redacted in processed |
| E1.7 Wrong package | Must | Metadata mismatch fixture | Abort EC-ING-11 |
| E1.8 Processed write | Must | `data/processed/reviews.json` (or equiv.) | Exists + schema |
| E1.9 Thin corpus | Should | Below `min_reviews` | Abort EC-ING-03 |

**Artifacts:** processed reviews, run log (dropped %, scrub hits).

**Phase score:** 10 if all Must pass; deduct and FAIL if any Must fails.

---

### 4.2 Phase 2 — Themes

**Eval goal:** ≤5 themes; ranked top 3; deterministic on fixed corpus.

| Check | Type | Procedure | Pass |
| --- | --- | --- | --- |
| E2.1 Load corpus | Must | Cluster from Phase 1 output only | No raw unscrubbed input |
| E2.2 Theme count | Must | Count themes | 1–5 |
| E2.3 Merge &gt;5 | Must | Fixture with &gt;5 natural groups | Output ≤5 |
| E2.4 theme_id coverage | Must | No null `theme_id` after cluster | 100% assigned |
| E2.5 Top 3 | Must | Ranker output | 3 themes when ≥3 exist |
| E2.6 Signal | Must | Higher volume/severity ranks higher on fixture | Order matches expectation |
| E2.7 Determinism | Must | Run twice on same corpus | Identical ThemeSet |
| E2.8 Persist | Must | `themes.json` (+ updated reviews) | Present |
| E2.9 Label quality | Should | Labels Groww-relevant; avoid Misc in top 3 if avoidable | Manual rubric §6.2 |

**Artifacts:** `themes.json`, ranking table.

---

### 4.3 Phase 3 — Synthesize

**Eval goal:** One-page draft with top themes, 3 verbatim quotes, 3 actions.

| Check | Type | Procedure | Pass |
| --- | --- | --- | --- |
| E3.1 Quotes count | Must | Count quotes | = 3 |
| E3.2 Verbatim | Must | `quote in corpus_text` for each | 100% |
| E3.3 No paraphrase | Must | Paraphrase fixture rejected | Abort/reselect |
| E3.4 Actions count | Must | Count actions | = 3 |
| E3.5 Grounding | Must | Each action has `theme_id` in top themes | Linked |
| E3.6 Sections | Must | Body has themes, quotes, actions | All present |
| E3.7 Word budget | Must | Count words | ≤ 250 (or trim path proven) |
| E3.8 WeeklyPulse shape | Must | Validate against schema | Valid |
| E3.9 Draft files | Must | `pulse_draft.json` + `.md` | Written |
| E3.10 Diversity | Should | Quotes span &gt;1 theme when possible | Manual |
| E3.11 Action usefulness | Should | Quality rubric §6.3 ≥ threshold | Score ≥3/5 |

**Artifacts:** pulse draft JSON/MD, verbatim assert log.

---

### 4.4 Phase 4 — Validate

**Eval goal:** Only constraint-safe pulses marked deliverable.

| Check | Type | Procedure | Pass |
| --- | --- | --- | --- |
| E4.1 Gate themes | Must | Pulse with &gt;5 themes | NOT deliverable |
| E4.2 Gate counts | Must | Wrong quote/action counts | NOT deliverable + violations list |
| E4.3 Gate words | Must | Over-budget after max trims | NOT deliverable |
| E4.4 Gate PII | Must | PII in body fixture | NOT deliverable |
| E4.5 Gate verbatim | Must | Non-substring quote | NOT deliverable |
| E4.6 Happy path | Must | Valid draft | `deliverable=true` + `pulse_validated.json` |
| E4.7 No force publish | Must | Confirm no bypass for S0 gates | Code/review |
| E4.8 Unit matrix | Must | Pass+fail fixture per gate | All green |

**Artifacts:** violation JSON samples, validated pulse, test report.

---

### 4.5 Phase 5 — MCP Deliver

**Eval goal:** Docs then Gmail via MCP; partial failures handled.

| Check | Type | Procedure | Pass |
| --- | --- | --- | --- |
| E5.1 Reject non-deliverable | Must | Feed unvalidated pulse | No MCP calls |
| E5.2 Preflight | Must | Missing `doc_id`/`email_to` | Abort EC-CFG-04 |
| E5.3 Docs MCP | Must | Call `append_to_google_doc` | Content visible in Doc |
| E5.4 doc_url | Must | Stored on pulse / receipt | Non-empty |
| E5.5 Docs-first | Must | Inspect order / simulate Docs fail | Mail not sent on Docs fail |
| E5.6 Mail MCP | Must | `send_email` to self/alias | Draft/message received |
| E5.7 Mail content | Must | Body has note or Doc link | Stakeholder can open pulse |
| E5.8 Mail fail degrade | Must | Simulate mail fail after Docs | Receipt shows doc_url + error |
| E5.9 No bespoke Google REST primary | Must | Review deliver code | MCP-only happy path |
| E5.10 Receipt | Should | `delivery_receipt.json` | Present |

**Artifacts:** Doc URL, email screenshot/headers, receipt, MCP logs.

---

### 4.6 Phase 6 — Orchestrate + Harden

**Eval goal:** One entrypoint runs P1→P5 safely and repeatably.

| Check | Type | Procedure | Pass |
| --- | --- | --- | --- |
| E6.1 Entrypoint | Must | `run_pulse` (or equiv.) with `pulse.yaml` | Completes or fails clearly |
| E6.2 Sequence | Must | Status shows Ingest→…→Mail order | Correct order |
| E6.3 Lock | Must | Start second concurrent run | Second aborts |
| E6.4 Thin/empty abort | Must | Empty window fixture | No invented themes/quotes |
| E6.5 Validator always on | Must | No API path skips Phase 4 | Confirmed |
| E6.6 Metadata | Must | Run report: counts, themes, doc_url, mail | Written |
| E6.7 E2E dry run | Must | Real public Groww export | Doc + draft |
| E6.8 Problem-statement checklist | Must | §7.2 all items | All checked |
| E6.9 Retry policy | Should | Transient MCP error retries | Documented/tested |

**Artifacts:** `run_status.json`, lock behavior log, E2E receipt.

---

## 5. Milestone evaluations

| Milestone | Phases | Eval procedure | Pass = demoable |
| --- | --- | --- | --- |
| **M1 Corpus ready** | 0–1 | Run E0.* + E1.*; show processed reviews date range + scrub sample | Clean corpus on disk |
| **M2 Insight ready** | 2–3 | Run E2.* + E3.*; open `pulse_draft.md` | Local weekly note |
| **M3 Gate ready** | 4 | Run E4.* fail+pass matrix | Invalid never deliverable |
| **M4 Delivered** | 5–6 | Run E5.* + E6.*; show Doc + email | One-run delivery |

```mermaid
flowchart LR
  M1["M1 Eval<br/>E0+E1"] --> M2["M2 Eval<br/>E2+E3"]
  M2 --> M3["M3 Eval<br/>E4"]
  M3 --> M4["M4 Eval<br/>E5+E6"]
  M4 --> ACC["Acceptance §7"]
```

---

## 6. Pulse quality rubric (human eval)

Use after Phase 3 (draft) and again on the published Doc (Phase 5+). Score 1–5 each; record notes.

### 6.1 Top themes (Product / Leadership)

| Score | Criteria |
| --- | --- |
| 5 | Themes clearly match dominant issues; labels specific to Groww |
| 3 | Mostly right; one vague or overlapping label |
| 1 | Themes generic, wrong, or invented |

**Pass threshold (Should):** average ≥ 3.

### 6.2 Quotes

| Score | Criteria |
| --- | --- |
| 5 | Verbatim, anonymous, illustrative of top themes, diverse |
| 3 | Verbatim but weak / redundant |
| 1 | Paraphrased, PII, or irrelevant |

**Must:** verbatim + no PII (binary). Quality score is additional.

### 6.3 Action ideas

| Score | Criteria |
| --- | --- |
| 5 | Concrete, owned, grounded in themes, feasible next steps |
| 3 | Somewhat actionable; one generic |
| 1 | Vague (“improve UX”) or ungrounded |

**Pass threshold (Should):** average ≥ 3; all three have theme links (Must).

### 6.4 Scannability

| Score | Criteria |
| --- | --- |
| 5 | ≤250 words, clear sections, readable in &lt;2 minutes |
| 3 | Slightly dense but structured |
| 1 | Over length, missing sections, or wall of text |

### 6.5 Audience fit checklist

| Audience | Question | Y/N |
| --- | --- | --- |
| Product / Growth | Can they prioritize a fix from this page? | |
| Support | Does messaging align with real user language (quotes)? | |
| Leadership | Is this a one-page health check without raw dump? | |

**Quality pass:** Must binary checks + all audience Y + rubric averages ≥ 3.

---

## 7. End-to-end acceptance eval

### 7.1 Procedure

1. Place a **public** Groww Play Store review export covering ~8–12 weeks.
2. Ensure MCP `user-google-workspace` authenticated.
3. Run single entrypoint (`run_pulse`).
4. Collect: processed corpus, ThemeSet, validated pulse, Doc URL, email, run metadata.
5. Execute constraint table §3 and Phase 6 checklist §4.6.
6. Two reviewers complete quality rubric §6 on the **Doc** content (not only local draft).
7. Fill scorecard §9.

```mermaid
sequenceDiagram
  participant Ev as Evaluator
  participant Sys as run_pulse
  participant Doc as Google Doc
  participant Mail as Gmail

  Ev->>Sys: Start acceptance run
  Sys->>Sys: P1→P4
  Sys->>Doc: MCP append
  Sys->>Mail: MCP email draft
  Sys-->>Ev: receipt + metadata
  Ev->>Doc: Rubric §6 + C-01..C-10
  Ev->>Mail: Confirm note or link
  Ev->>Ev: Scorecard §9
```

### 7.2 Problem-statement success checklist (acceptance Must)

- [ ] Reviews imported for last 8–12 weeks (public only)
- [ ] Reviews clustered into ≤5 themes
- [ ] Weekly note: top 3 themes + 3 verbatim quotes + 3 action ideas
- [ ] Note scannable (≤250 words where applicable)
- [ ] No PII in any artifact
- [ ] Pulse published to Google Docs via MCP
- [ ] Draft email via MCP to self/alias with note or pointer

### 7.3 Failure-mode drills (acceptance Should → Must before production weekly use)

| Drill | Inject | Expected |
| --- | --- | --- |
| Empty window | Old-only export | Abort; no Doc spam |
| PII in quote path | Email in review | Scrubbed or blocked pre-MCP |
| Docs down | Mock MCP Docs error | No success email |
| Mail down | Mock mail error | Doc URL reported |
| Invalid pulse | Skip/break validator input | No MCP |

---

## 8. Regression & edge-case eval matrix

Map minimum fixtures from [`edgecases.md`](./edgecases.md) to eval IDs. Run on every release candidate.

| Priority | Edge IDs | Eval hooks |
| --- | --- | --- |
| P0 | EC-ING-01, EC-ING-02, EC-PII-01, EC-SYN-01, EC-VAL-01–04, EC-MCP-04 | E1.4, E1.6, E3.2–3, E4.*, E5.5 |
| P1 | EC-ING-03, EC-THM-01, EC-SYN-02, EC-MCP-02, EC-MCP-03 | E1.9, E2.3, E3.1, E5.5, E5.8 |
| P2 | Remaining S2 | As implemented |

**Regression pass:** All P0 automated/scripted green; P1 green or waived with written risk.

---

## 9. Eval scorecard (fill per run)

| Field | Value |
| --- | --- |
| Date | |
| Evaluator | |
| Commit / run_id | |
| Export window | |
| Mode | Phase gate / Milestone / E2E |

### 9.1 Phase points

| Phase | Max | Score | Grade |
| --- | --- | --- | --- |
| 0 Foundation | 10 | | |
| 1 Ingest | 10 | | |
| 2 Themes | 10 | | |
| 3 Synthesize | 10 | | |
| 4 Validate | 10 | | |
| 5 MCP Deliver | 10 | | |
| 6 Orchestrate | 10 | | |
| **Subtotal** | **70** | | |

### 9.2 Cross cuts

| Category | Max | Score | Notes |
| --- | --- | --- | --- |
| Constraints C-01..C-10 | 15 | | |
| Quality rubric §6 | 10 | | |
| Delivery drills §7.3 | 5 | | |
| **Total** | **100** | | |

### 9.3 S0 declaration

| S0 item | Occurred? | Detail |
| --- | --- | --- |
| PII in Doc/email | Y/N | |
| Invented quote delivered | Y/N | |
| Invalid pulse delivered | Y/N | |
| Mail claimed success without Docs | Y/N | |

If any **Y** → overall **FAIL**.

### 9.4 Final verdict

| Verdict | Criteria |
| --- | --- |
| **ACCEPT** | All §7.2 checked; no S0; score ≥75; quality averages ≥3 |
| **ACCEPT WITH NOTES** | ACCEPT bar + documented Should gaps | 
| **REJECT** | Any §7.2 miss, any S0, or score &lt;75 |

**Verdict this run:** _______________

**Follow-ups:** _______________

---

## 10. Eval schedule vs implementation plan

| Implementation moment | Eval to run |
| --- | --- |
| End of each phase step block | Relevant E* checks in §4 |
| Phase exit gate | Full phase §4 checklist |
| M1–M4 | §5 milestone eval |
| Before first stakeholder send | §3 + §6 + §7.2 |
| After bug fix | Matching EC + §8 regression |
| Weekly ops (steady state) | Light: C-05, C-07, C-08, Doc/mail smoke, run metadata |

---

## 11. Evidence pack (what to attach)

For any ACCEPT / REJECT decision, keep:

1. Config snapshot (`pulse.yaml`)
2. Window date range + review count
3. ThemeSet summary (labels + counts)
4. Validated pulse JSON + word count + verbatim assert log
5. PII scan output
6. Google Doc URL + timestamp
7. Gmail draft proof (to self/alias)
8. `run_status` / `delivery_receipt`
9. Filled scorecard §9

---

## Source

Evaluation designed from [`phasewiseimpplan.md`](./phasewiseimpplan.md) exit criteria and step gates, constraints in [`problemstatement.md`](./problemstatement.md), failure modes in [`architecture.md`](./architecture.md), and edge IDs in [`edgecases.md`](./edgecases.md).
