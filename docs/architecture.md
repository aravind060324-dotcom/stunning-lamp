# Architecture — Groww Review Pulse Agent

Detailed system architecture for turning public Groww Play Store reviews into a weekly, scannable pulse delivered via Google Docs and Gmail (MCP-first). Derived from [`problemstatement.md`](./problemstatement.md).

---

## 1. Goals & Non-Goals

| Goals | Non-Goals |
| --- | --- |
| Ingest ~8–12 weeks of **public** Groww reviews | Scrape behind login / ToS-violating automation |
| Cluster into ≤5 themes; pulse shows top 3 | Full sentiment ML platform or live dashboard |
| One-page note: themes + verbatim quotes + 3 actions | Custom Google OAuth / REST clients as primary path |
| Publish via Docs MCP; draft via Gmail MCP | Storing reviewer PII in any artifact |
| Keep note ≤250 words where applicable | Continuous real-time review streaming |

---

## 2. System Context

External actors and systems the agent sits between.

```mermaid
flowchart LR
  subgraph Sources
    PS["Google Play Store<br/>com.nextbillion.groww<br/>public reviews"]
  end

  subgraph Agent["Review Pulse Agent"]
    RA["Orchestrator"]
  end

  subgraph Delivery["Delivery surfaces via MCP"]
    GD["Google Docs<br/>weekly pulse"]
    GM["Gmail<br/>draft email"]
  end

  subgraph Consumers
    PG["Product / Growth"]
    SUP["Support"]
    LEAD["Leadership"]
  end

  PS -->|"public export / allowed feed"| RA
  RA -->|"append_to_google_doc"| GD
  RA -->|"send_email / draft"| GM
  GD --> PG & SUP & LEAD
  GM --> PG
```

---

## 3. High-Level Block Diagram

Pipeline stages from raw reviews to stakeholder-ready artifacts.

```mermaid
flowchart TB
  subgraph Ingest
    A1["Review Importer"]
    A2["Normalizer"]
    A3["PII Scrubber"]
  end

  subgraph Analyze
    B1["Theme Clusterer<br/>≤5 themes"]
    B2["Theme Ranker<br/>top 3"]
    B3["Quote Selector<br/>verbatim ×3"]
    B4["Action Ideator<br/>×3"]
  end

  subgraph Compose
    C1["Pulse Composer<br/>≤250 words"]
    C2["Pulse Validator<br/>schema + constraints"]
  end

  subgraph Deliver
    D1["Docs Publisher<br/>MCP"]
    D2["Email Drafter<br/>MCP"]
  end

  A1 --> A2 --> A3 --> B1 --> B2
  B1 --> B3
  B2 --> B4
  B2 & B3 & B4 --> C1 --> C2 --> D1 & D2
```

---

## 4. Logical Components

```mermaid
flowchart TB
  ORCH["Orchestrator<br/>run weekly pulse job"]

  ORCH --> IMP["ReviewImporter"]
  ORCH --> NORM["ReviewNormalizer"]
  ORCH --> PII["PiiScrubber"]
  ORCH --> CLUS["ThemeClusterer"]
  ORCH --> RANK["ThemeRanker"]
  ORCH --> QUOTE["QuoteSelector"]
  ORCH --> ACT["ActionIdeator"]
  ORCH --> COMP["PulseComposer"]
  ORCH --> VAL["PulseValidator"]
  ORCH --> DOCS["DocsMcpClient"]
  ORCH --> MAIL["GmailMcpClient"]

  STORE[("Working store<br/>normalized reviews<br/>themes · pulse draft")]
  IMP & NORM & PII & CLUS & RANK & QUOTE & ACT & COMP --> STORE
  VAL --> DOCS & MAIL
```

### Component responsibilities

| Component | Responsibility | Key rules |
| --- | --- | --- |
| **Orchestrator** | Sequences the weekly job; owns error handling and run metadata | Single entrypoint for “generate this week’s pulse” |
| **ReviewImporter** | Loads ~8–12 weeks of public Groww reviews | Package `com.nextbillion.groww`, locale `en_IN`; public sources only |
| **ReviewNormalizer** | Maps export fields → canonical review records | Fields: `id`, `rating`, `title`, `text`, `date` (and optional extras) |
| **PiiScrubber** | Strips usernames, emails, device IDs, other identifiers | Must run before clustering artifacts leave the agent |
| **ThemeClusterer** | Groups reviews into at most **5** themes | Themes fit product (e.g. onboarding, KYC, payments, statements, withdrawals) |
| **ThemeRanker** | Selects **top 3** themes for the written pulse | Ranking by volume / severity signal as defined in config |
| **QuoteSelector** | Picks **3 verbatim** snippets tied to top themes | No invented wording; anonymous after scrub |
| **ActionIdeator** | Produces **3 concrete** next steps grounded in themes | Actionable for Product / Growth / Support |
| **PulseComposer** | Assembles the one-page weekly note | Scannable; ≤250 words where applicable |
| **PulseValidator** | Enforces schema + constraints before delivery | Theme count, quote count, word budget, PII checks |
| **DocsMcpClient** | Publishes/updates the pulse via MCP | `user-google-workspace.append_to_google_doc` |
| **GmailMcpClient** | Creates draft email to self/alias via MCP | `user-google-workspace.send_email` (or draft-capable equivalent) |

---

## 5. End-to-End Data Flow

```mermaid
sequenceDiagram
  participant Op as Operator / Scheduler
  participant Orch as Orchestrator
  participant Imp as ReviewImporter
  participant Scrub as PiiScrubber
  participant Theme as Clusterer + Ranker
  participant Comp as Composer + Validator
  participant Docs as Docs MCP
  participant Mail as Gmail MCP

  Op->>Orch: Run weekly pulse
  Orch->>Imp: Fetch last 8–12 weeks (public)
  Imp-->>Orch: Raw reviews
  Orch->>Scrub: Normalize + scrub PII
  Scrub-->>Orch: Clean review set
  Orch->>Theme: Cluster ≤5 → rank top 3
  Theme-->>Orch: Themes + candidate quotes
  Orch->>Comp: Quotes ×3, actions ×3, compose note
  Comp-->>Orch: Validated pulse (≤250 words)
  Orch->>Docs: append_to_google_doc(pulse)
  Docs-->>Orch: Doc URL / confirmation
  Orch->>Mail: draft email (body or link)
  Mail-->>Orch: Draft created
  Orch-->>Op: Done (doc + draft)
```

---

## 6. Pipeline Stages (Detailed)

```mermaid
flowchart LR
  subgraph S1["1. Ingest"]
    direction TB
    I1["Public export / allowed feed"]
    I2["Window: 8–12 weeks"]
    I3["Canonical review schema"]
  end

  subgraph S2["2. Sanitize"]
    direction TB
    S21["Drop empty / junk text"]
    S22["Strip PII"]
    S23["Dedupe by review id"]
  end

  subgraph S3["3. Theme"]
    direction TB
    T1["Cluster → ≤5 labels"]
    T2["Score & rank"]
    T3["Keep top 3 for pulse"]
  end

  subgraph S4["4. Synthesize"]
    direction TB
    Y1["Pick 3 verbatim quotes"]
    Y2["Draft 3 action ideas"]
    Y3["Compose ≤250-word note"]
  end

  subgraph S5["5. Deliver"]
    direction TB
    D1["Validate constraints"]
    D2["Google Docs via MCP"]
    D3["Gmail draft via MCP"]
  end

  S1 --> S2 --> S3 --> S4 --> S5
```

### Stage contracts

#### 6.1 Canonical review (post-normalize, post-scrub)

```text
Review {
  id: string           // stable id from export or hash of content+date
  rating: number       // e.g. 1–5
  title: string | null
  text: string         // body, PII-scrubbed
  date: date           // review date
  theme_id: string | null  // filled after clustering
}
```

#### 6.2 Theme set

```text
ThemeSet {
  themes: Theme[1..5]  // hard max 5
  Theme {
    id: string
    label: string      // e.g. "KYC", "Payments"
    review_ids: string[]
    signal: number     // ranking score (count, severity, etc.)
  }
}
```

#### 6.3 Weekly pulse artifact

```text
WeeklyPulse {
  week_of: date
  product: "Groww"
  top_themes: ThemeSummary[3]
  quotes: Quote[3]           // verbatim, anonymous
  actions: ActionIdea[3]
  body_markdown: string      // ≤250 words where applicable
  doc_url: string | null
}
```

#### 6.4 Pulse body outline (one page)

1. **Top themes** — what people talk about most (top 3)
2. **User quotes** — three verbatim snippets
3. **Action ideas** — three concrete next steps

---

## 7. Integration Architecture (MCP-First)

Google Docs and Gmail are reached only through MCP tools — no bespoke OAuth + REST client as the primary path.

**External MCP (owner-built):** [reimagined-spoon](https://github.com/aravind060324-dotcom/reimagined-spoon) — Streamable HTTP at `/mcp` (Railway private: `http://reimagined-spoon.railway.internal/mcp`). Cursor IDE may also bind the same tools via stdio or a public Railway URL.

```mermaid
flowchart TB
  subgraph AgentRuntime["Agent runtime (Cursor / local / Railway)"]
    ORCH["Orchestrator"]
    DOCS_C["DocsMcpClient"]
    MAIL_C["GmailMcpClient"]
  end

  subgraph MCP["MCP bus — reimagined-spoon"]
    GW["Streamable HTTP /mcp<br/>Bearer MCP_AUTH_TOKEN"]
  end

  subgraph Google["Google Workspace / email"]
    DOC["Google Doc<br/>Weekly Pulse"]
    DRAFT["Email<br/>to self/alias"]
  end

  ORCH --> DOCS_C --> GW
  ORCH --> MAIL_C --> GW
  GW -->|"append_to_google_doc"| DOC
  GW -->|"send_email"| DRAFT
```

| Concern | Approach |
| --- | --- |
| Auth | Bearer `MCP_AUTH_TOKEN` on HTTP; Google/email secrets stay on the MCP server |
| Docs write | `append_to_google_doc` with `document_id`, `content`, optional `add_timestamp` |
| Email | `send_email` with `to`, `subject`, `body` (prefer Doc link + short summary) |
| Endpoint | `deliver.mcp.url` / env `PULSE_MCP_URL` (internal Railway vs public) |
| Failure | Retry MCP call; if Docs succeeds and mail fails, surface Doc URL in run log |

---

## 8. Privacy & Constraint Enforcement

```mermaid
flowchart TB
  RAW["Raw reviews"] --> SCRUB["PiiScrubber"]
  SCRUB --> CLEAN["Clean corpus"]
  CLEAN --> CLUSTER["Clustering / quotes"]
  CLUSTER --> VAL["PulseValidator"]

  VAL --> C1{"≤5 themes?"}
  C1 -->|no| FAIL["Reject / re-cluster"]
  C1 -->|yes| C2{"Top 3 + 3 quotes + 3 actions?"}
  C2 -->|no| FAIL
  C2 -->|yes| C3{"Word budget OK?"}
  C3 -->|no| TRIM["Tighten composer"] --> VAL
  C3 -->|yes| C4{"PII scan clean?"}
  C4 -->|no| FAIL
  C4 -->|yes| OUT["MCP publish + draft"]
```

| Gate | Rule |
| --- | --- |
| Source | Public review exports only |
| Themes | Max 5 clustered; pulse highlights top 3 |
| Quotes | Verbatim only; anonymous |
| Length | Scannable; ≤250 words where applicable |
| PII | No usernames, emails, device IDs, or other identifiable data in Docs/email |

---

## 9. Suggested Repository Layout

Aligned with the component model above (implementation can evolve; boundaries should not).

```text
Review Agent/
├── docs/
│   ├── problemstatement.md
│   └── architecture.md          ← this file
├── data/
│   ├── raw/                     # public exports (gitignored if large)
│   └── processed/               # normalized, scrubbed reviews
├── src/
│   ├── orchestrator/
│   ├── ingest/                  # importer, normalizer
│   ├── privacy/                 # PII scrubber
│   ├── themes/                  # cluster, rank
│   ├── synthesize/              # quotes, actions, composer
│   ├── validate/
│   └── deliver/                 # Docs + Gmail MCP clients
├── prompts/                     # theme / pulse / action prompts
└── config/
    └── pulse.yaml               # package id, window, theme caps, recipients
```

---

## 10. Configuration Surface

| Key | Example | Purpose |
| --- | --- | --- |
| `product.name` | `Groww` | Label in pulse |
| `product.package_id` | `com.nextbillion.groww` | Play Store identity |
| `product.locale` | `en_IN` | Review locale |
| `ingest.window_weeks` | `8`–`12` | Lookback window |
| `themes.max_cluster` | `5` | Hard cap on themes |
| `pulse.top_themes` | `3` | Themes in written note |
| `pulse.quote_count` | `3` | Verbatim quotes |
| `pulse.action_count` | `3` | Action ideas |
| `pulse.max_words` | `250` | Length budget |
| `deliver.doc_id` / title | — | Target Google Doc |
| `deliver.email_to` | self / alias | Draft recipient |
| `deliver.mcp.url` | `http://reimagined-spoon.railway.internal/mcp` | Streamable HTTP MCP endpoint |
| `deliver.mcp.mode` | `http` \| `stub` | Live MCP vs test stub |
| `MCP_AUTH_TOKEN` (env) | — | Bearer for `/mcp` (never in yaml) |
| `PULSE_MCP_URL` (env) | optional override | Public URL when internal host unreachable |

---

## 11. Runtime & Failure Modes

| Mode | Behavior |
| --- | --- |
| Happy path | Ingest → scrub → cluster → compose → validate → Docs → Gmail draft |
| Empty / thin window | Abort with clear message; do not invent quotes or themes |
| MCP Docs failure | Do not send misleading email; retry or stop with error |
| MCP Mail failure | Pulse may already be in Docs; report Doc URL and mail error |
| Validation failure | Do not publish; return structured violations |

---

## 12. Mapping to Problem Statement

| Problem requirement | Architecture element |
| --- | --- |
| Pull recent Play Store reviews | ReviewImporter + window config |
| Cluster into small theme set | ThemeClusterer (≤5) |
| One-page weekly note | PulseComposer + validator |
| Google Docs delivery | DocsMcpClient → `append_to_google_doc` |
| Gmail draft | GmailMcpClient → `send_email` |
| Top themes / quotes / actions | Ranker, QuoteSelector, ActionIdeator |
| Public-only, no PII, word budget | Ingest policy, PiiScrubber, PulseValidator |

---

## Source

Architecture defined from [`docs/problemstatement.md`](./problemstatement.md). Update this document when delivery surfaces, theme limits, or MCP tool bindings change.
