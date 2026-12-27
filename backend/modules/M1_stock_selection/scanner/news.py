"""Publisher evidence is a research lead, never proof of impact."""
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timedelta
import re

from utils.web_search import news_search, deduplicate_news

POOL = ThreadPoolExecutor(max_workers=3, thread_name_prefix="event")
QUERIES = ("India RBI policy trade agreement exports tariffs global economy",
           "India NSE quarterly results orders corporate announcements",
           "Indian government policy industry sectors market news")


def start_news(now,queries=QUERIES):
    return [POOL.submit(news_search,query,int(now.timestamp())//600) for query in queries]


def collect_news(tasks, now, horizon):
    age = timedelta(days={"INTRADAY":1,"SWING":7,"SHORT_TERM":28}[horizon])
    done, pending = wait(tasks,timeout=6)
    rows = []
    for job in tasks:
        if job in done and not job.exception():
            rows.extend(r for r in job.result() if now-age<=datetime.fromisoformat(r["published"])<=now)
    for job in pending:
        job.cancel()
    rows.sort(key=lambda r:datetime.fromisoformat(r["published"]), reverse=True)
    return list(deduplicate_news(rows))[:50], any(j in pending or j.exception() for j in tasks)


def evidence(row, events):
    company = re.sub(r"\s+(limited|ltd)\.?$", "", row.get("company") or "", flags=re.I)
    sector = row.get("sector") or ""
    terms = [s for s in (company,sector,sector.rstrip("s")) if len(s)>=4]
    if not company:
        return []
    matches = []
    for event in events:
        for term in terms:
            if re.search(r"\b"+re.escape(term)+r"\b",event["title"],re.I):
                matches.append(dict(event,match=term,exposure="Company" if term==company else "Sector hypothesis"))
                break
    return matches[:5]
