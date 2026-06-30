# Software Design Document (SDD)

**Universal Job Application Automation Platform**
**Document ID:** SDD-UJAP-2026-06-30-v1.0
**Status:** Draft for review
**Date:** 2026-06-30
**Repository:** `Auto_job_applier_linkedIn` (extended)

---

## Table of Contents

1. Executive Summary
2. Scope, Goals, and Non-Goals
3. Existing System Analysis
4. Research Findings & Key Technology Decisions
5. Portal Classification Matrix
6. System Architecture
7. Folder Structure
8. Plugin Architecture
9. Class Diagram
10. Sequence Diagram
11. Data Flow
12. Job Scraping Pipeline
13. AI Workflow
14. Resume Generation Pipeline
15. Email Pipeline
16. Database Schema
17. Anti-Bot & Stealth Strategy
18. Error Handling, Retry, and Logging
19. Risk Analysis
20. Legal and Ethical Considerations
21. Testing Strategy
22. CI/CD Suggestions
23. Scalability Considerations
24. Phased Implementation Roadmap
25. Open Questions & Decisions Needed
26. Appendix: References

---

## 1. Executive Summary

This document describes the transformation of the existing `Auto_job_applier_linkedIn` Selenium-based bot (Python ≥ 3.13, undetected-chromedriver, OpenAI) into a **multi-portal, plugin-driven job application automation platform** with three new capabilities the original project lacks:

1. **Multi-source abstraction.** Every job portal (LinkedIn, Technopark, Infopark, Naukri, Hirist, etc.) implements a common `JobSourcePlugin` interface. The core engine is website-agnostic.
2. **Email-based apply path.** A Gmail API + OAuth2 pipeline that extracts HR emails from job postings, generates an ATS-friendly resume + cover letter per job, and sends a personalized application email — covering portals like Technopark/Infopark that only expose recruiter emails rather than an "Easy Apply" form.
3. **AI-driven resume tailoring.** A multi-provider LLM pipeline (OpenAI, Anthropic Claude, Google Gemini, local Ollama) that re-orders, re-writes, and re-weights resume content per job description, while explicitly forbidding invention of experience.

The platform preserves backward compatibility with the existing LinkedIn Easy Apply flow and layers new portals on top of it through a uniform orchestration engine.

**Key technology decisions (research-backed):**

| Decision | Choice | Rationale (evidence summary) |
|---|---|---|
| Browser automation framework | **Playwright (new code)** + retained Selenium (existing LinkedIn path, behind adapter) | Playwright is the consensus default for greenfield projects in 2026 — auto-wait, multi-browser, multi-language, fastest in benchmarks. Selenium retained for backward compatibility with the working Easy Apply path. |
| Email sending | **Gmail API via OAuth2** (`gmail.send` scope only) | Granular revocable scope, no plaintext password, SPF/DKIM-aligned routing, 500/day (free) or 2,000/day (Workspace) — sufficient for personal job-search scale. SMTP kept as optional fallback. |
| Resume rendering | **Jinja2 → WeasyPrint (HTML→PDF)** | ATS-friendly single-column layouts, semantic HTML, fonts embedded, programmatic regeneration per job. Industry-standard pattern. |
| Database | **SQLAlchemy 2.0 + Alembic** (SQLite dev, PostgreSQL prod) | ORM-agnostic, migrations, easy upgrade path. |
| LLM provider | **Pluggable: OpenAI / Anthropic / Gemini / Ollama** | Avoids vendor lock-in; local Ollama path for privacy. |
| Async model | **asyncio + httpx** for non-browser IO; **Playwright sync** inside plugins for browser ops | Keeps the engine concurrent without rewriting legacy sync Selenium calls. |

---

## 2. Scope, Goals, and Non-Goals

### 2.1 In Scope

- Plugin architecture for any job portal exposing structured or semi-structured job data.
- Two **apply strategies** per plugin, routed automatically:
  - `IN_PLATFORM` — drive the website's native apply flow (LinkedIn Easy Apply).
  - `EMAIL` — extract HR email, generate resume + cover letter, send via Gmail.
- Resume + cover-letter generation per job using LLM with strict no-fabrication rules.
- Storage of every observed job, every generated artifact, and every apply attempt.
- Rate limiting, retries, logging, anti-bot hygiene.
- CLI + minimal local web UI (extend existing Flask app in `app.py`).

### 2.2 Out of Scope (v1.0)

- Multi-tenant SaaS, billing, accounts.
- Real-time websocket-based apply ("live" reaction to new postings).
- Mobile-app job sources.
- Greenhouse/Lever/Ashby **apply** APIs (read-only ingestion is in scope; application submission requires company-specific OAuth and is deferred to Phase 9).
- Bypassing CAPTCHAs via paid solving services (legal/ethical risk; see §20).
- CV parsing from arbitrary PDF/DOCX uploads (we generate, not parse).

### 2.3 Success Criteria

- ≥ 90% of Technopark listings produce an extracted `(title, company, location, description, hr_email)` tuple.
- ≥ 1 application email sent per minute sustained on Gmail API (well below 60/min per-user rate limit).
- Resume ATS keyword overlap with JD ≥ 75% measured against a 100-keyword panel.
- Zero platform-wide account bans attributable to runaway volume.

---

## 3. Existing System Analysis

### 3.1 What We Inherit

From the repo (`pyproject.toml`, `README.md`, `app.py`, `runAiBot.py`):

| Component | Current state | Reuse strategy |
|---|---|---|
| `runAiBot.py` (70 KB) | Orchestrator: login → search → iterate jobs → fill form → upload resume | Becomes `engine/orchestrator.py`. Each portal plugin owns search + iterate. |
| `app.py` (Flask 3.1) | Web UI for applied-jobs history | Extend routes to expose new portal results, generated resumes, email statuses. |
| `modules/ai/` | OpenAI wrapper, framework for RAG, prompt templates | Becomes the basis for `modules/ai/pipeline.py`. |
| `modules/clickers_and_finders.py`, `helpers.py` | Selenium element interaction primitives | Migrate to `engine/selenium_adapter.py` (legacy bridge). |
| `config/personals.py`, `questions.py`, `search.py`, `secrets.py`, `settings.py` | User data, application answers, search filters | Extend `secrets.py` to add Gmail OAuth credentials; new `config/resume_data.yaml` for LLM source content; new `config/portals/` for portal-specific config. |
| `modules/validator.py` | Config validation | Extend with new validators. |
| `undetected-chromedriver 3.5.5` | Stealth Selenium driver | Keep for LinkedIn plugin; do **not** use for new Playwright plugins. |
| `pyautogui 0.9.54` | Used for OS-level interactions (e.g., file dialogs) | Retain for legacy LinkedIn path only. |

### 3.2 Gaps to Close

1. **No plugin isolation.** All portal logic is in a single `runAiBot.py` blob → monolithic; can't add Technopark without forking.
2. **No email path.** Existing flow assumes `Easy Apply` form. Technopark/Infopark expose only HR emails.
3. **No LLM-generated artifact registry.** Resume is generated on the fly and discarded; no version history, no audit trail.
4. **No database for HR emails.** Today, "applied" is tracked in an Excel file under `all excels/`. We move this to SQLite/Postgres.
5. **Single-browser, single-language.** Hardcoded Selenium + English. No headless context per portal.

---

## 4. Research Findings & Key Technology Decisions

### 4.1 Browser Automation: Playwright vs Selenium vs Puppeteer

**Verdict:** For new plugins use **Playwright (Python)**. Keep Selenium (via `undetected-chromedriver`) only for the existing LinkedIn path.

Evidence (sources: Prompt Fuel, DataResearchTools, ProxiesAPI, ByteTunnels, Scrapfly 2025–2026 comparisons):

| Dimension | Playwright | Selenium | Puppeteer |
|---|---|---|---|
| Auto-wait | **Yes (killer feature)** | No (manual waits, flaky) | No |
| Cross-browser | Chromium + Firefox + WebKit | All major | Chromium-only |
| Languages | Python, JS, .NET, Java | Most languages | JS/TS only |
| Speed | Fastest (CDP + bridges) | Slowest (WebDriver overhead) | Fast |
| Stealth baseline | Cleaner (fewer artifacts to patch) | Needs `undetected-chromedriver` | Needs `puppeteer-extra-plugin-stealth` |
| Proxy per context | Yes (rotate without restart) | Restart required | Restart required |
| Maturity for new project | 2020+; **consensus default 2026** | Legacy enterprise QA | Niche (Chromium-only Node) |
| Cookie/storage isolation | Browser contexts | Manual profile swapping | Manual |

**Decision matrix for this project:**
- Technopark, Infopark, Freshersworld, Cutshort, simple portals → **Playwright headless** (fast, low-detection because these sites have minimal anti-bot).
- Naukri, Wellfound, Instahyre → **Playwright with `playwright-stealth`** (Python pkg actively maintained) + residential proxy; fallback to logged-in browser context.
- LinkedIn → keep **Selenium + `undetected-chromedriver`** behind adapter (this is what already works at scale in the parent project).

### 4.2 Email Sending: Gmail API vs SMTP vs OAuth2

**Verdict:** **Gmail API with OAuth2, `gmail.send` scope only.**

| Method | Pros | Cons | Decision |
|---|---|---|---|
| `smtplib` + App Password | Simplest (~15 LOC), 5-min setup | Plaintext credential in `secrets.py`; full-account compromise if leaked; harder revocation; deliverability lower; daily limit unclear | **Fallback only** for users without GCP project |
| Gmail API + OAuth2 (`gmail.send` scope) | Granular scope (cannot read inbox), revocable token, SPF/DKIM-aligned, structured errors, official support | GCP project + OAuth consent screen setup (~20 min) | **Primary path** |
| OAuth2 SMTP (`XOAUTH2`) | Standard SMTP semantics + token security | Still uses SMTP infrastructure; rate-limited similarly to API | **Reject** — no advantage over API and worse observability |

Concrete limits (Google Workspace Gmail API 2026):
- Per-user rate: 6,000 quota units/min; `messages.send` = 100 units → **max 60 emails/min/user**.
- Daily send quota: **500/day (free Gmail), 2,000/day (Workspace)** — the binding constraint for our use case.
- Per-project daily: 80M quota units (irrelevant at our scale).
- Max message size: 25 MB (well above our 2-attachment use case).

A personal job-search campaign easily stays under 100 emails/day → Gmail API is sufficient. Documented daily cap becomes an enforced throttle in the orchestrator.

### 4.3 Resume PDF Generation

**Verdict:** **Jinja2 templates → WeasyPrint (HTML+CSS → PDF)** as primary; `python-docx` as optional secondary output.

Why: Single-column ATS-friendly layouts; semantic HTML; embedded fonts; deterministic per-job regeneration; easy template versioning; full programmatic control. Several production projects (md2cv, Resume-TailorExtension-Pro, ResumeBurger) validate this stack in 2025–2026.

ATS constraints enforced by templates:
- Single column, no tables/columns/text boxes.
- Standard section headers: Summary, Skills, Experience, Projects, Education.
- No images/logos/icons in critical text regions.
- Embedded subset fonts (no external @font-face at render time).
- Real text (not glyph paths).
- Plain `.pdf` (not scanned image).

### 4.4 AI Provider Abstraction

**Verdict:** Pluggable provider interface with concrete implementations for OpenAI, Anthropic, Gemini, and local Ollama.

Rationale:
- Different jobs benefit from different models (Claude Haiku is fast/cheap; Claude Sonnet or GPT-4o for high-stakes tailoring).
- Local Ollama allows fully offline, no-data-egress operation — important given the resume contains PII.
- Cost control: provider + model configurable per-run.

### 4.5 Email Automation Library

For MIME construction: **`email.mime` (stdlib) + base64-url encoding** for Gmail API `messages.send`. Avoid heavyweight deps like `yagmail`. The official Google sample pattern is ~40 LOC.

---

## 5. Portal Classification Matrix

Classified using criteria: HTML structure, login requirement, anti-bot strength, apply mechanism, legal posture, observed feasibility in public scrapers.

### 5.1 Phase 1 — Required (Kerala IT Parks)

| Portal | URL | Difficulty | Why |
|---|---|---|---|
| **Technopark** | technopark.in/job-search | **Easy** | WordPress-ish, server-rendered HTML, no anti-bot, listings show HR email directly. Apply is email-only. |
| **Infopark** | infopark.in/companies-job | **Easy** | Custom PHP, simple HTML table, HR email always displayed. Apply is email-only. |

### 5.2 Phase 2 — Major Indian Portals

| Portal | Difficulty | Notes |
|---|---|---|
| **Naukri** | **Hard** (legal: medium) | Akamai-class bot manager, requires `nkparam` token for v3 search API, v1 still partially works, login gated for apply. ToS prohibits automated apply → high account-ban risk. Reference implementation: `Traverser25/NopeRi` (Selenium + `nkparam` token harvester). Personal-use OK per their README; do not redistribute. |
| **Hirist** | **Medium** | Custom platform, login required to apply, simpler anti-bot than Naukri. Read-only job search feasible without login. Apply = profile submission after login. |

### 5.3 Phase 3 — Additional Indian & Global Portals

| Portal | Difficulty | Why |
|---|---|---|
| **Foundit (Monster India)** | **Easy–Medium** | Public JSON search endpoint, pagination by offset, filterable by location/experience/freshness. No login for read. Apply requires login + profile. |
| **Cutshort** | **Easy** | Next.js `__NEXT_DATA__` JSON, no anti-bot, no login for search. Curated startup jobs with salary transparency. |
| **Instahyre** | **Medium** | Playwright scraping demonstrated (imHardik1606/JobHunt). Login-gated apply; private application form. |
| **Freshersworld** | **Medium** | Multiple public scrapers exist. Pagination + filters work; residential proxy recommended. |
| **Greenhouse** (boards API) | **Easy** | **Free public JSON API** (`boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true`). 1000s of companies. Apply API exists but needs per-board key. |
| **Lever** | **Easy** | **Free public JSON API** (`api.lever.co/v0/postings/{token}?mode=json`). Filterable by team/dept/location. |
| **Ashby** | **Easy** | **Free public JSON API** (`api.ashbyhq.com/posting-api/job-board/{token}`). Increasingly used by AI/tech companies. |
| **SmartRecruiters** | **Easy** | Public API (`api.smartrecruiters.com/v1/companies/{token}/postings`). Descriptions shorter than Greenhouse/Lever. |
| **Workday** | **Hard** | No public API. URLs follow `{tenant}.wd5.myworkdayjobs.com` pattern; Playwright required per tenant. Each company is a separate scrape target. |
| **Wellfound** (ex-AngelList) | **Hard (legal: medium)** | DataDome anti-bot, login required, GraphQL backend. `apoorvdarshan/wellfound-bot` shows it's possible but fragile. ToS violation risk. |
| **Indeed (India)** | **Difficult (legal: high)** | ToS explicitly prohibits automated data collection. `robots.txt` disallows most paths. Cease-and-desist precedent. Rate-limit ~1 req/s before CAPTCHA. Only feasible with paid scraping-API service (ScraperAPI, Apify) and at personal scale. |
| **Glassdoor** | **Difficult (legal: high)** | Same ownership as Indeed; same ToS posture. Linked to Indeed via OAOP login. Public review scraping feasible at low rates. |

### 5.4 Summary Tier List

| Tier | Portals |
|---|---|
| **Trivial (days)** | Technopark, Infopark, Cutshort, Greenhouse, Lever, Ashby, SmartRecruiters |
| **Doable (1–2 weeks)** | Foundit, Hirist, Freshersworld |
| **Hard (2–4 weeks, high risk)** | Naukri, Instahyre, Wellfound, Workday |
| **Legal/Anti-bot Restricted** | Indeed, Glassdoor — recommend **not building native plugins**; if needed, integrate third-party paid scraping-API wrappers |

---

## 6. System Architecture

### 6.1 High-Level Overview

```mermaid
flowchart TB
    subgraph USER["User Layer"]
        CLI["CLI (run.py)"]
        WEB["Flask UI (app.py)"]
    end

    subgraph CORE["Core Engine"]
        ORCH["Orchestrator"]
        RTR["Strategy Router"]
        DLQ["Dead Letter Queue"]
    end

    subgraph PLUGINS["Plugin Layer"]
        P_LI["LinkedIn Plugin"]
        P_TP["Technopark Plugin"]
        P_IP["Infopark Plugin"]
        P_NK["Naukri Plugin"]
        P_HR["Hirist Plugin"]
        P_OTH["..."]
    end

    subgraph AI["AI Pipeline"]
        AIP["ATS Scorer"]
        RTR2["Resume Tailor"]
        CGT["Cover Letter Gen"]
        EGT["Email Generator"]
    end

    subgraph COMM["Communication"]
        GMAIL["Gmail API Client"]
    end

    subgraph DATA["Persistence"]
        DB[("SQLite / PostgreSQL")]
        FS[("Filesystem: resumes/, cover_letters/")]
    end

    CLI --> ORCH
    WEB --> ORCH
    ORCH --> RTR
    RTR --> PLUGINS
    ORCH --> AI
    AI --> FS
    ORCH --> GMAIL
    ORCH --> DB
    PLUGINS --> DB
    GMAIL --> DLQ
    AI --> DLQ
```

### 6.2 Layer Responsibilities

| Layer | Responsibility | Knows about |
|---|---|---|
| **User Layer** | CLI args, web UI, config validation, dry-run | Engine only |
| **Core Engine** | Scheduling, strategy routing, retries, throttling, persistence | Plugins via interface, AI via interface |
| **Plugin Layer** | All website-specific logic (DOM, login, search, parse, apply) | The engine via interface; nothing else |
| **AI Pipeline** | JD analysis, resume tailoring, cover letter, email body | Receives structured job; produces structured artifacts |
| **Communication** | OAuth tokens, MIME build, Gmail API call, idempotency | Engine only |
| **Persistence** | Job postings, applications, artifacts, logs | SQLAlchemy models only |

### 6.3 Apply Strategy Routing

Each plugin reports an `apply_type` per job:

```
IN_PLATFORM     →  plugin.apply_in_platform(job)  → status recorded
EMAIL           →  email_pipeline.run(job)        → status recorded
HYBRID          →  both, plugin-controlled order
EXTERNAL_LINK   →  plugin returns URL; engine records as "redirected" (no auto-apply)
UNSUPPORTED     →  skip + log
```

The engine never branches on portal name; it branches on `apply_type`.

---

## 7. Folder Structure

```
Auto_job_applier_linkedIn/
├── README.md
├── pyproject.toml
├── uv.lock
├── .env.example
├── run.py                              # New unified entrypoint (replaces runAiBot.py CLI surface)
├── app.py                              # Existing Flask UI (extended)
│
├── config/
│   ├── personals.py
│   ├── questions.py
│   ├── search.py
│   ├── secrets.py
│   ├── settings.py
│   ├── resume_data.yaml                # NEW: structured master CV content (source of truth)
│   ├── portals/                        # NEW: per-portal config
│   │   ├── linkedin.py
│   │   ├── technopark.py
│   │   ├── infopark.py
│   │   ├── naukri.py
│   │   └── hirist.py
│   └── ai/
│       ├── prompts/                    # NEW: versioned prompt templates
│       │   ├── resume_tailor_v1.j2
│       │   ├── cover_letter_v1.j2
│       │   ├── email_body_v1.j2
│       │   └── ats_scorer_v1.j2
│       └── llm_config.py
│
├── engine/                             # NEW: portal-agnostic core
│   ├── __init__.py
│   ├── orchestrator.py                 # main loop, scheduling
│   ├── strategy_router.py              # picks IN_PLATFORM / EMAIL / HYBRID
│   ├── retry.py                        # backoff + jitter
│   ├── throttle.py                     # per-portal rate limiter (token bucket)
│   ├── registry.py                     # plugin discovery + lifecycle
│   ├── models.py                       # SQLAlchemy ORM
│   ├── schemas.py                      # Pydantic DTOs
│   ├── db.py                           # engine, session, migrations
│   └── selenium_adapter.py             # legacy bridge for LinkedIn
│
├── plugins/                            # NEW: one folder per portal
│   ├── __init__.py
│   ├── base.py                         # JobSourcePlugin ABC
│   ├── linkedin/
│   │   ├── __init__.py
│   │   ├── plugin.py                   # uses Selenium (existing logic)
│   │   ├── selectors.py
│   │   └── login.py
│   ├── technopark/
│   │   ├── __init__.py
│   │   ├── plugin.py                   # uses Playwright (or httpx)
│   │   └── selectors.py
│   ├── infopark/
│   │   ├── __init__.py
│   │   ├── plugin.py                   # uses httpx + BeautifulSoup
│   │   └── selectors.py
│   ├── naukri/
│   │   ├── __init__.py
│   │   ├── plugin.py
│   │   └── nkparam.py                  # nkparam token harvester
│   └── hirist/
│       ├── __init__.py
│       └── plugin.py
│
├── ai_pipeline/                        # NEW
│   ├── __init__.py
│   ├── providers/
│   │   ├── base.py                     # LLMProvider ABC
│   │   ├── openai_provider.py
│   │   ├── anthropic_provider.py
│   │   ├── gemini_provider.py
│   │   └── ollama_provider.py
│   ├── ats_scorer.py                   # JD ↔ resume keyword/relevance score
│   ├── resume_tailor.py                # reorders projects/skills, rewrites bullets
│   ├── cover_letter.py
│   ├── email_body.py
│   └── guardrails.py                   # enforces "no fabrication" rules
│
├── comm/                               # NEW: communication
│   ├── __init__.py
│   ├── gmail/
│   │   ├── __init__.py
│   │   ├── oauth.py                    # OAuth flow + token refresh
│   │   ├── client.py                   # messages.send wrapper
│   │   └── mime_builder.py
│   └── smtp_fallback.py                # optional App Password fallback
│
├── resume_engine/                      # NEW: PDF generation
│   ├── __init__.py
│   ├── renderer.py                     # Jinja2 → HTML → WeasyPrint
│   ├── templates/
│   │   ├── ats_classic.html.j2
│   │   ├── ats_modern.html.j2
│   │   └── ats_minimal.html.j2
│   └── static/
│       ├── style.css
│       └── fonts/                      # embedded via @font-face in CSS
│
├── storage/                            # NEW: filesystem layout
│   ├── resumes/
│   │   └── {application_id}_v{version}.pdf
│   ├── cover_letters/
│   │   └── {application_id}_v{version}.pdf
│   └── logs/
│       ├── orchestrator.log
│       ├── per_portal/{portal}.log
│       └── errors.log
│
├── tests/                              # NEW
│   ├── unit/
│   ├── integration/
│   ├── fixtures/
│   └── mocks/
│
└── docs/
    ├── superpowers/specs/2026-06-30-universal-job-automation-platform-design.md
    └── adr/                            # Architecture Decision Records
```

---

## 8. Plugin Architecture

### 8.1 Plugin Interface (Abstract Base Class)

```python
# plugins/base.py
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import AsyncIterator, Optional

class ApplyType(str, Enum):
    IN_PLATFORM = "in_platform"
    EMAIL = "email"
    HYBRID = "hybrid"
    EXTERNAL_LINK = "external_link"
    UNSUPPORTED = "unsupported"

@dataclass
class Job:
    external_id: str
    portal: str
    url: str
    title: str
    company: str
    location: Optional[str] = None
    description: Optional[str] = None
    skills: list[str] = None
    experience: Optional[str] = None
    posted_at: Optional[str] = None
    apply_type: ApplyType = ApplyType.UNSUPPORTED
    hr_email: Optional[str] = None
    apply_url: Optional[str] = None

class JobSourcePlugin(ABC):
    name: str  # e.g. "linkedin", "technopark"

    @abstractmethod
    async def login(self) -> None: ...

    @abstractmethod
    async def search(self, query: dict) -> AsyncIterator[Job]:
        """Yield jobs from search; engine filters/dedupes."""

    @abstractmethod
    async def fetch_details(self, job: Job) -> Job:
        """Open job page, populate description/email/apply_url."""

    @abstractmethod
    async def apply_in_platform(self, job: Job, profile: dict) -> str:
        """Drive the website's own apply flow. Returns confirmation id."""

    async def healthcheck(self) -> bool:
        return True
```

### 8.2 Plugin Lifecycle

```mermaid
sequenceDiagram
    participant Engine
    participant Registry
    participant Plugin
    participant Browser

    Engine->>Registry: get_plugin("technopark")
    Registry->>Plugin: instantiate (lazy)
    Plugin->>Browser: launch context (Playwright)
    Engine->>Plugin: login(creds)
    Engine->>Plugin: search(filters)
    loop pages
        Plugin-->>Engine: AsyncIterator[Job]
    end
    Engine->>Plugin: fetch_details(job)
    Plugin-->>Engine: Job (populated)
    Engine->>StrategyRouter: route(job)
    alt apply_type=EMAIL
        Engine->>AI: tailor(job)
        Engine->>Gmail: send
    else apply_type=IN_PLATFORM
        Engine->>Plugin: apply_in_platform(job)
    end
```

### 8.3 Configuration Isolation

Each plugin has its own config under `config/portals/<name>.py`. The engine never reads portal-specific config; the plugin does. This allows safe parallel development by multiple contributors.

### 8.4 Browser Strategy per Plugin

| Plugin | Browser | Stealth | Proxy |
|---|---|---|---|
| LinkedIn | Selenium + UC | undetected-chromedriver | Optional residential |
| Technopark | Playwright Chromium | None (no anti-bot) | None |
| Infopark | httpx + BeautifulSoup | N/A (static HTML) | None |
| Cutshort | httpx (Next.js JSON) | N/A | None |
| Greenhouse/Lever/Ashby | httpx (JSON API) | N/A | None |
| Naukri | Playwright + `playwright-stealth` | Yes + nkparam harvester | Residential recommended |
| Hirist | Playwright | Light stealth | Optional residential |
| Wellfound | Playwright + stealth | DataDome-aware | Residential required |

---

## 9. Class Diagram

```mermaid
classDiagram
    class Orchestrator {
        +run(config) Result
        -_registry: PluginRegistry
        -_ai: AIPipeline
        -_email: GmailClient
        -_db: Database
        -_throttle: ThrottleMap
    }

    class PluginRegistry {
        +register(plugin)
        +get(name) JobSourcePlugin
        +all() list
    }

    class JobSourcePlugin {
        <<abstract>>
        +name: str
        +login()
        +search(query) AsyncIterator~Job~
        +fetch_details(job) Job
        +apply_in_platform(job, profile) str
    }

    class LinkedInPlugin
    class TechnoparkPlugin
    class InfoparkPlugin
    class NaukriPlugin
    class HiristPlugin

    class StrategyRouter {
        +route(job) ApplyPlan
    }

    class AIPipeline {
        +score_ats(jd, resume) float
        +tailor_resume(jd, master) Resume
        +generate_cover_letter(jd, master) Letter
        +generate_email(jd, master) Email
    }

    class GmailClient {
        +send(msg) str
        -_token: OAuthToken
    }

    class Database {
        +save_job(job)
        +save_application(app)
        +get_pending_jobs() list
    }

    Orchestrator --> PluginRegistry
    Orchestrator --> StrategyRouter
    Orchestrator --> AIPipeline
    Orchestrator --> GmailClient
    Orchestrator --> Database
    PluginRegistry --> JobSourcePlugin
    JobSourcePlugin <|-- LinkedInPlugin
    JobSourcePlugin <|-- TechnoparkPlugin
    JobSourcePlugin <|-- InfoparkPlugin
    JobSourcePlugin <|-- NaukriPlugin
    JobSourcePlugin <|-- HiristPlugin
```

---

## 10. Sequence Diagram — End-to-End Email Path

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant CLI
    participant Orchestrator
    participant Plugin as TechnoparkPlugin
    participant AI as AIPipeline
    participant Render as ResumeRenderer
    participant Gmail as GmailClient
    participant DB as Database

    User->>CLI: python run.py --portal technopark --query "python developer"
    CLI->>Orchestrator: start(config)
    Orchestrator->>Plugin: login()
    Orchestrator->>Plugin: search(query)
    Plugin-->>Orchestrator: Job(title, url, apply_type=EMAIL)
    Orchestrator->>DB: upsert Job
    Orchestrator->>Plugin: fetch_details(job)
    Plugin-->>Orchestrator: Job(description, hr_email)
    Orchestrator->>DB: update Job
    Orchestrator->>AI: tailor_resume(jd, master_cv)
    AI-->>Orchestrator: TailoredResume(json)
    Orchestrator->>AI: generate_cover_letter(jd, master_cv)
    AI-->>Orchestrator: CoverLetter(text)
    Orchestrator->>AI: generate_email(jd, master_cv)
    AI-->>Orchestrator: Email(subject, body)
    Orchestrator->>AI: score_ats(jd, tailored_resume)
    AI-->>Orchestrator: ats_score (e.g. 82)
    Orchestrator->>Render: render(tailored_resume, template)
    Render-->>Orchestrator: resume.pdf
    Orchestrator->>Render: render(cover_letter)
    Render-->>Orchestrator: cover_letter.pdf
    Orchestrator->>Gmail: send(to=hr_email, subject, body, attachments)
    Gmail-->>Orchestrator: message_id
    Orchestrator->>DB: save Application(status=SENT, message_id, ats_score)
    Orchestrator-->>CLI: report
```

---

## 11. Data Flow

### 11.1 PII/Data Classification

| Class | Examples | Storage | Encryption |
|---|---|---|---|
| Identity | name, email, phone, address | `resume_data.yaml` (gitignored), DB | At-rest via disk encryption; in-transit via TLS |
| Job content | JD text | DB | Plaintext |
| HR emails (third-party) | recruiter emails | DB | Plaintext (publicly published) |
| Generated artifacts | resume PDFs, cover letters | Filesystem under `storage/` | Plaintext (PII included) |
| Secrets | API keys, OAuth tokens, Gmail refresh token | `.env` (gitignored), OS keyring on prod | At-rest; never logged |
| Audit logs | apply attempts | DB + log files | Plaintext (no secrets) |

### 11.2 Lineage Tracking

Every email-sent application stores:
- The JD snapshot (hash + text).
- The resume version ID (links to a stored `Resume` row).
- The cover letter version ID.
- The email subject and body used (full text, not just ID).
- The Gmail message-id response.
- The timestamp.

This gives full audit and lets you reproduce or appeal any application.

---

## 12. Job Scraping Pipeline

### 12.1 Stages

```
[1] Search request
   ↓ (filters: keywords, location, experience, posted_within)
[2] Paginate search results
   ↓ (handle infinite scroll / pagination / JSON cursors)
[3] Deduplicate against local DB (external_id + portal)
   ↓
[4] Fetch details (parallel, rate-limited)
   ↓
[5] Extract structured fields (title, company, location, skills, JD, hr_email, apply_url)
   ↓
[6] Detect apply_type via plugin heuristics
   ↓
[7] Persist to DB (state: NEW)
```

### 12.2 Per-Portal Field Extraction Heuristics

| Field | Technopark | Infopark | Naukri | Hirist |
|---|---|---|---|---|
| Title | `.job-title` text | Table column 2 | `h1.jd-header-title` | `h1.job-title` |
| Company | `.company-name` | Table column 3 | `div.jd-header-comp-name a` | `.company-name` |
| Location | regex over body | Table column 4 | `span.loc` | `.job-location` |
| JD | `.job-description` | next-page text | `div.dang-inner-html` or API | `.job-description` |
| HR email | regex `[\w.+-]+@[\w-]+\.[\w.-]+` over body | direct `mailto:` link | often absent; fallback to "Apply on Naukri" | often absent |
| Posted date | `.posted-date` | Table column 1 | `.posted-date` | relative time string |

### 12.3 Email Extraction

Regex hierarchy applied in order:
1. `mailto:` href attributes.
2. `\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b` over visible text.
3. Cloudflare/obfuscation decode: `[at]`, `[dot]`, `&#64;`, `&#46;`, unicode homoglyphs.
4. Negatives: noreply@, no-reply@, support@, info@example.com template.

Match confidence written to DB; only HIGH confidence emails are auto-sent without human review (configurable).

---

## 13. AI Workflow

### 13.1 Master CV as Source of Truth

`config/resume_data.yaml` contains the user's real experience, skills, projects, education, links (GitHub, LinkedIn, portfolio) — structured, not free text. The AI **only re-orders, re-weights, and re-phrases**; it never invents.

Example top-level structure:
```yaml
person:
  full_name: ...
  email: ...
  phone: ...
  links: { github, linkedin, portfolio }
summary_seed: "<1-line general summary; AI rewrites>"
skills:
  hard: [{name, proficiency, years}]
  soft: [...]
experience:
  - {company, role, start, end, bullets: [...]}
projects:
  - {name, stack: [...], bullets: [...]}
education: [...]
certifications: [...]
```

### 13.2 Pipeline Stages

```mermaid
flowchart LR
    JD[JD Text] --> S[1. JD Parser]
    S --> K[Skills / Keywords / Required Experience]
    K --> T[2. Match against master CV]
    T --> Score[ATS Score 0-100]
    Score -->|score < threshold| Skip[Skip - low fit]
    Score -->|score ≥ threshold| R[3. Resume Tailor]
    R --> CV[4. Cover Letter]
    CV --> E[5. Email Body]
    E --> Render[Render PDFs]
    Render --> Send[Gmail API]
```

### 13.3 Stage Details

**1. JD Parser** — extracts: required skills, nice-to-have skills, years of experience, role seniority, location, employment type, salary if present. Output: structured JSON.

**2. Match** — keyword overlap + semantic similarity (embedding cosine if provider supports) between JD requirements and master CV.

**3. Resume Tailor** — given JD + master:
- Re-orders skills (most relevant first).
- Re-orders projects (most relevant first).
- Re-orders experience bullets (most relevant first).
- Rewrites bullets in XYZ-formula style where it improves ATS density.
- Writes a 2–3 line tailored summary.
- **Constraint:** never invents skills, employers, or projects not in master. Substitution allowed only when explicitly listed as equivalent (e.g., AWS ↔ GCP if user marked both).

**4. Cover Letter** — 200–280 words, mentions: role, company, 1 relevant project, 1 relevant skill match, call to action. Personalised to job title and company name.

**5. Email Body** — 80–140 words. Subject: `Application for {Title} - {Name}`. Body: greeting, interest, 1-line fit, links (GitHub, LinkedIn, portfolio), attachments mention, sign-off, contact. No emoji.

### 13.4 Guardrails ("No Fabrication" Enforcement)

Implemented as a post-generation validator in `ai_pipeline/guardrails.py`:
- All skills in the tailored resume must appear in `resume_data.yaml` (exact match, case-insensitive).
- All company names in experience must come from master.
- All project names must come from master.
- Numeric claims (years, team size, %) must come from master.
- Cover letter and email must not introduce new skill names not in master.
- If a check fails → either regenerate with explicit constraint or raise `GuardrailViolation`.

### 13.5 ATS Scoring Formula

```
score = 0.40 * keyword_match
      + 0.20 * section_completeness
      + 0.15 * bullet_strength
      + 0.15 * formatting_score (layout sanity)
      + 0.10 * length_fit
```

`keyword_match` = fraction of JD hard-skills (normalized, lemmatized) found in tailored resume text. This is what real ATS systems effectively measure at the keyword stage.

### 13.6 Provider Interface

```python
class LLMProvider(ABC):
    async def complete(self, system: str, user: str,
                       response_format: dict | None = None,
                       max_tokens: int = 2000) -> str: ...
```

Concrete: `OpenAIProvider`, `AnthropicProvider`, `GeminiProvider`, `OllamaProvider`. The orchestrator chooses via `config/ai/llm_config.py`. For long-tail cost control, per-call max_tokens enforced; daily token budget tracked.

---

## 14. Resume Generation Pipeline

### 14.1 Inputs

- Tailored resume JSON (from AI).
- Cover letter text (from AI).
- Master identity fields.
- Template choice (default `ats_classic`).

### 14.2 Rendering

```
JSON  →  Jinja2 template  →  HTML  →  WeasyPrint  →  PDF
```

### 14.3 Template Constraints (enforced in CSS + Python validator)

- Page size: A4 / Letter, 10–11pt body, 12–14pt headings.
- Margins: 0.5–0.75 inch.
- Single column.
- No tables for layout; tables only for true tabular data.
- All headings use `<h1>`/`<h2>` with semantic class names.
- Inline CSS (WeasyPrint supports it; `<style>` works for screen preview).
- Font subset embedded.
- Filename pattern: `Resume_{Company}_{RoleSlug}_{YYYYMMDD}.pdf`.

### 14.4 Versioning

Every generated resume gets a new row in `resume_versions` table with:
- `application_id` (FK)
- `version_number`
- `template_name`
- `rendered_at`
- `ats_score`
- `pdf_path`

You can re-render the same tailored resume with a different template without re-running AI.

---

## 15. Email Pipeline

### 15.1 OAuth Setup (one-time)

1. User creates GCP project.
2. Enables Gmail API.
3. Configures OAuth consent screen (External, test mode for personal use).
4. Creates OAuth Client ID (Desktop app).
5. Downloads `credentials.json` → stored at `~/.config/ujap/gmail_credentials.json`.
6. First run triggers consent → stores `token.json` with refresh_token.

Required scope: `https://www.googleapis.com/auth/gmail.send` (nothing else; cannot read inbox).

### 15.2 MIME Construction

```python
msg = MIMEMultipart()
msg["To"] = hr_email
msg["From"] = user_email
msg["Subject"] = subject
msg.attach(MIMEText(body, "plain"))
for path in attachments:
    with open(path, "rb") as f:
        part = MIMEBase("application", "pdf")
        part.set_payload(f.read())
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", f"attachment; filename={basename(path)}")
        msg.attach(part)
raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
```

### 15.3 Sending

```python
service.users().messages().send(userId="me", body={"raw": raw}).execute()
```

### 15.4 Pre-Send Checks

| Check | Action on fail |
|---|---|
| `hr_email` matches `^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$` | reject |
| `hr_email` not in suppression list (`noreply@`, etc.) | reject (defer to tomorrow) |
| Daily send count < `daily_cap` (default 100, well under 500) | reject |
| Quota-unit budget for today > cost of send | reject (defer) |
| Resume PDF non-empty, < 25 MB | reject |
| Cover letter PDF non-empty, < 25 MB | reject |
| Subject/body pass length checks | reject |

### 15.5 Post-Send

- Log Gmail `message_id`.
- Move to next job.
- If send fails with `429 rateLimitExceeded` or `403 quotaExceeded` → reschedule remaining jobs in this batch to next day.
- If `401 invalid_credentials` → trigger OAuth re-auth, abort run.

### 15.6 Anti-Spam Hygiene

- Warm-up: configurable daily cap ramp (e.g., 5 day-1, 10 day-2, … 100 day-30) to avoid Gmail flagging a new high-volume sender pattern.
- Personalization tokens (`{{first_name}}`) resolved per recipient.
- Sender signature includes real name + valid `List-Unsubscribe` mail header pointing to a user-controlled address.
- No link shorteners; raw https links only.
- One unique signature line per day to avoid identical-message signatures.

---

## 16. Database Schema

### 16.1 SQLAlchemy 2.0 Models (sketch)

```python
class Portal(Base):
    __tablename__ = "portals"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True, index=True)
    display_name: Mapped[str]
    enabled: Mapped[bool] = mapped_column(default=True)
    config_json: Mapped[dict] = mapped_column(JSON)

class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str]
    portal_id: Mapped[int] = mapped_column(FK("portals.id"))
    url: Mapped[str]
    title: Mapped[str]
    company: Mapped[str]
    location: Mapped[str | None]
    description: Mapped[str | None]
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    experience: Mapped[str | None]
    posted_at: Mapped[datetime | None]
    hr_email: Mapped[str | None]
    hr_email_confidence: Mapped[str | None]  # HIGH/MED/LOW
    apply_type: Mapped[str]  # ApplyType enum
    apply_url: Mapped[str | None]
    first_seen_at: Mapped[datetime] = mapped_column(default=utcnow)
    last_seen_at: Mapped[datetime]
    raw_html_hash: Mapped[str | None]
    __table_args__ = (UniqueConstraint("portal_id", "external_id"),)

class Application(Base):
    __tablename__ = "applications"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(FK("jobs.id"), unique=True)
    status: Mapped[str]  # PENDING/GENERATING/SENT/FAILED/SKIPPED
    error: Mapped[str | None]
    resume_version_id: Mapped[int | None] = mapped_column(FK("resume_versions.id"))
    cover_letter_version_id: Mapped[int | None] = mapped_column(FK("cover_letter_versions.id"))
    gmail_message_id: Mapped[str | None]
    sent_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime]

class ResumeVersion(Base):
    __tablename__ = "resume_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int | None] = mapped_column(FK("applications.id"))
    template_name: Mapped[str]
    pdf_path: Mapped[str]
    tailored_json: Mapped[dict] = mapped_column(JSON)
    ats_score: Mapped[int | None]
    rendered_at: Mapped[datetime] = mapped_column(default=utcnow)

class CoverLetterVersion(Base):
    __tablename__ = "cover_letter_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int | None] = mapped_column(FK("applications.id"))
    text: Mapped[str]
    pdf_path: Mapped[str]
    rendered_at: Mapped[datetime] = mapped_column(default=utcnow)

class EmailLog(Base):
    __tablename__ = "email_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(FK("applications.id"))
    to_email: Mapped[str]
    subject: Mapped[str]
    body: Mapped[str]
    gmail_message_id: Mapped[str | None]
    smtp_response: Mapped[str | None]
    sent_at: Mapped[datetime | None]
    error: Mapped[str | None]

class RateLimitEvent(Base):
    __tablename__ = "rate_limit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    portal: Mapped[str]
    occurred_at: Mapped[datetime] = mapped_column(default=utcnow)
    kind: Mapped[str]  # HTTP_429, CAPTCHA, SLOWDOWN
    backoff_seconds: Mapped[int]

class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str]   # "engine" | "plugin:<name>" | "ai" | "user"
    action: Mapped[str]  # "job.fetch", "email.send", ...
    target_id: Mapped[str | None]
    payload: Mapped[dict] = mapped_column(JSON)
    at: Mapped[datetime] = mapped_column(default=utcnow)
```

### 16.2 Indexes

- `jobs (portal_id, external_id)` — unique
- `jobs (apply_type, hr_email_confidence)` — partial
- `applications (status, sent_at)` — for dashboards
- `email_log (to_email)` — for suppression / duplicate detection

### 16.3 Migrations

Alembic. Initial migration creates the above. Future schema changes go through `alembic revision --autogenerate -m "..."`.

---

## 17. Anti-Bot & Stealth Strategy

### 17.1 Defense Layers (in order)

| Layer | Purpose | Implementation |
|---|---|---|
| 1. **Pre-flight** | Validate User-Agent, language, viewport, timezone match plausible user | Playwright `new_context(user_agent=..., locale=..., timezone_id=..., viewport={"width":1366,"height":768})` |
| 2. **Stealth patches** | Hide `navigator.webdriver`, mask plugins, fix Chrome UA inconsistencies | `playwright-stealth` (Python pkg, actively maintained) for Playwright; `undetected-chromedriver` for Selenium |
| 3. **Behavioral** | Look human | Random delays (2–8s) between requests; mouse moves; occasional scrolls; never act at exactly periodic intervals |
| 4. **Network** | Look like a residential user | Optional residential proxy per plugin (Bright Data, Smartproxy); TLS fingerprint from real Chrome |
| 5. **Persistence** | Don't lose session | Persist Playwright storage state to disk; resume across runs |
| 6. **Detection** | Know when you've been caught | Watch for HTTP 429, CAPTCHA DOM nodes (`#cf-challenge-running`, `g-recaptcha`), blank listings, login walls |

### 17.2 Per-Portal Anti-Bot Matrix

| Portal | Layer 1 | Layer 2 | Layer 3 | Layer 4 |
|---|---|---|---|---|
| Technopark | Standard | None | Light | None |
| Infopark | Standard | None | None | None |
| Cutshort | Standard | None | None | None |
| Greenhouse/Lever/Ashby | Standard (httpx) | N/A | None | None |
| Hirist | Standard | Light | Medium | Optional |
| Naukri | Standard | `playwright-stealth` | Aggressive | Residential recommended |
| Wellfound | Standard | `playwright-stealth` | Aggressive | Residential required |
| LinkedIn | Standard (Selenium) | `undetected-chromedriver` | Aggressive (existing) | Optional |

### 17.3 Honest Limitation

Stealth libraries patch *known* fingerprint signals. Modern bot managers (Akamai Bot Manager, DataDome, PerimeterX) use **behavioral analysis** (mouse trajectories, scroll velocity, request timing entropy) and **TLS fingerprinting** that pure-software patches cannot fix. For those portals, the only reliable path is:
1. Pay for a managed scraping service (ScraperAPI, Apify residential), **or**
2. Accept reduced scale and rely on logged-in browser context with realistic behavior, **or**
3. Don't build a native plugin; integrate the third-party paid API.

---

## 18. Error Handling, Retry, and Logging

### 18.1 Error Categories

| Category | Examples | Handling |
|---|---|---|
| **Transient** | Network timeout, 5xx, 429 | Retry with exponential backoff + jitter |
| **Session** | Cookie expired, login wall | Re-login, resume from checkpoint |
| **Parse** | Selector miss, structure change | Skip job, log to `errors.log`, alert after N in a row |
| **Rate limit** | HTTP 429, CAPTCHA, slow-down page | Apply backoff, switch proxy, abort run if persistent |
| **Auth** | OAuth token revoked, MFA required | Pause run, prompt user |
| **Quota** | Gmail daily cap hit | Defer remaining sends to next day |
| **Data quality** | Guardrail violation | Regenerate with stricter prompt or skip |
| **Fatal** | DB corruption, missing master CV | Abort run, alert |

### 18.2 Retry Strategy

```
attempt 1: immediate
attempt 2: wait 2s + jitter(0–1s)
attempt 3: wait 5s + jitter(0–2s)
attempt 4: wait 15s + jitter(0–5s)
attempt 5: wait 60s + jitter(0–15s)
attempt 6: give up → log → dead-letter
```

Per-category retry budgets:
- Transient HTTP: 5 attempts.
- Session re-login: 2 attempts.
- Parse: 0 attempts (selector mismatch is not transient).
- AI call: 3 attempts with model downgrade on persistent failure.
- Gmail send: 3 attempts; on `429 userRateLimitExceeded` defer to tomorrow.

### 18.3 Logging

- Library: **`loguru`** (structlog alt).
- Levels: `DEBUG` (driver actions), `INFO` (job fetched, email sent), `WARNING` (retry, low ATS), `ERROR` (skip, failure), `CRITICAL` (aborts).
- Outputs: stdout (colored) + rotating file per portal under `storage/logs/per_portal/` + JSON lines to `storage/logs/orchestrator.jsonl` for machine parsing.
- **Never log:** secrets, full OAuth tokens, full message bodies with PII beyond subject length; truncate bodies to first 200 chars in logs.

### 18.4 Checkpointing

The orchestrator checkpoints every N jobs (configurable, default 5) so a crash mid-run resumes without re-applying. State stored in DB: last processed `job_id` per portal.

---

## 19. Risk Analysis

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Portal changes HTML/CSS, selectors break | High | Medium | Selector abstraction; weekly canary run; CI test against saved HTML fixtures |
| Account banned on LinkedIn/Naukri | Medium | High | Per-user config; daily volume cap; encourage manual warm-up; **document this risk prominently** |
| Gmail marks account as spam | Medium | High | Warm-up ramp, unsubscribe header, plain-text bodies, personal tone; test inbox placement |
| AI hallucinates skills/experience | Medium | High | `guardrails.py` post-validation; never write to disk if violation; manual review toggle |
| Master CV leaks via prompt | Low | High | Use provider with zero retention; local Ollama option for full privacy |
| Resume parser rejects generated PDF | Low | Medium | Validate via `pdfminer` post-render; ensure single column, real text |
| Proxy service goes down | Medium | Medium | Pluggable proxy adapter; manual disable; degrade to direct for low-risk portals |
| LLM provider rate limit hit | Medium | Low | Multi-provider pool; auto-failover; backoff |
| ReCAPTCHA appears on logged-in apply | Medium | Medium | Pause run; do not solve; alert user to do manually |
| Resume master YAML accidentally committed | Low | High | `.gitignore` includes `config/resume_data.yaml` and `.env`; pre-commit secret scan |
| Duplicate emails sent to same recruiter | Medium | Medium | Suppression list keyed on `(hr_email, job_id)` and `(hr_email, company)` |
| OAuth token expires and stored refresh fails | Low | Medium | OAuth flow re-trigger; persist both access + refresh |
| Portals return localized (non-English) content | Medium | Low | Language detector per portal; LLM translation step before tailoring |

---

## 20. Legal and Ethical Considerations

This is the section to read carefully.

### 20.1 Scraping Legality (Jurisdictional Snapshot)

| Jurisdiction | Key Law | Posture |
|---|---|---|
| USA | CFAA, hiQ v. LinkedIn (2022, 9th Cir.) | Publicly accessible data scraping is generally not a CFAA violation; commercial republishing can attract state-law claims (trespass to chattels) |
| USA | CAN-SPAM Act | **Applies to commercial email**. Each violation: up to **$53,088** per email. Job-application emails are arguably transactional, not commercial — but **CAN-SPAM still applies if any "primary purpose" is commercial**. **Safe approach: comply anyway.** |
| EU/UK | GDPR, UK GDPR | B2B cold email permitted under legitimate interest; must provide opt-out; honor within 24–48 hours |
| India | IT Act 2000 + DPDP Act 2023 | Resume = personal data; candidate is Data Principal; recipient is Data Fiduciary. Consent or "legitimate use" exemption (employment purposes) applies for sending applications. |
| India | DPDP Act data localization | If sensitive personal data is transferred outside India, additional obligations apply |

### 20.2 ToS Compliance (Per Portal)

| Portal | ToS posture | Recommendation |
|---|---|---|
| LinkedIn | Explicitly prohibits scraping; aggressive enforcement | Document risk; default off; run on user's own account with `undetected-chromedriver` as parent project does; do not redistribute scraped data |
| Naukri | Explicitly prohibits automated apply; account-suspends | Document risk; cap daily applies; honor cease-and-desist if received |
| Indeed | Explicitly prohibits; C&D precedent | **Do not build native plugin**; recommend paid scraping-API path if needed |
| Glassdoor | Same ownership as Indeed; same posture | Same recommendation |
| Wellfound | Implicitly prohibits (login required, bot detection) | Document; personal-use only; low volume |
| Technopark / Infopark | No explicit anti-scraping terms observed | Higher comfort; treat as publicly published directory |
| Greenhouse / Lever / Ashby | Public Job Board APIs are **designed** for public consumption | High comfort; follow API ToS (rate, attribution) |

### 20.3 Email Compliance Checklist (For Every Send)

The application email is a **transactional/relational** message, not marketing, but we follow CAN-SPAM-style hygiene to be safe:

1. Accurate `From` and `Subject` (no deception).
2. Physical postal address in signature (configurable per user).
3. Working `List-Unsubscribe` header (points to user's reply-to).
4. Identify the message as an application.
5. Honor opt-out / reply "please remove" within 10 business days (and auto-suppress).
6. Do not use harvested addresses from sites that publish "do not email" notices.

### 20.4 Anti-Spam Hygiene (Recap)

- No purchased email lists.
- Each email is **personalised** (mentions role, company, 1 specific skill/project).
- Real human review toggle (per-portal or per-batch): `--require-review` flag pauses run after generation; sends only after user `approve` per email.
- Daily volume ramp-up.
- Per-portal suppression list.

### 20.5 "No-Fabrication" Ethical Principle

AI-generated resumes **must not** invent skills, employers, projects, certifications, or metrics. Enforced by `guardrails.py` plus a final user-side review toggle. Documented in README and every prompt template.

### 20.6 User Acknowledgment

On first run, the CLI must display:

```
By using this tool you acknowledge:
1. You are applying on your own behalf using your own credentials.
2. Automated job applications may violate target portals' Terms of Service.
3. Risk of account suspension or legal action is borne by you, not the authors.
4. Generated emails are transactional; you must include a valid physical address.
5. The AI may not fabricate experience — review every generated resume.
Type "I AGREE" to continue.
```

---

## 21. Testing Strategy

### 21.1 Pyramid

| Level | What | Tools | Coverage target |
|---|---|---|---|
| **Unit** | Selectors, parsers, guardrails, ATS scorer, MIME builder, retry logic | `pytest` | 90% on `engine/`, `ai_pipeline/guardrails.py`, `comm/gmail/` |
| **Integration** | Plugin against saved HTML fixtures; AI pipeline with mocked provider | `pytest` + VCR-style fixtures | One happy-path + one failure-path per plugin |
| **Contract** | Gmail API mock returns valid response; rate-limit simulator | `pytest-httpserver`, `vcrpy` | Required before any real send |
| **E2E** | Technopark + Infopark against real site, dry-run mode (no send) | Playwright `pytest-playwright` | Smoke test weekly |
| **LLM eval** | Snapshot of (JD, expected_tailored_resume) pairs; score by exact-match keyword set | `pytest` + golden JSON | 10 golden cases per portal |
| **Guardrail fuzz** | Random master CVs + adversarial JDs; guardrail must always pass | `hypothesis` | 1000 random cases in CI |

### 21.2 Saved HTML Fixtures

`tests/fixtures/{portal}/{job_id}.html` snapshots committed (or fetched on-demand from a controlled local mirror). Plugins parse these without network.

### 21.3 AI Eval Set

Curated 30-job benchmark covering:
- Backend (Python, Java, Go)
- Frontend (React, Vue)
- Data (ML, Analytics)
- DevOps
- Mobile

Each has a JD, expected top-10 skills, expected ordering of master CV projects. Guardrail test asserts no skill not in master appears in tailored output.

---

## 22. CI/CD Suggestions

### 22.1 GitHub Actions

| Workflow | Trigger | Jobs |
|---|---|---|
| `lint.yml` | push, PR | ruff, mypy, black --check |
| `test-unit.yml` | push, PR | pytest unit + integration |
| `test-guardrails.yml` | push, PR | pytest guardrail fuzz (1000 cases) |
| `test-ai-eval.yml` | nightly | golden LLM eval (cost-controlled) |
| `test-e2e.yml` | weekly | Playwright against staging URLs (dry-run) |
| `build-docs.yml` | push to main | build mkdocs site |
| `release.yml` | tag `v*` | build + push Docker image to GHCR |

### 22.2 Pre-commit

- `ruff check`
- `ruff format`
- `detect-secrets` (blocks commits with API keys / tokens / email addresses in code)
- `yaml` schema validation for `config/resume_data.yaml`

### 22.3 Containerization

- Single Dockerfile (`python:3.13-slim` + WeasyPrint native deps + Playwright browsers).
- Published to GHCR on tag.
- Entrypoint: `python run.py`.

### 22.4 Secrets Management

- Local dev: `.env` (gitignored).
- CI: GitHub Actions secrets.
- Production (if user self-hosts): recommend OS keyring or Docker secrets; never in env vars in compose file.

---

## 23. Scalability Considerations

### 23.1 Volume Targets (Personal Use)

| Metric | Target | Hard limit |
|---|---|---|
| Jobs discovered per day | 500 | — |
| Jobs applied per day (email) | 100 | 500 (Gmail free) |
| Jobs applied per day (in-platform, e.g., LinkedIn) | 50 | LinkedIn ToS unenforced; parent's project sets 100+ |
| AI calls per day | ~500 (tailor) + 500 (cover) + 500 (email) + 500 (score) ≈ 2000 | Provider rate limit |

### 23.2 Concurrency

- One browser context per portal, async within.
- Max 2 parallel portals (avoid cross-portal IP reputation bleed).
- Per-portal rate limiter (token bucket): default 1 request / 3 seconds, configurable.
- Async fetch-details with `asyncio.Semaphore(N)` per portal.

### 23.3 Multi-User (Future, Out of Scope v1.0)

If we ever expose multi-user:
- Add `users` table.
- Per-user `resume_data.yaml` + OAuth tokens.
- Per-user Gmail daily quota tracker.
- Sharded by `user_id` in all queries.
- Replace SQLite with managed Postgres (RDS / Cloud SQL).

### 23.4 Cost

At 100 applications/day with Claude Haiku (~$0.25/M input, $1.25/M output) and 4 calls × ~1500 tokens per app:
- Tokens: ~600k input + 600k output ≈ $0.15 + $0.75 = **~$0.90/day**.
- Gmail API: free.
- Proxy (residential for Naukri/Wellfound): ~$5–10/GB, ~10MB/day ≈ **~$0.05–0.10/day**.

Total ≈ **$1/day** for full automation at 100 applications.

---

## 24. Phased Implementation Roadmap

Each phase lists: **Goal, Complexity, Modules added, Dependencies, Deliverables, Blockers.**

### Phase 1 — Refactor Existing LinkedIn Project into Plugin Architecture

| Field | Detail |
|---|---|
| Goal | Extract the existing `runAiBot.py` monolith into the `engine/` + `plugins/linkedin/` structure without behavior change. |
| Complexity | **M (Medium) — 1–2 weeks** |
| Modules added | `engine/{orchestrator,strategy_router,retry,throttle,registry,models,db,selenium_adapter}`, `plugins/base.py`, `plugins/linkedin/{plugin,selectors,login}`, `engine/models.py` |
| Dependencies | None new (still `undetected-chromedriver`, `openai`) |
| Deliverables | • Existing Easy Apply flow runs unchanged via `python run.py --portal linkedin`.<br>• Original `runAiBot.py` becomes a thin shim calling new engine.<br>• Unit tests for orchestrator and registry. |
| Blockers | None. The biggest risk is breaking the working LinkedIn path; mitigate with daily-run regression and side-by-side comparison. |

### Phase 2 — Technopark Integration

| Field | Detail |
|---|---|
| Goal | Scrape Technopark listings; extract HR emails; route to EMAIL apply path. |
| Complexity | **S (Small) — 2–4 days** |
| Modules added | `plugins/technopark/{plugin,selectors}`, `config/portals/technopark.py` |
| Dependencies | Phase 1; Playwright (new dep) |
| Deliverables | • Plugin yields `Job` stream.<br>• HR email extracted with HIGH confidence.<br>• Dry-run mode produces (job, email, pdf paths) without sending. |
| Blockers | Phase 1. Anti-bot: none observed. Verify rate-limiting policies with site operators if commercial use is intended. |

### Phase 3 — Infopark Integration

| Field | Detail |
|---|---|
| Goal | Scrape Infopark; HR emails displayed publicly. |
| Complexity | **XS (Extra Small) — 1–3 days** |
| Modules added | `plugins/infopark/{plugin,selectors}`, `config/portals/infopark.py` |
| Dependencies | Phase 1; `httpx` + `beautifulsoup4` (httpx is already a Playwright transitive dep; add explicit dep) |
| Deliverables | • Plugin yields `Job` stream.<br>• HR email extraction.<br>• Dry-run tested. |
| Blockers | Phase 1. Optional: handle multi-page (numbered query strings). |

### Phase 4 — Gmail Integration with Automated Email Sending

| Field | Detail |
|---|---|
| Goal | OAuth2 + Gmail API `messages.send` with attachments. |
| Complexity | **M (Medium) — 3–5 days** |
| Modules added | `comm/gmail/{oauth,client,mime_builder}`, `comm/smtp_fallback.py`, `config/secrets.py` extensions, `.env.example` |
| Dependencies | Phase 1; `google-api-python-client`, `google-auth-oauthlib`, `google-auth-httplib2` |
| Deliverables | • One-time OAuth flow with `credentials.json`.<br>• `GmailClient.send(to, subject, body, attachments)` works.<br>• Token auto-refresh.<br>• Daily-quota guard.<br>• Manual-test CLI: `python run.py --send-test --to <user-email>`. |
| Blockers | Requires GCP project from the user; document setup steps clearly. Gmail account must not be on a restrictive Workspace policy that blocks OAuth apps. |

### Phase 5 — AI-Powered ATS Resume Generation

| Field | Detail |
|---|---|
| Goal | Given JD + master CV, produce ATS-scored tailored resume JSON + PDF. |
| Complexity | **M–L (Medium-Large) — 1–2 weeks** |
| Modules added | `ai_pipeline/{ats_scorer,resume_tailor,guardrails,providers/*}`, `resume_engine/{renderer,templates/*}`, `config/ai/{prompts/*,llm_config.py}`, `config/resume_data.yaml` schema |
| Dependencies | Phase 1; `openai` (already), `anthropic`, `google-generativeai`, `jinja2`, `weasyprint`, `pydantic` |
| Deliverables | • Master CV YAML validated against schema.<br>• ATS scorer returns 0–100 with breakdown.<br>• Resume tailor returns JSON satisfying guardrails.<br>• Three ATS templates render correctly.<br>• Golden eval set passes 80%. |
| Blockers | WeasyPrint native deps (Pango, Cairo) — install guide needed for Windows users. LLM provider cost; ship mock provider for tests. |

### Phase 6 — AI-Generated Cover Letters and Emails

| Field | Detail |
|---|---|
| Goal | Personalised cover letter PDF + email subject/body per job. |
| Complexity | **M — 3–5 days** |
| Modules added | `ai_pipeline/{cover_letter,email_body}`, prompt templates, `templates/cover_letter.html.j2` |
| Dependencies | Phase 5 |
| Deliverables | • Cover letter rendering.<br>• Email subject + body generation with token validation.<br>• End-to-end dry-run for one Technopark job produces all three artifacts. |
| Blockers | Phase 5. User review toggle must be functional before sending any real email. |

### Phase 7 — Naukri Integration

| Field | Detail |
|---|---|
| Goal | Search + apply (where feasible) on Naukri. |
| Complexity | **L (Large) — 2–4 weeks** |
| Modules added | `plugins/naukri/{plugin,nkparam,selectors}`, `config/portals/naukri.py` |
| Dependencies | Phase 1; `playwright-stealth`; reference: `Traverser25/NopeRi` patterns |
| Deliverables | • `search_jobs` working (search-only mode, no apply).<br>• `nkparam` token harvesting.<br>• Optional `apply_in_platform` behind per-user enable flag.<br>• Documented ToS risk in README. |
| Blockers | Naukri's anti-bot is aggressive; expect ongoing maintenance. **Recommend gating behind an explicit user opt-in AND a configurable hard daily apply cap (default 5).** Akamai may evolve defenses and break the pipeline. |

### Phase 8 — Hirist Integration

| Field | Detail |
|---|---|
| Goal | Scrape Hirist job listings; apply via profile submission. |
| Complexity | **M — 1 week** |
| Modules added | `plugins/hirist/{plugin,selectors}`, `config/portals/hirist.py` |
| Dependencies | Phase 1; Playwright; `playwright-stealth` (light) |
| Deliverables | • Search + fetch details working.<br>• Login flow for profile-based apply.<br>• Dry-run tested. |
| Blockers | Hirist's anti-bot is moderate; expect 1–2 weeks of selector maintenance. |

### Phase 9 — Additional Portals Based on Research

| Field | Detail |
|---|---|
| Goal | Add remaining easy and medium portals. |
| Complexity | **Variable** |
| Sub-tasks | • **Cutshort** (S, 2–3 days, Next.js JSON).<br>• **Foundit** (S, 3–5 days, public search API).<br>• **Freshersworld** (M, 1 week, residential proxy recommended).<br>• **Instahyre** (M, 1–2 weeks, Playwright, login).<br>• **Greenhouse / Lever / Ashby / SmartRecruiters ingestion** (S each, public JSON APIs; **apply** endpoint out of scope for v1.0).<br>• **Wellfound** (L, 2–3 weeks, DataDome-aware, opt-in only).<br>• **Workday** (L+, tenant-by-tenant, optional).<br>• **Indeed / Glassdoor** — **not building native plugin**; document third-party paid API path. |
| Modules added | `plugins/{cutshort,foundit,freshersworld,instahyre,wellfound,workday}/...` |
| Dependencies | All prior phases. |
| Deliverables | • Plugin per portal matching the same interface.<br>• Per-portal README with feasibility notes.<br>• Updated portal classification matrix in docs. |
| Blockers | Wellfound/Workday have long tails of per-tenant quirks. Indeed/Glassdoor are gated behind legal review (do not ship v1). |

### 24.x Roadmap Summary Table

| Phase | Duration | Cumulative |
|---|---|---|
| 1. Refactor to plugin arch | 1–2 wk | 2 wk |
| 2. Technopark | 2–4 d | 2.5 wk |
| 3. Infopark | 1–3 d | 3 wk |
| 4. Gmail API | 3–5 d | 4 wk |
| 5. AI resume | 1–2 wk | 6 wk |
| 6. Cover letter + email | 3–5 d | 7 wk |
| 7. Naukri | 2–4 wk | 11 wk |
| 8. Hirist | 1 wk | 12 wk |
| 9. Other portals | 4–8 wk | 20 wk |

---

## 25. Open Questions & Decisions Needed

These are the points where I'd value your input before we move to implementation planning. Each is a small decision, not a re-design:

1. **Resume template look-and-feel:** Should the default `ats_classic` mirror a modern Indian tech resume (Times New Roman, dense bullets) or a Western modern style (Calibri/Inter, generous whitespace)?
 Both must be ATS-safe.
2. **Storage of generated PDFs:** Should they live in `storage/resumes/` on the local filesystem (current proposal), or in a user-configurable cloud path (Google Drive, S3) from v1?
3. **Multiple simultaneous portal runs:** Should the CLI support a single-portal-at-a-time model (simpler) or a multi-portal concurrent model (more complex, requires IP isolation)?
4. **Review-then-send UX:** Default to fully automated (no human in the loop) or `--require-review` pause after generation, before send? For Phase 4 launch I'd recommend `--require-review` default.
5. **Daily cap default:** 100 emails/day is well under Gmail's 500 free limit. Comfortable or too high for first run?
6. **Naukri scope:** Do you want me to build a real Naukri apply path given the ToS risk, or only search + export to a "review queue" UI?
7. **AI provider default:** If you don't have a strong preference, I'd recommend Anthropic Claude Haiku 4.5 for cost/quality balance, with OpenAI GPT-4o-mini as fallback.
8. **Internationalization:** Any portals requiring non-English JDs (e.g., German StepStone, French APEC) in v1, or English-only?

---

## 26. Appendix: References

### Browsers & Automation
- Playwright vs Selenium vs Puppeteer 2026 — DataResearchTools, ProxiesAPI, Hashnode, ByteTunnels.
- Playwright Stealth (Python) — Scrapfly 2026.
- `undetected-chromedriver` — ultrafunkamsterdam (GPL-3.0).
- `playwright-stealth` (Python) — actively maintained.

### Gmail
- Gmail API Quotas (May 2026 update) — Google for Developers.
- Gmail API Limits 2026 — Unipile.
- Gmail API vs SMTP for Cold Email — Maildriply.
- Send Email from Python — Nylas CLI.

### Resume Generation
- md2cv (Jinja2 + WeasyPrint + DOCX).
- Resume-TailorExtension-Pro (FastAPI + Gemini + WeasyPrint + Jinja2).
- ResumeBurger (FastAPI + OpenAI + Jinja2 + WeasyPrint).
- ATS Resume Tailor (Claude Code 7-agent pipeline).

### Job Portals — Prior Art
- **Naukri:** `Traverser25/NopeRi` (Python, Selenium + nkparam); Thirdwatch Naukri scraper (TLS impersonation).
- **Wellfound:** `apoorvdarshan/wellfound-bot` (Playwright + GraphQL capture); Scrapfly How-To.
- **Cutshort:** Thirdwatch CutShort Scraper (Next.js `__NEXT_DATA__`).
- **Greenhouse/Lever/Ashby/SmartRecruiters:** `Babak-hasani/company-career-scraper` (free public JSON APIs).
- **Infopark / Technopark:** `vinothvino42/mcp-technopark-job-search` (MCP server using Puppeteer).
- **Foundit:** Parse.bot, Apify scrapers.
- **Freshersworld:** Apify scrapers; nrashok/Popular-JobListing-Web-Scraping-Scripts.

### Legal
- CAN-SPAM Act Compliance Guide — FTC.
- CAN-SPAM Act Public Law 108-187.
- Handling resume submissions under India's DPDP Act 2023 — CMS IndusLaw.
- Cold-email legality 2026 country guide — Litemail.
- Indeed Terms of Service — anti-automation clauses.

### Email Pipelines
- `wellfound-bot` — pattern for human-like Playwright with stealth.
- `imHardik1606/JobHunt` — Instahyre scraping + Greenhouse/Lever/Ashby ingest.
- `SaiRev0/autopilot-jobhunt` — 130+ careers pages with LLM scoring.
- `apoorvdarshan/wellfound-bot` — TLS-fingerprint-aware scraper.

---

**End of SDD v1.0 — Draft.** Awaiting review against the questions in §25 before producing the implementation plan.
