"""
Legislative Scraper — fetches live tax/regulatory headlines from:
  1. IRS RSS feed (federal)
  2. State revenue department news pages (auto-derived from client data)

All fetches are fire-and-forget with timeouts; failures are skipped gracefully.
"""
import json
import os
import logging
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

_HERE = os.path.dirname(os.path.abspath(__file__))
_FDE_ROOT = os.path.dirname(_HERE)
_REPO_ROOT = os.path.dirname(_FDE_ROOT)
DATA_DIR = os.path.join(_REPO_ROOT, "mock_data", "cpa_demo_data")

TIMEOUT = 8  # seconds per request

# ── IRS ───────────────────────────────────────────────────────────────────────

IRS_RSS_URL = "https://www.irs.gov/downloads/rss"
IRS_NEWSROOM_URL = "https://www.irs.gov/newsroom"


def fetch_irs_headlines() -> list[dict]:
    """Fetch last 20 IRS headlines via RSS; fall back to newsroom HTML scrape."""
    try:
        resp = httpx.get(IRS_RSS_URL, timeout=TIMEOUT, follow_redirects=True)
        if resp.status_code == 200:
            items = _parse_rss(resp.text, source="IRS", scope="federal")
            if items:
                return items[:20]
    except Exception as e:
        logger.warning("[LegislativeScraper] IRS RSS failed: %s — falling back to newsroom", e)

    # Fallback: scrape newsroom HTML
    try:
        resp = httpx.get(IRS_NEWSROOM_URL, timeout=TIMEOUT, follow_redirects=True)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")
        items = []
        for a in soup.select("a[href*='/newsroom/']")[:25]:
            title = a.get_text(strip=True)
            if len(title) < 15:
                continue
            items.append({
                "title": title,
                "date": datetime.utcnow().strftime("%Y-%m-%d"),
                "url": "https://www.irs.gov" + a["href"] if a["href"].startswith("/") else a["href"],
                "teaser": "",
                "source": "IRS Newsroom",
                "scope": "federal",
                "state": None,
            })
        return items[:20]
    except Exception as e:
        logger.warning("[LegislativeScraper] IRS newsroom HTML scrape failed: %s", e)
        return []


def _parse_rss(xml_text: str, source: str, scope: str, state: str | None = None) -> list[dict]:
    """Parse RSS XML into headline dicts."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    ns = {"atom": "http://www.w3.org/2005/Atom"}
    items = []

    # Standard RSS <item> elements
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = (item.findtext("description") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()
        if not title:
            continue
        # Normalize date
        try:
            from email.utils import parsedate_to_datetime
            dt = parsedate_to_datetime(pub_date).strftime("%Y-%m-%d")
        except Exception:
            dt = datetime.utcnow().strftime("%Y-%m-%d")
        items.append({
            "title": title,
            "date": dt,
            "url": link,
            "teaser": BeautifulSoup(desc, "lxml").get_text()[:300] if desc else "",
            "source": source,
            "scope": scope,
            "state": state,
        })

    # Atom <entry> elements
    for entry in root.iter("{http://www.w3.org/2005/Atom}entry"):
        title = (entry.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
        link_el = entry.find("{http://www.w3.org/2005/Atom}link")
        link = link_el.get("href", "") if link_el is not None else ""
        summary = (entry.findtext("{http://www.w3.org/2005/Atom}summary") or "").strip()
        updated = (entry.findtext("{http://www.w3.org/2005/Atom}updated") or "")[:10]
        if not title:
            continue
        items.append({
            "title": title,
            "date": updated or datetime.utcnow().strftime("%Y-%m-%d"),
            "url": link,
            "teaser": BeautifulSoup(summary, "lxml").get_text()[:300] if summary else "",
            "source": source,
            "scope": scope,
            "state": state,
        })

    return items


# ── State revenue dept URL map ─────────────────────────────────────────────────
# Maps state abbreviation → (display_name, news/RSS URL, fetch_type: "rss"|"html")
# Only states with known scrapable pages are included; others are skipped silently.

STATE_SOURCES = {
    "CA": ("California FTB", "https://www.ftb.ca.gov/about-ftb/newsroom/news-releases/index.html", "html"),
    "NY": ("New York Tax Dept", "https://www.tax.ny.gov/press/index.htm", "html"),
    "TX": ("Texas Comptroller", "https://comptroller.texas.gov/about/media-center/news/", "html"),
    "FL": ("Florida Dept of Revenue", "https://floridarevenue.com/taxes/taxesfees/Pages/newsarchive.aspx", "html"),
    "GA": ("Georgia Dept of Revenue", "https://dor.georgia.gov/news", "html"),
    "WI": ("Wisconsin DOR", "https://www.revenue.wi.gov/Pages/News/home.aspx", "html"),
    "IL": ("Illinois DOR", "https://tax.illinois.gov/about/news.html", "html"),
    "PA": ("Pennsylvania DOR", "https://www.revenue.pa.gov/GeneralTaxInformation/News%20and%20Statistics/Pages/default.aspx", "html"),
    "OH": ("Ohio Dept of Taxation", "https://tax.ohio.gov/about/news", "html"),
    "NC": ("NC Dept of Revenue", "https://www.ncdor.gov/news-media/press-releases", "html"),
    "VA": ("Virginia Tax", "https://www.tax.virginia.gov/news", "html"),
    "WA": ("Washington DOR", "https://dor.wa.gov/about/news-releases", "html"),
    "CO": ("Colorado DOR", "https://cdor.colorado.gov/press-releases", "html"),
    "AZ": ("Arizona DOR", "https://azdor.gov/news-room", "html"),
    "NJ": ("New Jersey Treasury", "https://www.nj.gov/treasury/taxation/press/index.shtml", "html"),
    "MA": ("Massachusetts DOR", "https://www.mass.gov/orgs/massachusetts-department-of-revenue/news", "html"),
    "MN": ("Minnesota DOR", "https://www.revenue.state.mn.us/news-releases", "html"),
    "IN": ("Indiana DOR", "https://www.in.gov/dor/about/newsroom/", "html"),
    "MO": ("Missouri DOR", "https://dor.mo.gov/business/news/", "html"),
    "NV": ("Nevada Dept of Taxation", "https://tax.nv.gov/News/Press_Releases/", "html"),
    "UT": ("Utah Tax Commission", "https://tax.utah.gov/news", "html"),
    "OR": ("Oregon DOR", "https://www.oregon.gov/dor/news/Pages/default.aspx", "html"),
    "MD": ("Maryland Comptroller", "https://www.marylandtaxes.gov/news/index.php", "html"),
    "SC": ("SC DOR", "https://dor.sc.gov/news", "html"),
    "AL": ("Alabama DOR", "https://www.revenue.alabama.gov/news-and-information/press-releases/", "html"),
    "LA": ("Louisiana DOR", "https://revenue.louisiana.gov/NewsAndPublications/PressReleases", "html"),
    "OK": ("Oklahoma Tax Commission", "https://www.oktax.state.ok.us/news", "html"),
    "KY": ("Kentucky DOR", "https://revenue.ky.gov/News%20and%20Publications/Press-Releases/Pages/default.aspx", "html"),
    "MI": ("Michigan Treasury", "https://www.michigan.gov/treasury/news", "html"),
    "TN": ("Tennessee DOR", "https://www.tn.gov/revenue/about/news-and-announcements.html", "html"),
    "WV": ("West Virginia Tax Dept", "https://tax.wv.gov/News/Pages/default.aspx", "html"),
    "NE": ("Nebraska DOR", "https://revenue.nebraska.gov/about/press-releases", "html"),
    "ND": ("North Dakota Tax", "https://www.nd.gov/tax/user/businesses/news", "html"),
    "HI": ("Hawaii DOR", "https://tax.hawaii.gov/news/", "html"),
    "AK": ("Alaska DOR", "https://www.alaska.gov/news/taxnews/", "html"),
    "ID": ("Idaho Tax Commission", "https://tax.idaho.gov/news/", "html"),
    "MS": ("Mississippi DOR", "https://www.dor.ms.gov/news", "html"),
    "IA": ("Iowa Dept of Revenue", "https://tax.iowa.gov/news", "html"),
    "KS": ("Kansas DOR", "https://www.ksrevenue.gov/news.html", "html"),
    "NM": ("New Mexico DOR", "https://www.tax.newmexico.gov/news/", "html"),
    "DC": ("DC Office of Tax & Revenue", "https://otr.cfo.dc.gov/page/news", "html"),
    "SD": ("South Dakota DOR", "https://dor.sd.gov/news/", "html"),
    "MT": ("Montana DOR", "https://mtrevenue.gov/news/", "html"),
    "WY": ("Wyoming DOR", "https://revenue.wyo.gov/news-and-events", "html"),
    "VT": ("Vermont DOR", "https://tax.vermont.gov/news", "html"),
    "ME": ("Maine Revenue", "https://www.maine.gov/revenue/news-and-alerts", "html"),
    "AR": ("Arkansas DFA", "https://www.dfa.arkansas.gov/news/", "html"),
    "RI": ("Rhode Island Tax", "https://tax.ri.gov/news", "html"),
    "NH": ("New Hampshire DRA", "https://www.revenue.nh.gov/news", "html"),
    "DE": ("Delaware DOR", "https://revenue.delaware.gov/news/", "html"),
}


def _fetch_state(state: str) -> list[dict]:
    """Fetch and parse news headlines for a single state. Returns [] on any failure."""
    if state not in STATE_SOURCES:
        return []
    display_name, url, fetch_type = STATE_SOURCES[state]
    try:
        resp = httpx.get(url, timeout=TIMEOUT, follow_redirects=True,
                         headers={"User-Agent": "Mozilla/5.0 (compatible; FirmBrainOS/1.0)"})
        if resp.status_code != 200:
            return []

        if fetch_type == "rss":
            return _parse_rss(resp.text, source=display_name, scope="state", state=state)[:10]

        # HTML: find <a> tags that look like news headlines
        soup = BeautifulSoup(resp.text, "lxml")
        items = []
        seen = set()
        # Try common headline selectors
        candidates = (
            soup.select("h2 a, h3 a, .news-title a, .press-release a, li.news a, article a")
            or soup.select("a")
        )
        for a in candidates:
            title = a.get_text(strip=True)
            href = a.get("href", "")
            if len(title) < 20 or title in seen:
                continue
            # Filter out nav/utility links
            if any(skip in title.lower() for skip in ["home", "contact", "login", "search", "skip", "menu"]):
                continue
            seen.add(title)
            full_url = href if href.startswith("http") else (url.rsplit("/", 1)[0] + "/" + href.lstrip("/"))
            items.append({
                "title": title[:200],
                "date": datetime.utcnow().strftime("%Y-%m-%d"),
                "url": full_url,
                "teaser": "",
                "source": display_name,
                "scope": "state",
                "state": state,
            })
            if len(items) >= 8:
                break
        return items
    except Exception as e:
        logger.debug("[LegislativeScraper] State %s scrape failed: %s", state, e)
        return []


def fetch_state_headlines(states: list[str]) -> list[dict]:
    """Fetch state revenue dept headlines for the given list of states, in parallel."""
    results = []
    # Only attempt states that have a known URL
    target_states = [s for s in states if s in STATE_SOURCES]
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = {pool.submit(_fetch_state, s): s for s in target_states}
        for future in as_completed(futures):
            try:
                results.extend(future.result())
            except Exception:
                pass
    return results


# ── Static fallback ────────────────────────────────────────────────────────────

def _load_static_rules() -> list[dict]:
    """Load the static legislative_updates.json as baseline rules."""
    path = os.path.join(DATA_DIR, "legislative_updates.json")
    if not os.path.exists(path):
        return []
    with open(path) as f:
        rules = json.load(f)
    # Convert to headline format so enrichment agent can process them uniformly
    # (they are already enriched, so tag them to skip re-enrichment)
    headlines = []
    for r in rules:
        headlines.append({
            "title": r.get("title", ""),
            "date": r.get("date", ""),
            "url": r.get("source", ""),
            "teaser": r.get("summary", ""),
            "source": r.get("source", "Static"),
            "scope": "state" if r.get("affects_states") else "federal",
            "state": (r.get("affects_states") or [None])[0],
            "_pre_enriched": r,  # skip LLM for these
        })
    return headlines


# ── Combined entry point ────────────────────────────────────────────────────────

def fetch_all_legislative(client_states: list[str]) -> list[dict]:
    """
    Fetch IRS + state headlines + static rules.
    Returns merged list deduplicated by title.
    """
    static = _load_static_rules()
    irs = fetch_irs_headlines()
    state = fetch_state_headlines(client_states)

    all_items = static + irs + state

    # Deduplicate by normalized title
    seen_titles: set[str] = set()
    deduped = []
    for item in all_items:
        key = item["title"].lower().strip()[:80]
        if key and key not in seen_titles:
            seen_titles.add(key)
            deduped.append(item)

    logger.info("[LegislativeScraper] Fetched %d total items (%d static, %d IRS, %d state)",
                len(deduped), len(static), len(irs), len(state))
    return deduped
