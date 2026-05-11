# RegWatch — AI Compliance Intelligence Agent
### AMD Developer Cloud Hackathon | Track 1: AI Agents & Agentic Workflows

---

## 1. Project Overview

**RegWatch** is a multi-agent compliance intelligence system for companies operating across multiple jurisdictions. Given a company's profile (industry, regions, size), it continuously monitors relevant regulatory bodies for rule changes, maps those changes against the company's current structure and disclosures, flags violations or risks, and generates actionable remediation briefs.

**Core Value Proposition:** A CFO or legal team shouldn't need to manually track 10+ regulatory feeds across jurisdictions. RegWatch does it automatically, surfaces only what's relevant, and tells you what to do about it.

---

## 2. Tech Stack

| Layer | Technology |
|---|---|
| Orchestration | LangGraph (StateGraph with parallel node execution) |
| LLM | Mistral 7B Instruct v0.3 or Llama 3.1 8B Instruct via AMD Developer Cloud (vLLM + ROCm) |
| Web Fetching | `httpx` + `BeautifulSoup4` / `newspaper3k` |
| Embeddings + RAG | FAISS + `sentence-transformers` (all-MiniLM-L6-v2) |
| Backend API | FastAPI |
| Frontend | React + TailwindCSS |
| Storage | SQLite (company profiles, violation history) + JSON flat files (regulatory cache) |
| Serving | vLLM on AMD MI300X via ROCm |
| Scheduling | APScheduler (periodic regulatory pulls) |

---

## 3. System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        USER INPUT                           │
│         Company Profile: industry, regions, size            │
│         Optional: Upload financials / past filings          │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                  PROFILE PARSER AGENT                       │
│  Extracts: sectors, applicable regulators, risk appetite    │
│  Output: CompanyContext object                              │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│             REGULATORY SOURCE ROUTER                        │
│  Maps company regions + industry to relevant reg bodies:    │
│  US → SEC, FINRA, FTC, IRS                                  │
│  EU → ESMA, EBA, GDPR (EDPB)                               │
│  UK → FCA, PRA, ICO                                         │
│  India → SEBI, MCA, RBI                                     │
│  Global → FATF, IOSCO, BIS                                  │
└──────────┬──────────────┬──────────────┬────────────────────┘
           │              │              │
           ▼              ▼              ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────┐
│  WEB FETCH   │ │  WEB FETCH   │ │  WEB FETCH   │   (parallel)
│  AGENT [1]   │ │  AGENT [2]   │ │  AGENT [N]   │
│  SEC RSS     │ │  FCA updates │ │  ESMA circs  │
└──────┬───────┘ └──────┬───────┘ └──────┬───────┘
       │                │                │
       └────────────────┼────────────────┘
                        ▼
┌─────────────────────────────────────────────────────────────┐
│                  AGGREGATOR + DEDUP NODE                    │
│  Merges fetched items, removes duplicates, timestamps       │
│  Classifies: NEW RULE / AMENDMENT / ENFORCEMENT / GUIDANCE  │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│               RELEVANCE FILTER AGENT                        │
│  RAG lookup against company profile                         │
│  Discards irrelevant circulars (e.g. banking rules          │
│  for a SaaS company)                                        │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│              VIOLATION CHECKER AGENT                        │
│  Maps relevant rules against:                               │
│  - Company's disclosed financials                           │
│  - Known structure (subsidiaries, board composition)        │
│  - Past filings (if uploaded)                               │
│  Output: List of [VIOLATION | RISK | WATCH | CLEAR]         │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│               RISK PRIORITIZATION NODE                      │
│  Scores each flag: severity × likelihood × deadline         │
│  Sorts: CRITICAL > HIGH > MEDIUM > LOW > INFORMATIONAL      │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│              RESPONSE DRAFTER AGENT                         │
│  Generates: compliance memo + remediation checklist         │
│  per flagged item                                           │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                  FINAL OUTPUT RENDERER                      │
│  Dashboard (React) + JSON API + downloadable PDF memo       │
└─────────────────────────────────────────────────────────────┘
```

---

## 4. Agent Definitions

### 4.1 Profile Parser Agent
**Input:** Raw company form submission  
**Responsibilities:**
- Extract industry vertical (fintech, pharma, SaaS, manufacturing, etc.)
- Map operating regions to jurisdiction codes
- Infer applicable regulatory frameworks based on industry × region matrix
- Store as `CompanyContext` object in LangGraph state

**Output schema:**
```json
{
  "company_name": "Acme Corp",
  "industry": "fintech",
  "regions": ["US", "EU", "IN"],
  "size": "mid-cap",
  "applicable_regulators": ["SEC", "ESMA", "SEBI", "RBI", "GDPR"],
  "risk_appetite": "medium",
  "last_updated": "2025-05-09T10:00:00Z"
}
```

---

### 4.2 Regulatory Source Router
**Input:** `CompanyContext`  
**Responsibilities:**
- Maintain a static registry of regulatory sources (URLs, RSS feeds, scrape targets)
- Map each regulator to its feed type: RSS / HTML page / API
- Return list of fetch tasks for parallel execution

**Regulatory Source Registry (partial):**

| Regulator | Region | Feed Type | URL Pattern |
|---|---|---|---|
| SEC | US | RSS | `https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=...` |
| FCA | UK | HTML | `https://www.fca.org.uk/news/news-stories` |
| ESMA | EU | HTML | `https://www.esma.europa.eu/press-news/esma-news` |
| SEBI | IN | HTML | `https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes` |
| EDPB (GDPR) | EU | RSS | `https://edpb.europa.eu/news/news_en/rss.xml` |
| FATF | Global | HTML | `https://www.fatf-gafi.org/en/publications.html` |
| MCA | IN | HTML | `https://www.mca.gov.in/content/mca/global/en/mca/circular-notifications.html` |
| FTC | US | RSS | `https://www.ftc.gov/news-events/news/press-releases/rss.xml` |

---

### 4.3 Web Fetch Agents (Parallel)
**Input:** List of fetch tasks from Router  
**Responsibilities:**
- Fetch regulatory updates from each source
- Parse HTML/RSS into structured items: `{title, date, url, body_snippet, regulator, type}`
- Cache results to avoid re-fetching on retry

**Execution model:** LangGraph `Send()` API to fan out fetch tasks in parallel — this is the key AMD compute justification (parallel I/O + LLM calls on MI300X).

---

### 4.4 Aggregator + Dedup Node
**Input:** All fetch results  
**Responsibilities:**
- Merge into a unified list
- Deduplicate by URL hash and title similarity (cosine similarity > 0.9 → drop)
- Classify each item by type: `NEW_RULE | AMENDMENT | ENFORCEMENT_ACTION | GUIDANCE | CONSULTATION`
- Attach `fetched_at` timestamp

---

### 4.5 Relevance Filter Agent
**Input:** Aggregated regulatory items + `CompanyContext`  
**Responsibilities:**
- Embed each regulatory item using sentence-transformers
- Compare against company profile embedding
- Threshold: cosine similarity > 0.4 → relevant
- LLM secondary pass on borderline items (0.3–0.4 range)
- Discard irrelevant items with reason logged

---

### 4.6 Violation Checker Agent
**Input:** Relevant regulatory items + company financials/disclosures (if uploaded)  
**Responsibilities:**
- For each regulatory item, prompt the LLM:
  > "Given this company profile and this regulatory update, is the company potentially in violation, at risk, or compliant? Provide reasoning."
- Output one of: `VIOLATION | AT_RISK | WATCH | CLEAR`
- Include specific clause reference and confidence score

---

### 4.7 Risk Prioritization Node
**Input:** Violation checker outputs  
**Formula:**
```
risk_score = (severity_weight × 0.5) + (deadline_urgency × 0.3) + (confidence × 0.2)
```

| Severity | Weight |
|---|---|
| VIOLATION (confirmed) | 1.0 |
| AT_RISK | 0.7 |
| WATCH | 0.4 |
| CLEAR | 0.0 |

**Output:** Sorted list of flags, grouped by priority tier.

---

### 4.8 Response Drafter Agent
**Input:** Prioritized flags  
**Responsibilities:**
- For each VIOLATION or AT_RISK flag, generate:
  - Executive summary (2–3 sentences)
  - Specific rule/clause violated
  - What the company must do (remediation checklist)
  - Estimated deadline
  - Recommended next step (legal review / disclosure / internal audit)
- For WATCH items: brief monitoring note only
- Output as structured JSON + human-readable memo

---

## 5. Enhanced Features

### 5.1 Company Risk Fingerprint

**What it is:** On first run (or on demand), generate a one-page risk profile showing which regulatory domains the company is most exposed to — visualized as a radar/spider chart across 6 axes.

**Axes:**
- Financial Reporting & Disclosure
- Data Privacy & Cybersecurity
- Anti-Money Laundering / KYC
- Consumer Protection
- Market Conduct
- Cross-Border / Tax Compliance

**How it works:**
- Single LLM call after Profile Parser Agent completes
- LLM scores each axis 0–100 based on company profile (industry × regions × size)
- Scores stored in SQLite, recalculated on every run
- Rendered as SVG radar chart in the React dashboard

**Output schema:**
```json
{
  "risk_fingerprint": {
    "financial_reporting": 82,
    "data_privacy": 91,
    "aml_kyc": 55,
    "consumer_protection": 70,
    "market_conduct": 48,
    "cross_border_tax": 63
  },
  "dominant_risk_area": "data_privacy",
  "generated_at": "2025-05-09T10:00:00Z"
}
```

**Dashboard placement:** Shown as a persistent sidebar widget — always visible regardless of which run the user is viewing. Updates subtly as violations accumulate (a confirmed GDPR violation pushes `data_privacy` score higher on next run).

---

### 5.2 Precedent Lookup

**What it is:** When a violation or AT_RISK flag is generated, automatically surface 1–2 real historical enforcement actions against similar companies for the same rule. Adds stakes and credibility to the flag.

**Example output on a flag card:**
```
⚖️ PRECEDENT
In 2023, SEC fined a US payments company $2.3M for the same
Rule 10b-5 disclosure delay. The company had a 9-day gap;
yours shows 11 days.
Source: SEC Enforcement Actions Database
```

**Implementation:**
- Curated dataset of ~200 real public enforcement actions (SEC EDGAR, FCA enforcement, ESMA decisions) stored as JSON
- Each action tagged with: `regulator`, `rule_reference`, `industry`, `penalty_amount`, `year`, `summary`
- At flag generation time: FAISS similarity search against the flag's `rule_reference` + `industry` to find top 2 matches
- LLM drafts a 2-sentence precedent note linking the match to the current flag
- Zero additional LLM calls if no match found (similarity score < threshold → skip silently)

**Edge cases:**
- No matching precedent found → section simply omitted from the flag card, no placeholder shown
- Multiple matches → show highest penalty amount (most impactful to the user)
- Precedent from different jurisdiction → include a note: "This precedent is from the FCA (UK); your exposure is under SEC (US). The rule logic is analogous."

---

### 5.3 Jurisdiction Conflict Detector

**What it is:** A dedicated agent that specifically looks for situations where complying with one jurisdiction's rules puts the company in conflict with another's. A genuinely novel capability that no off-the-shelf compliance tool handles well.

**Classic conflict pairs:**
| Conflict | Jurisdiction A | Jurisdiction B |
|---|---|---|
| Data deletion vs. record retention | GDPR Art. 17 (right to erasure) | SEC Rule 17a-4 (7-year retention) |
| Data localization vs. cross-border transfer | India DPDP Act | EU GDPR SCCs |
| Whistleblower anonymity vs. AML reporting | EU Whistleblower Directive | FATF Recommendation 20 |
| Crypto asset classification | SEC (security) | EU MiCA (utility token) |
| Consumer data sharing | CFPB Open Banking | GDPR data minimization |

**How it works:**
- Runs as a parallel node after the Relevance Filter, operating on the full set of relevant regulatory items
- Maintains a static conflict registry: known pairs of rules that are structurally incompatible
- For each pair where both rules are relevant to the company: LLM checks if both apply simultaneously
- If yes → generates a `CONFLICT` flag (separate from VIOLATION/AT_RISK)

**Conflict flag schema:**
```json
{
  "type": "JURISDICTION_CONFLICT",
  "priority": "HIGH",
  "rule_a": {
    "regulator": "GDPR",
    "clause": "Article 17 — Right to Erasure",
    "jurisdiction": "EU"
  },
  "rule_b": {
    "regulator": "SEC",
    "clause": "Rule 17a-4 — Record Retention",
    "jurisdiction": "US"
  },
  "conflict_summary": "GDPR requires deletion of personal data on user request within 30 days. SEC Rule 17a-4 requires retention of the same records for 7 years. Both apply to NovaPay's EU users who are also counterparties in US-regulated transactions.",
  "recommended_resolution": "Implement a data segregation architecture separating SEC-regulated transaction records (retained) from personal profile data (erasable). Consult securities counsel on permissible anonymization approaches.",
  "confidence": 0.83
}
```

**Dashboard treatment:** Conflict flags shown in a separate `⚡ Conflicts` tab, distinct from the main violations feed. Colored purple to distinguish from red/orange violation flags.

**Edge cases:**
- Conflict registry miss (new rule not in registry) → not detected; this is acceptable and noted in docs
- Low-confidence conflict (< 0.6) → downgraded to WATCH, not surfaced as CONFLICT
- Company only operates in one jurisdiction → conflict detector skips entirely (no cross-jurisdiction exposure)

---

### 5.4 Compliance Score

**What it is:** A single 0–100 score representing the company's overall compliance posture, recalculated on every run. Shown prominently on the dashboard with a trend line across runs.

**Scoring formula:**
```
base_score = 100

deductions:
  CRITICAL violation:  -20 per item (max -40)
  HIGH violation:      -12 per item (max -24)
  MEDIUM / AT_RISK:    -5  per item (max -15)
  WATCH:               -1  per item (max -5)
  CONFLICT flag:       -8  per item (max -16)

bonuses:
  All items acknowledged within 24h:  +3
  No violations in last 3 runs:       +5
  Dispute resolved in company favor:  +2

floor: 0 (score never goes negative)
```

**Score tiers:**

| Score | Label | Color |
|---|---|---|
| 85–100 | Compliant | Green |
| 65–84 | Monitor | Yellow |
| 40–64 | At Risk | Orange |
| 0–39 | Critical | Red |

**Trend line:** SQLite stores score per run with timestamp. React renders a sparkline showing last 10 runs. A sudden drop is immediately visible — more informative than reading individual flags.

**Score change explanation:** When score drops between runs, a one-line explanation is shown:
```
Score dropped 14 points since last run.
Reason: 1 new CRITICAL violation (SEC disclosure) + 1 new CONFLICT flag (GDPR vs SEC retention).
```

**Edge cases:**
- First run ever → no trend line shown, just current score
- Score improves (violations resolved/disputed) → green delta shown: "↑ 8 points since last run"
- All sources stale → score shown with `⚠️ RELIABILITY WARNING — based on cached data`
- Score = 100 → show `✓ CLEAN BILL` badge instead of numeric score (feels more rewarding)

---

## 6. Response Format

### 6.1 Dashboard Card (per flag)

```
┌──────────────────────────────────────────────────────────┐
│ 🔴 VIOLATION — SEC Rule 10b-5 (Insider Trading)          │
│ Regulator: SEC | Jurisdiction: US | Detected: 2025-05-09 │
├──────────────────────────────────────────────────────────┤
│ Summary:                                                  │
│ A recent SEC enforcement circular indicates companies     │
│ must disclose material non-public information within 4    │
│ business days. Based on your last 10-K filing date vs.   │
│ the event date on record, a gap of 11 days was detected.  │
├──────────────────────────────────────────────────────────┤
│ Remediation Checklist:                                    │
│ ☐ File Form 8-K immediately with corrected disclosure    │
│ ☐ Engage securities counsel within 48 hours              │
│ ☐ Conduct internal audit of disclosure timeline          │
│ ☐ Review insider trading policy with board               │
├──────────────────────────────────────────────────────────┤
│ Deadline: 5 business days from today                      │
│ Confidence: 87%  | Source: sec.gov/enforce/...            │
└──────────────────────────────────────────────────────────┘
```

### 6.2 JSON API Response Schema

```json
{
  "run_id": "uuid-v4",
  "company": "Acme Corp",
  "generated_at": "2025-05-09T10:30:00Z",
  "summary": {
    "total_items_scanned": 142,
    "relevant_items": 18,
    "violations": 2,
    "at_risk": 5,
    "watch": 4,
    "clear": 7
  },
  "flags": [
    {
      "id": "flag-001",
      "status": "VIOLATION",
      "priority": "CRITICAL",
      "regulator": "SEC",
      "jurisdiction": "US",
      "rule_reference": "Rule 10b-5",
      "title": "Material disclosure delay detected",
      "summary": "...",
      "remediation": ["Step 1", "Step 2", "Step 3"],
      "deadline": "2025-05-14",
      "confidence": 0.87,
      "source_url": "https://sec.gov/...",
      "detected_at": "2025-05-09T10:30:00Z"
    }
  ],
  "data_freshness": {
    "SEC": "2025-05-09T09:00:00Z",
    "FCA": "2025-05-09T08:45:00Z",
    "ESMA": "STALE — last fetched 2025-05-08T14:00:00Z",
    "SEBI": "FETCH_FAILED — using cached data from 2025-05-08"
  },
  "errors": []
}
```

### 6.3 Violation Memo (Downloadable)

For CRITICAL/HIGH items, a structured memo is auto-generated:

```
COMPLIANCE ALERT MEMO
Generated by RegWatch | 2025-05-09

TO: Legal & Compliance Team, Acme Corp
RE: Potential violation of SEC Rule 10b-5

BACKGROUND
[2–3 sentence description of the rule and what changed]

DETECTED ISSUE
[Specific gap found between company's disclosed data and rule requirements]

REQUIRED ACTIONS
1. [Action with owner and deadline]
2. [Action with owner and deadline]
3. [Action with owner and deadline]

REGULATORY REFERENCE
Source: [URL]
Published: [Date]
Effective: [Date]

DISCLAIMER
This memo is AI-generated for informational purposes. 
Consult qualified legal counsel before taking action.
```

---

## 7. Edge Cases & Error Handling

### 7.1 Web Fetch Failures

**Scenario:** A regulatory source (e.g. FCA, SEBI) is unreachable or returns 4xx/5xx.

**Handling:**
```python
async def fetch_with_fallback(source: RegSource) -> FetchResult:
    try:
        result = await httpx.get(source.url, timeout=10)
        result.raise_for_status()
        return parse(result, source)
    except httpx.TimeoutException:
        # Retry once with 15s timeout
        try:
            result = await httpx.get(source.url, timeout=15)
            return parse(result, source)
        except:
            return FetchResult(
                source=source,
                status="TIMEOUT",
                data=load_cache(source),  # Fall back to last cached data
                cache_age=get_cache_age(source),
                warning="Using cached data — live fetch timed out"
            )
    except httpx.HTTPStatusError as e:
        return FetchResult(
            source=source,
            status=f"HTTP_{e.response.status_code}",
            data=load_cache(source),
            warning=f"Source returned {e.response.status_code} — using cache"
        )
    except Exception as e:
        return FetchResult(
            source=source,
            status="FETCH_FAILED",
            data=load_cache(source),
            warning=f"Unknown error: {str(e)} — using cache"
        )
```

**User-facing behavior:**
- Dashboard shows a `⚠️ STALE DATA` badge on the affected regulator's card
- Response JSON includes `data_freshness` field with per-source status
- If cache age > 48 hours, flag is shown with a `DATA RELIABILITY: LOW` warning

---

### 7.2 Empty or Malformed Regulatory Feed

**Scenario:** A source is reachable but returns empty content, broken HTML, or no parseable items.

**Handling:**
- Log parse failure with raw response snippet
- Attempt secondary parser (try RSS → HTML fallback, or vice versa)
- If both fail: skip source, mark as `PARSE_FAILED` in output
- Do NOT surface as an error to the user unless all sources for a jurisdiction fail

---

### 7.3 LLM Inference Failure or Timeout

**Scenario:** vLLM endpoint on AMD cloud is overloaded, times out, or returns a malformed response.

**Handling:**
- Retry up to 3 times with exponential backoff (2s, 4s, 8s)
- If all retries fail: return deterministic fallback — skip LLM-dependent steps (violation checker, drafter) and surface raw regulatory items as `UNANALYZED` with a warning
- Never block the entire pipeline for one LLM failure

**User-facing behavior:**
```json
{
  "status": "PARTIAL",
  "warning": "LLM analysis unavailable for 3 items due to inference timeout. Raw regulatory updates are shown below for manual review.",
  "unanalyzed_items": [...]
}
```

---

### 7.4 No Regulatory Items Found

**Scenario:** All sources are fetched successfully but zero items match the company profile after relevance filtering.

**Handling:**
- Do not return an empty response silently
- Return a `CLEAN_BILL` response with explanation:
```json
{
  "status": "CLEAN_BILL",
  "message": "No new regulatory updates relevant to your company profile were detected in the last 7 days.",
  "last_significant_update": "2025-05-02",
  "sources_checked": 8,
  "items_scanned": 94,
  "items_after_filter": 0
}
```

---

### 7.5 Ambiguous Company Profile

**Scenario:** User provides insufficient or contradictory profile information (e.g., region = "Global", industry = "Technology" — too broad to be useful).

**Handling:**
- Profile Parser Agent detects low-confidence profile
- Returns clarification request before proceeding:
```json
{
  "status": "CLARIFICATION_NEEDED",
  "message": "Your company profile is too broad to generate precise compliance results.",
  "clarifications_needed": [
    "Which specific financial services does your company offer?",
    "Do you handle personal data of EU residents? (for GDPR applicability)"
  ]
}
```
- Frontend prompts user to fill in missing fields before running the agent pipeline

---

### 7.6 Duplicate Run Prevention

**Scenario:** User triggers analysis twice in quick succession.

**Handling:**
- Hash the `CompanyContext` object
- If an identical run completed within the last 30 minutes, return the cached result immediately with a `CACHED_RESULT` flag
- Show timestamp: "Analysis last run 12 minutes ago. Showing cached results."

---

### 7.7 High Violation Count

**Scenario:** Analysis returns 10+ violations (likely means the profile was too broad, or the company has serious issues).

**Handling:**
- Cap the auto-generated detailed memos at top 5 by priority score
- Remaining items shown as summary cards without full memo
- Warning message: "High number of flags detected. Consider narrowing your company profile or consulting legal counsel directly."

---

### 7.8 Source Rate Limiting

**Scenario:** Fetching too many pages from a single regulatory domain triggers a 429 or soft block.

**Handling:**
- Per-domain rate limiter: max 5 requests per domain per run, with 1s delay between requests
- If 429 is received: back off for 60 seconds, then retry once
- If still blocked: use cached data, log the block

---

## 8. What Happens on a Violation

### Severity Levels and Automated Actions

| Level | Trigger Condition | Automated Response |
|---|---|---|
| CRITICAL | Confirmed violation with high confidence (>80%) + short deadline | Full memo generated, red dashboard banner, email alert |
| HIGH | Confirmed violation with moderate confidence (60–80%) OR AT_RISK with regulatory deadline within 14 days | Full memo generated, orange banner |
| MEDIUM | AT_RISK item with deadline > 14 days | Summary card + abbreviated checklist |
| LOW | WATCH item — monitor only | Single-line feed item |
| INFO | CLEAR item or new rule with no current impact | Archive only, not surfaced in dashboard |

### Violation Response Flow

```
VIOLATION DETECTED
       │
       ├── Generate structured violation record
       │     - Rule reference
       │     - Detected gap / evidence
       │     - Confidence score
       │     - Source URL + date
       │
       ├── Draft remediation memo (LLM)
       │     - Executive summary
       │     - Step-by-step actions
       │     - Deadlines
       │     - Recommended owner (Legal / Finance / Board)
       │
       ├── Store in violation history (SQLite)
       │     - Enables "was this flagged before?" check
       │     - Tracks whether remediation was acknowledged
       │
       └── Render on dashboard
             - Red card at top of feed
             - Download memo button
             - Acknowledge button (marks as seen, logs timestamp)
             - Escalate button (marks for legal review)
```

### False Positive Handling

- Every flag has a `"Dispute this flag"` button
- Clicking it prompts: "Why do you think this is incorrect?" (free text)
- Feedback stored and used to fine-tune relevance filter threshold over time
- Flag is moved to `DISPUTED` status and excluded from future identical detections

---

## 9. Scheduling & Data Freshness

- **On-demand:** User can trigger a fresh run at any time
- **Scheduled:** APScheduler runs a background fetch every 6 hours
- **Cache TTL:** 24 hours per source (configurable)
- **Stale threshold:** If source data is > 48 hours old, all flags from that source are marked `LOW RELIABILITY`

---

## 10. AMD Compute Justification

The parallel web fetch architecture (Section 3, 4.3) directly benefits from AMD MI300X:

- N regulatory sources are fetched in parallel using LangGraph `Send()` API
- Each fetch result is independently embedded and scored (parallel vector ops)
- Violation checker runs N LLM inference calls in parallel (batched via vLLM)
- All LLM calls use Mistral 7B Instruct or Llama 3.1 8B Instruct served via vLLM on ROCm

**Key metric to surface in demo:** Total analysis time for 8 sources with 100+ items should complete in < 30 seconds on MI300X — highlight this in the submission video.

---

## 11. MVP Scope (2-Day Build)

### Day 1
- [ ] Company profile input (FastAPI endpoint + React form)
- [ ] Regulatory Source Router (static registry, 4–5 sources)
- [ ] Web Fetch Agents (SEC, FCA, ESMA, SEBI — parallel via LangGraph Send)
- [ ] Aggregator + Dedup Node
- [ ] Basic Relevance Filter (embedding-based)
- [ ] Error handling for fetch failures (retry + cache fallback)
- [ ] Risk Fingerprint Agent (single LLM call post-profile parse, radar chart in UI)
- [ ] Precedent dataset (curate ~50 enforcement actions as JSON, FAISS index)

### Day 2
- [ ] Violation Checker Agent (LLM-based, connected to vLLM on AMD)
- [ ] Jurisdiction Conflict Detector (parallel node, static conflict registry)
- [ ] Risk Prioritization Node
- [ ] Response Drafter Agent (memo generation + precedent lookup per flag)
- [ ] Compliance Score (formula-based, sparkline trend in UI)
- [ ] React dashboard (flags feed, conflicts tab, score widget, radar chart, memo download)
- [ ] Edge cases: empty results, LLM timeout, stale data badges
- [ ] Demo video prep: run against a real company profile (e.g. a fintech operating in US + EU)

### Cut if time runs out
- Scheduled background runs (APScheduler)
- Dispute / false positive feedback loop
- Email alerts
- SQLite violation history

---

## 12. Demo Script (for submission video)

1. Open RegWatch. Enter company: "NovaPay — fintech, operating in US and EU, handles consumer payment data"
2. Click "Run Compliance Check"
3. Show fetch agents running in parallel (loading state per source)
4. Results appear: Compliance Score = 61 (AT RISK, orange) — shown prominently at top
5. Show Risk Fingerprint radar chart — data_privacy and financial_reporting spiking
6. Expand CRITICAL flag: SEC disclosure delay
7. Show auto-generated memo + precedent note: "SEC fined a similar payments company $2.3M for this in 2023"
8. Download the memo
9. Switch to ⚡ Conflicts tab — show GDPR Art.17 vs SEC Rule 17a-4 conflict card
10. Expand conflict: show the resolution recommendation (data segregation architecture)
11. Show data freshness panel — SEBI marked as STALE (intentional demo of error handling)
12. Show score trend sparkline — first run, so flat line with current score
13. Close with: total runtime on AMD MI300X — highlight speed vs CPU baseline

---

*Built for AMD Developer Cloud Hackathon | Track 1: AI Agents & Agentic Workflows*
