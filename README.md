# API Intelligence Pipeline

Researches 100 apps for agent-toolkit readiness: category, auth method, self-serve
vs gated access, API surface, MCP support, buildability, and the main blocker if
any — with an evidence URL behind every claim. Produces a single self-contained
`report.html` case study.

## What this actually does

```text
apps.csv
    │
    ▼
Tavily Search
    │
    ▼
Firecrawl Scrape
    │
    ▼
LLM Extraction (Groq/OpenRouter)
    │
    ▼
research.csv
    │
    ├── verifier.py
    ├── accuracy_checker.py
    ├── pattern_analyzer.py
    ▼
report.html
```

1. **Tavily** finds each app's official developer documentation, intelligently scoring URLs to prioritize official domains over community repositories.
2. **Firecrawl** scrapes that page to clean markdown, intelligently falling back on transient 5xx server errors.
3. **Composio's own Python SDK** is queried live to check whether a toolkit for
   the app already exists on the platform (`composio_helper.py`).
4. **Groq (OpenAI-compatible)** reads the scraped docs and extracts 10 structured fields
   as JSON, with automatic regex-based sleep for rate limits and exponential backoff for other errors.

5. A **verification loop** samples results and lets a human cross-check them
   against the real docs, scoring accuracy field-by-field, and comparing a
   "before" pass to an "after" pass once corrections are made.
6. Everything is assembled into one dark-themed `report.html`: headline
   patterns first, then the pipeline explanation, then verification hits/misses
   shown honestly, then the full data table.

## Setup

```bash
python -m venv venv
# Windows: venv\Scripts\activate
# Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
# Windows
copy .env.example .env
# macOS/Linux
cp .env.example .env
```

Fill in `.env` with your real keys:
- `TAVILY_API_KEY` — https://tavily.com
- `FIRECRAWL_API_KEY` — https://firecrawl.dev
- `GROQ_API_KEY` — https://console.groq.com/keys
- GROQ_MODEL — Model identifier configured for your Groq account (see Groq documentation for currently supported models).
- `MAX_RETRIES` — e.g. `5`
- `BASE_DELAY` — e.g. `2`
- `COMPOSIO_API_KEY` — optional. If omitted, the Composio toolkit check is
  skipped gracefully and that column just reads "Unknown" for every row.

`data/apps.csv` already contains all 100 apps from the assignment brief.

## Run the research pipeline

```bash
python main.py
```

- Resumable: if it stops partway (rate limit, network blip, you hit Ctrl+C),
  just run it again — it skips apps already written to `output/research.csv`.
- Thread-safe: uses locking when writing to the output CSV and incrementing counters.
- Writes `output/research.csv` and `output/run.log`.
- If you're on a free Groq tier and hit rate limits, the script will automatically parse the required sleep time from the API response and pause execution gracefully without burning your retry budget. However, if you hit a hard Tokens Per Day (TPD) limit, you must wait for it to reset.

## Run schema validation

```bash
python verifier.py
```
Checks every row is complete and well-formed (not empty, valid enum values,
evidence URL looks like a URL). Writes `output/verification_report.json`.
**This does not check factual correctness** — that's the next step.

## Run the accuracy verification loop

This is the "verify your accuracy, show before/after" part of the assignment.

```bash
# 1. Sample N apps for manual review
python accuracy_checker.py sample --n 15

# 2. Open output/accuracy_review.csv. For each row, open the evidence_url,
#    read the real docs, and fill in the human_<field> columns with what
#    you actually find. Leave a human_<field> blank if you agree with the
#    agent's answer.

# 3. Score that pass
python accuracy_checker.py score --pass-name pass1

# 4. Go fix whatever the misses revealed (tweak the prompt in
#    research_agent.py, re-scrape a specific app, manually patch a row in
#    research.csv) then re-sample the SAME apps to check improvement:
python accuracy_checker.py sample --n 15 --same-as-pass pass1

# 5. Fill in output/accuracy_review.csv again, then:
python accuracy_checker.py score --pass-name pass2

# 6. Compare the two passes
python accuracy_checker.py compare --pass-a pass1 --pass-b pass2
```

This produces `output/accuracy_report_pass1.json`, `..._pass2.json`, and
`output/accuracy_comparison.json` — all three feed directly into the final
HTML's verification section, including the accuracy delta.

## Compute patterns

```bash
python pattern_analyzer.py
```
Writes `output/pattern_analysis.json` — distributions across category, auth,
access model, API type, MCP support, buildability, blockers, and Composio
toolkit overlap, plus plain-English headline insight sentences.

## Generate the final report

```bash
python html_generator.py
```
Writes `output/report.html` — open it directly in a browser, or deploy it
(GitHub Pages / Netlify / Vercel static hosting all work since it's a single
self-contained file with no external calls at view-time).

## Full run, in order

```bash
python main.py
python verifier.py
python accuracy_checker.py sample --n 15
# ... fill in output/accuracy_review.csv by hand ...
python accuracy_checker.py score --pass-name pass1
python pattern_analyzer.py
python html_generator.py
```

## Files

| File | Purpose |
|---|---|
| `research_agent.py` | Tavily search (with URL scoring), Firecrawl scrape (with smart retries), Groq extraction with rate-limit parsing |
| `composio_helper.py` | Live Composio SDK check for existing toolkits |
| `main.py` | Orchestrates all 100 apps, resumable, continues past per-app failure |
| `verifier.py` | Schema/completeness validation |
| `accuracy_checker.py` | Sample → human cross-check → score → compare passes |
| `pattern_analyzer.py` | Distributions + generated insight sentences |
| `html_generator.py` | Builds the single self-contained `report.html` |
| `data/apps.csv` | The 100 apps from the assignment brief |

## Known limitations, stated honestly

- Extraction quality is only as good as what Tavily surfaces as the "official"
  doc and what Firecrawl can actually scrape — some docs are JS-rendered SPAs
  or behind auth walls that Firecrawl can't reach; those are caught and
  flagged `needs_human = Yes` with the specific reason rather than silently
  guessed at. Firecrawl specifically retries 5xx server errors up to 3 times before failing.
- Free-tier Groq API keys have strict rate limits (Requests Per Minute and Tokens Per Day). While the pipeline automatically parses the error messages to wait out temporary blocks, hitting the absolute daily limit requires waiting up to 24 hours to finish a large batch.
- The Composio toolkit-existence check does a name/slug match against the live
  toolkit directory; it can miss apps that exist under a different Composio slug
  than their public brand name, which is why it's reported as a signal
  (`composio_note` explains the match type), not an absolute claim.
