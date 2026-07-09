import os
import time
import random
import json
import logging
import requests
from dotenv import load_dotenv
from openai import OpenAI
load_dotenv()

logger = logging.getLogger("research_agent")

TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY")
FIRECRAWL_API_KEY = os.environ.get("FIRECRAWL_API_KEY")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")

TAVILY_URL = "https://api.tavily.com/search"
FIRECRAWL_URL = "https://api.firecrawl.dev/v1/scrape"
GROQ_MODEL = os.environ.get(
    "GROQ_MODEL",
    "llama3-70b-8192"
)

client = OpenAI(
    api_key=GROQ_API_KEY,
    base_url="https://api.groq.com/openai/v1"
)

MAX_RETRIES = int(os.environ.get("MAX_RETRIES", 5))
BASE_DELAY = float(os.environ.get("BASE_DELAY", 2))
EXTRACTION_FIELDS = [
    "category",
    "one_line_description",
    "auth_method",
    "self_serve_or_gated",
    "api_type",
    "api_scope",
    "mcp_support",
    "buildability",
    "main_blocker",
    "evidence_url",
]


class HumanNeededError(Exception):
    """Raised when the pipeline cannot resolve something automatically and
    flags the app for manual human follow-up instead of failing silently."""
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def find_documentation_urls(app_name, website):
    if not TAVILY_API_KEY:
        raise RuntimeError("TAVILY_API_KEY not set")
    query = f"{app_name} {website} official developer documentation API docs" if website else f"{app_name} official developer documentation API docs"
    payload = {
        "api_key": TAVILY_API_KEY,
        "query": query,
        "search_depth": "advanced",
        "max_results": 10,
        "include_answer": False,
    }
    resp = requests.post(TAVILY_URL, json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    results = data.get("results", [])
    if not results:
        raise HumanNeededError(f"Tavily found no documentation candidates for {app_name}")
    def score_url(url):
        url_lower = url.lower()
        score = 0
        
        avoid_domains = [
            "wikipedia", "apitracker", "stackoverflow", "blog", "tutorial",
            "nocodeapi", "rapiddevelopers", "supplygem", "grokipedia", "medium.com"
        ]
        if any(bad in url_lower for bad in avoid_domains):
            return -1000

        if website and website.lower() in url_lower:
            score += 50
        
        key_terms = ["docs", "developer", "developers", "api", "reference", "rest", "getting-started", "authentication"]
        for term in key_terms:
            if term in url_lower:
                score += 10
                
        strong_subdomains = ["docs.", "developer.", "developers.", "api."]
        for sub in strong_subdomains:
            if sub in url_lower:
                score += 20

        if "github.com" in url_lower:
            score += 15
            app_name_slug = app_name.lower().replace(" ", "")
            if f"github.com/{app_name_slug}" in url_lower:
                score += 20
            else:
                score -= 20
                
        if app_name.lower() == "salesforce":
            if "developer.salesforce.com" in url_lower:
                score += 100
            elif "github.com" in url_lower:
                score -= 100

        if app_name.lower() == "hubspot":
            if "authentication" in url_lower or "reference" in url_lower:
                score += 100
                
        return score

    scored_results = []
    for result in results:
        url = result["url"]
        score = score_url(url)
        if score > -500:
            scored_results.append((score, url))

    if not scored_results:
        raise HumanNeededError(f"Tavily found no valid documentation candidates for {app_name}")

    scored_results.sort(key=lambda x: x[0], reverse=True)
    return [url for score, url in scored_results]


def scrape_documentation(url):
    if not FIRECRAWL_API_KEY:
        raise RuntimeError("FIRECRAWL_API_KEY not set")
    headers = {
        "Authorization": f"Bearer {FIRECRAWL_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "url": url,
        "formats": ["markdown"],
    }
    
    for attempt in range(1, 4):
        try:
            resp = requests.post(FIRECRAWL_URL, json=payload, headers=headers, timeout=60)
            
            if resp.status_code in (500, 502, 503, 504):
                if attempt == 3:
                    raise HumanNeededError(f"Firecrawl failed with temporary error (status {resp.status_code}) after 3 attempts on {url}")
                time.sleep(2 ** attempt)
                continue
                
            if resp.status_code in (401, 403):
                raise HumanNeededError(f"Firecrawl was blocked/failed scraping {url} (status {resp.status_code})")
                
            resp.raise_for_status()
            data = resp.json()
            content = data.get("data", {}).get("markdown", "")
            if not content:
                raise HumanNeededError(f"Firecrawl returned empty content for {url} (likely JS-rendered or gated docs)")
            return content
            
        except requests.exceptions.RequestException as e:
            raise HumanNeededError(f"Firecrawl request failed for {url}: {e}")


def _filter_content(doc_text):
    keywords = [
        "authentication", "oauth", "api key", "rest", "graphql", "soap", 
        "api reference", "getting started", "quickstart", "webhooks", 
        "mcp", "model context protocol"
    ]
    paragraphs = doc_text.split('\n\n')
    relevant = []
    for p in paragraphs:
        if any(k in p.lower() for k in keywords):
            relevant.append(p)
    
    if relevant:
        filtered = "\n\n".join(relevant)
        return filtered[:15000] if len(filtered) > 15000 else filtered
    return doc_text[:5000]

def _build_prompt(app_name, category, doc_url, doc_text):
    truncated = _filter_content(doc_text)
    return f"""You are analyzing developer documentation to extract structured facts about an API/app named "{app_name}".

The category for this app is already provided: "{category}". Do NOT infer or change it. Return exactly the provided category.

Documentation source URL: {doc_url}

Documentation content:
---
{truncated}
---

Based only on the documentation content above, return a single JSON object with exactly these keys:
- category: exactly the string "{category}"
- one_line_description: one sentence describing what the app/API does
- auth_method: authentication method used (e.g. "OAuth2", "API Key", "Basic Auth", "Bearer Token"). Only return "Unknown" if genuinely not found in the documentation. Look closely for OAuth2, API Keys, Bearer Tokens, or Basic Auth.
- self_serve_or_gated: either "Self-serve" or "Gated" depending on whether a developer can get API access without manual approval
- api_type: one of "REST", "GraphQL", "RPC", "SOAP", "Other"
- api_scope: brief description of what the API covers/exposes
- mcp_support: "Yes", "No", or "Unknown" indicating whether the app has known MCP (Model Context Protocol) support
- buildability: one of "High", "Medium", "Low" indicating how easy it would be to build an integration
- main_blocker: the main blocker to integration if any, or "None"
- evidence_url: the URL used as evidence for these claims

Return ONLY the JSON object, no markdown formatting, no explanation.
"""


def _call_llm(prompt):
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY not set")

    last_error = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:

            response = client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0
            )

            return response.choices[0].message.content

        except Exception as e:

            last_error = str(e)

            delay = BASE_DELAY * (2 ** (attempt - 1)) + random.uniform(0, 1)

            logger.warning(
                f"LLM request failed. Retrying in {delay:.1f}s "
                f"(attempt {attempt}/{MAX_RETRIES})"
            )

            time.sleep(delay)

    raise RuntimeError(
        f"Groq failed after {MAX_RETRIES} retries.\n{last_error}"
    )
    


def extract_fields(app_name, category, doc_url, doc_text):
    prompt = _build_prompt(app_name, category, doc_url, doc_text)
    raw_text = _call_llm(prompt)
    raw_text = raw_text.strip()
    if raw_text.startswith("```"):
        raw_text = raw_text.strip("`")
        if raw_text.lower().startswith("json"):
            raw_text = raw_text[4:]
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as e:
        raise HumanNeededError(
    f"LLM returned non-JSON output for {app_name}: {e}"
)
    result = {}
    for field in EXTRACTION_FIELDS:
        result[field] = parsed.get(field, "Unknown")
    return result


def research_app(app_name, category, website):
    candidate_urls = find_documentation_urls(app_name, website)
    last_error = None

    for url in candidate_urls:
        try:
            doc_text = scrape_documentation(url)
            fields = extract_fields(app_name, category, url, doc_text)
            if not fields.get("evidence_url") or fields.get("evidence_url") == "Unknown":
                fields["evidence_url"] = url
            fields["app_name"] = app_name
            return fields
        except HumanNeededError as e:
            last_error = e
            logger.info(f"Failed to process {url} for {app_name}: {e}. Trying next candidate...")
            continue
    
    raise last_error or HumanNeededError(f"All documentation candidates failed for {app_name}")
