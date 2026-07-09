"""
Composio SDK integration point.

For every app we research, we also ask Composio directly: does a toolkit for
this app already exist on the platform? This is a genuine use of Composio's
own SDK inside the research pipeline (not a bolt-on) — it tells us, straight
from the source of truth, which of the 100 apps Composio has already solved
versus which are still greenfield research.

Requires COMPOSIO_API_KEY in .env. If it's not set, or the SDK/network call
fails for any reason, this degrades gracefully to "Unknown" rather than
breaking the pipeline — Tavily/Firecrawl/Gemini research still completes
either way.
"""
import os
import logging
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("composio_helper")

COMPOSIO_API_KEY = os.environ.get("COMPOSIO_API_KEY")

_client = None
_toolkit_cache = None


def _get_client():
    global _client
    if _client is not None:
        return _client
    if not COMPOSIO_API_KEY:
        return None
    try:
        from composio import Composio
        _client = Composio(api_key=COMPOSIO_API_KEY)
        return _client
    except Exception as e:
        logger.warning(f"Could not initialize Composio SDK client: {e}")
        return None


def _load_toolkit_names():
    """Fetch and cache the full list of Composio toolkit names/slugs once,
    rather than re-listing on every app (avoids 100x redundant API calls)."""
    global _toolkit_cache
    if _toolkit_cache is not None:
        return _toolkit_cache

    client = _get_client()
    if client is None:
        _toolkit_cache = set()
        return _toolkit_cache

    names = set()
    try:
        toolkits = client.toolkits.list()
        items = getattr(toolkits, "items", toolkits)
        for tk in items:
            slug = getattr(tk, "slug", None) or getattr(tk, "name", None)
            name = getattr(tk, "name", None) or slug
            if slug:
                names.add(str(slug).strip().lower())
            if name:
                names.add(str(name).strip().lower())
    except Exception as e:
        logger.warning(f"Could not list Composio toolkits: {e}")

    _toolkit_cache = names
    return _toolkit_cache


def check_existing_toolkit(app_name):
    """
    Returns a dict:
      {
        "composio_toolkit_exists": "Yes" | "No" | "Unknown",
        "composio_note": str
      }
    """
    if not COMPOSIO_API_KEY:
        return {
            "composio_toolkit_exists": "Unknown",
            "composio_note": "COMPOSIO_API_KEY not set — skipped live check",
        }

    try:
        names = _load_toolkit_names()
        if not names:
            return {
                "composio_toolkit_exists": "Unknown",
                "composio_note": "Composio toolkit list unavailable",
            }
        needle = app_name.strip().lower()
        # try exact match, then loose substring match (handles "Zoho CRM" vs "zoho")
        if needle in names or any(needle == n for n in names):
            return {
                "composio_toolkit_exists": "Yes",
                "composio_note": "Exact match found in Composio toolkit directory",
            }
        loose_hit = next((n for n in names if needle.split()[0] in n or n in needle), None)
        if loose_hit:
            return {
                "composio_toolkit_exists": "Yes",
                "composio_note": f"Likely match found in Composio toolkit directory ('{loose_hit}')",
            }
        return {
            "composio_toolkit_exists": "No",
            "composio_note": "No matching toolkit found in Composio directory as of this run",
        }
    except Exception as e:
        logger.warning(f"Composio lookup failed for {app_name}: {e}")
        return {
            "composio_toolkit_exists": "Unknown",
            "composio_note": f"Lookup failed: {e}",
        }
