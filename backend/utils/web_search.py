from email.utils import parsedate_to_datetime
from functools import lru_cache
from urllib.parse import urlsplit
from xml.etree import ElementTree

import httpx

TRUSTED = ("pib.gov.in", "rbi.org.in", "nseindia.com", "bseindia.com", "reuters.com",
           "economictimes.indiatimes.com", "business-standard.com", "livemint.com", "thehindubusinessline.com")


@lru_cache(maxsize=12)
def news_search(query, _time_bucket):
    """Fixed endpoint only. Never follow links supplied by an article."""
    response = httpx.get("https://news.google.com/rss/search",
                         params=dict(q=query, hl="en-IN", gl="IN", ceid="IN:en"), timeout=5)
    response.raise_for_status()
    if len(response.content)>1_000_000 or b"<!ENTITY" in response.content:
        raise ValueError("Invalid news feed")
    rows = []
    for item in ElementTree.fromstring(response.content).findall("./channel/item")[:60]:
        source = item.find("source")
        if source is None:
            continue
        try:
            host = urlsplit(source.get("url","")).hostname or ""
            link = item.findtext("link","")
            date = parsedate_to_datetime(item.findtext("pubDate",""))
        except (ValueError,TypeError,OverflowError):
            continue
        if not any(host==d or host.endswith("."+d) for d in TRUSTED):
            continue
        title = item.findtext("title","").rsplit(" - ",1)[0][:240]
        if title and date.tzinfo and link.startswith("https://news.google.com/"):
            rows.append(dict(title=title,url=link,publisher=host,published=date.isoformat(),
                             status="Reported headline only"))
    return rows


def deduplicate_news(rows):
    seen = set()
    for row in rows:
        title = " ".join(row["title"].casefold().split())
        if title not in seen and row["url"] not in seen:
            seen.update((title,row["url"]))
            yield row
