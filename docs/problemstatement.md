# Problem Statement — Groww Review Pulse Agent

## Overview

Build an agent for the **Groww** platform ([Groww Stocks, Mutual Fund, IPO](https://play.google.com/store/apps/details?id=com.nextbillion.groww&hl=en_IN) on Google Play) that turns raw mobile-store feedback into a **weekly pulse** the team can scan in minutes: what users care about, what they actually said, and what to do next.

Reviews are already public. The job is to **aggregate, theme, summarize, and deliver** that insight through familiar surfaces:

- **Google Docs** — written weekly pulse
- **Gmail** — draft email you can send yourself

Credentials and REST wiring are handled via MCP — not custom OAuth/HTTP clients.

| Field | Value |
| --- | --- |
| Product | Groww (Stocks, Mutual Funds, IPO) |
| Play Store package | `com.nextbillion.groww` |
| Store listing | https://play.google.com/store/apps/details?id=com.nextbillion.groww&hl=en_IN |
| Locale | `en_IN` |
| Cadence | Weekly one-page pulse |

---

## End-to-End Flow (Definition of Done)

1. **Pull** recent Play Store reviews for Groww (within the rules below).
2. **Cluster** them into a small set of themes and distill a one-page weekly note.
3. **Publish** that note where stakeholders can read it (**Google Docs**).
4. **Draft** an email to yourself (or an alias) that contains or links to that pulse (**Gmail**).

---

## Deliverables

The weekly one-page pulse must include:

| Section | Requirement |
| --- | --- |
| Top themes | What people are talking about most |
| Real user quotes | Verbatim snippets from reviews — no invented wording |
| Action ideas | Three concrete next steps grounded in the themes |
| Email draft | Draft email to yourself containing the weekly note (or a clear pointer to it) |

---

## Who This Helps

| Audience | Why |
| --- | --- |
| Product / Growth | Prioritize fixes and improvements from real signals |
| Support | Align messaging with what users are actually saying |
| Leadership | One-page health check without drowning in raw reviews |

---

## What You Must Build

1. **Import reviews** from roughly the last **8–12 weeks** (fields such as rating, title, text, date — whatever the export provides).
2. **Group reviews** into **at most 5 themes** (examples: onboarding, KYC, payments, statements, withdrawals — pick what fits Groww).
3. **Generate a weekly one-page note** with:
   - Top **3** themes (subset of your themes as appropriate)
   - **3** user quotes
   - **3** action ideas
4. **Draft an email** with the note to yourself or an alias.

---

## Integrations: Google Docs & Gmail via MCP

Use **MCP (Model Context Protocol)** servers for Google Docs and Gmail — for example, creating or updating the pulse document and creating the draft message — rather than integrating Google APIs directly (no bespoke OAuth client + REST client code as the primary integration path).

MCP servers expose tools the agent or app can call; lean on that pattern so Docs and Gmail stay consistent with course tooling and avoid duplicating auth and HTTP plumbing.

> **Requirement:** MCP-first — not “call Google APIs manually.” Choose MCP servers or connectors the environment provides for Docs and Gmail.

### Available MCP in this workspace

| Namespace | Relevant tools | Role |
| --- | --- | --- |
| `user-google-workspace` | `append_to_google_doc`, `send_email` | Publish the pulse doc and create/send the draft email |

---

## Key Constraints

| Constraint | Rule |
| --- | --- |
| Reviews | Use **public review exports only** — no scraping behind store logins or ToS-violating automation |
| Themes | Maximum **5** themes for clustering; the written pulse highlights the **top 3** |
| Length | Keep the note scannable and **≤250 words** where applicable |
| Privacy | Do **not** include PII — no usernames, emails, device IDs, or other identifiable reviewer data in any artifact (quotes should be anonymous / stripped as needed) |

---

## Success Checklist

- [ ] Reviews imported for the last 8–12 weeks (public sources only)
- [ ] Reviews clustered into ≤5 themes
- [ ] Weekly note generated: top 3 themes + 3 verbatim quotes + 3 action ideas
- [ ] Note length scannable (≤250 words where applicable)
- [ ] No PII in any artifact
- [ ] Pulse published to Google Docs via MCP
- [ ] Draft email created via MCP (to self or alias) with the note or a link to it

---

## Source Brief

This document consolidates the project brief from `docs/problemstatement.txt` into durable project context for the Review Agent.
