"""Owner-scoped research. No sizing, reservations, decisions or order submission."""
from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256
import json
from math import isfinite
from types import SimpleNamespace
from uuid import uuid4

from models.scan import manual_candidate, prior_analysis, save_analysis
from models.journey import append
from modules.M1_stock_selection.scanner.indicators import describe, freshness
from modules.M1_stock_selection.scanner.news import collect_news, evidence, start_news
from modules.M2_tradingagents.analysis import research
from modules.M2_tradingagents.analysis.technical import technical_report
from schemas.m1_discovery_schema import StockDiscoveryResult
from schemas.m2_analysis_schema import M2AnalysisRequest, StockAnalysisResult, StockFinding
from utils.nse_session import now_ist
from utils.web_search import TRUSTED, deduplicate_news

REQUIRED = "price minutes relativeVolume comparableDays ema9 ema21 vwap trend rsi atr support resistance previousLow previousHigh".split()


def valid(row):
    return (all(type(row.get(k)) in (float,int) and isfinite(row[k]) for k in REQUIRED)
            and all(row.get(k) is None or (type(row[k]) in (float,int) and isfinite(row[k]))
                    for k in ("eps","dailySma5","dailySma10"))
            and row["minutes"] in (5,15) and min(row["price"],row["vwap"],row["atr"])>0
            and 0<=row["rsi"]<=100 and row["relativeVolume"]>=0)


def state(d, now):
    stamp = datetime.fromisoformat(d.data_timestamp)
    expiry = datetime.fromisoformat(d.expiry)
    row = {**d.market_snapshot, **d.technical_indicators}
    if stamp>now or expiry<=now or expiry<=stamp:
        return "STALE"
    if not valid(row):
        return "INCOMPLETE"
    return {"Stale":"STALE","Prior close":"PRIOR_CLOSE"}.get(freshness(stamp,now,row["minutes"]),"CURRENT")


def reuse_chart(store, request):
    d = request.discovery
    if not request.candle_cache_reference or not request.reuse_indicators:
        return
    missing = [k for k in REQUIRED if d.technical_indicators.get(k) is None and d.market_snapshot.get(k) is None]
    if not missing:
        return
    bars = store.cached_bars(d.scan_id,d.symbol)
    minutes = d.market_snapshot.get("minutes",5)
    if not bars or bars[-1]["time"]+minutes*60!=datetime.fromisoformat(d.data_timestamp).timestamp():
        return
    for k in missing:
        value = bars[-1].get({"ema9":"fast","ema21":"slow","price":"close"}.get(k,k))
        if value is not None:
            target = d.market_snapshot if k=="price" else d.technical_indicators
            target[k] = value


def refresh_market(request,market,now):
    d = request.discovery
    if request.reuse_market_data and request.reuse_indicators and state(d,now) in ("CURRENT","PRIOR_CLOSE"):
        return
    if datetime.fromisoformat(d.data_timestamp)>now:
        return
    snapshot = d.market_snapshot
    minutes = snapshot.get("minutes",5)
    if minutes not in (5,15):
        return
    mode = {"Dhan":"DHAN","Yahoo":"YAHOO_FINANCE"}.get(snapshot.get("provider"),snapshot.get("provider","AUTO"))
    end = now.date()+timedelta(days=1)
    try:
        history = market.history.read(d.symbol,end-timedelta(days=21),end,minutes,mode=mode,refresh=True)
        values,_ = describe(history["bars"],minutes,now)
        stamp = datetime.fromisoformat(values["timestamp"])
        if values["freshness"]=="Stale":
            return
    except (OSError,ValueError,KeyError,TypeError,ArithmeticError,RuntimeError,AttributeError):
        return
    request.candle_cache_reference = None
    d.data_timestamp = values["timestamp"]
    expiry = stamp+timedelta(minutes=minutes+15)
    if values["freshness"]=="Prior close":
        expiry = (stamp+timedelta(days=3 if stamp.weekday()==4 else 1)).replace(hour=9,minute=15)+timedelta(minutes=minutes)
    d.expiry = expiry.isoformat()
    keys = "price change volume relativeVolume turnover gap comparableDays".split()
    d.market_snapshot = dict(company=snapshot.get("company"),minutes=minutes,provider=history["provider"],
                             **{k:values.get(k) for k in keys})
    d.technical_indicators = {k:v for k,v in values.items() if k not in keys}
    d.sector_context = {"sector":d.sector_context.get("sector")}
    d.warnings.append("Refreshed market snapshot. Discovery triggers require revalidation.")


def verified_headlines(d,now):
    accepted = []
    days = {"INTRADAY":1,"SWING":7,"SHORT_TERM":28}[d.trading_horizon]
    for item in d.news_evidence:
        try:
            date = datetime.fromisoformat(item["published"])
            host = item["publisher"].lower()
            if not any(host==domain or host.endswith("."+domain) for domain in TRUSTED):
                continue
            if not now-timedelta(days=days)<=date<=now or not item["url"].startswith("https://news.google.com/"):
                continue
            if isinstance(item["title"],str):
                accepted.append(item)
        except (TypeError,ValueError,KeyError,AttributeError):
            continue
    return list(deduplicate_news(accepted))


def investigate(request,market,now):
    d = request.discovery
    if state(d,now) in ("INCOMPLETE","STALE"):
        d.news_evidence = []
        return
    news = verified_headlines(d,now) if request.reuse_news else []
    if len(news)!=len(d.news_evidence):
        d.warnings.append("Excluded expired, duplicate or untrusted headlines")
    company = d.market_snapshot.get("company")
    sector = d.sector_context.get("sector")
    if request.analysis_mode=="DEEP_RESEARCH":
        if d.market_snapshot.get("provider") in ("DHAN","Dhan"):
            try:
                resolved = str(market.broker.resolve(d.symbol))
                if d.security_id and resolved!=d.security_id:
                    d.warnings.append("Instrument identity conflict")
                    return
                d.security_id = resolved
                overview = market.broker.cash_company(resolved) or {}
                industry, issuer_sector = overview.get("INDUSTRY"),overview.get("SECTOR")
                d.sector_context.update(issuer_industry=industry,issuer_sector=issuer_sector)
                if sector and (industry or issuer_sector):
                    matches = any(sector.casefold() in name.casefold() or name.casefold() in sector.casefold()
                                  for name in (industry,issuer_sector) if name)
                    d.sector_context["industry_consistent"] = matches
                    if not matches:
                        d.warnings.append("Issuer industry differs from discovery sector")
                sector = industry or issuer_sector or sector
                if d.market_snapshot.get("eps") is None and overview.get("EPS") is not None:
                    eps = float(overview["EPS"])
                    if isfinite(eps):
                        d.market_snapshot["eps"] = eps
            except (OSError,ValueError,TypeError,KeyError,RuntimeError):
                d.warnings.append("Company data unavailable")
        if len({n["publisher"] for n in news if n.get("exposure")=="Company"})<2:
            query = f'"{company or d.symbol}" India NSE results OR announcement OR order'
            extra,partial = collect_news(start_news(now,[query]),now,d.trading_horizon)
            news = list(deduplicate_news(news+extra))
            if partial:
                d.warnings.append("Incomplete news search")
    d.news_evidence = evidence(dict(company=company or d.symbol,sector=sector),news)
    if company and d.symbol!=company:
        matches = evidence(dict(company=d.symbol,sector=None),news)
        d.news_evidence = list(deduplicate_news(d.news_evidence+matches))[:5]
    named = [n for n in d.news_evidence if n["exposure"]=="Company"]
    publishers = {n["publisher"] for n in named}
    official = any(host in ("nseindia.com","bseindia.com","pib.gov.in","rbi.org.in") for host in publishers)
    d.sector_context["company_coverage"] = ("OFFICIAL_MENTION" if official else
        "MULTIPLE_PUBLISHERS" if len(publishers)>1 else "SINGLE_PUBLISHER" if named else "UNVERIFIED")
    if d.news_evidence and not named:
        d.warnings.append("Sector hypothesis only. Company exposure unverified")
    for item in d.news_evidence:
        if any(word in item["title"].lower().split() for word in ("denies","denied","retracts","cancels","disputes")):
            d.warnings.append("Disputed event requires confirmation")
            break
    if news and not d.news_evidence:
        d.warnings.append("No confirmed company or sector match")


def ai_findings(store,requests):
    if not requests or not store.paper.controls["ai_analysis"] or not store.paper.agent_enabled("ai"):
        return {}
    body = SimpleNamespace(kind="discovery",key=uuid4().hex,journey=requests[0].correlation_id,
        symbol=None,evidence=[r.discovery.model_dump(mode="json") for r in requests])
    try:
        text = research.analyse(SimpleNamespace(paper=store.paper),body)["output"]["report"].strip()
        try:
            items = json.loads(text.removeprefix("```json").removesuffix("```"))
        except ValueError:
            # Older providers may return prose for a single submitted symbol.
            if len(requests)!=1 or text.startswith(("[","{","```")):
                return {}
            items = [dict(symbol=requests[0].discovery.symbol,summary=text)]
        if not isinstance(items,list):
            return {}
        allowed = {r.discovery.symbol:{n["url"] for n in r.discovery.news_evidence} for r in requests}
        findings = {}
        counts = Counter(x.get("symbol") for x in items if isinstance(x,dict) and isinstance(x.get("symbol"),str))
        for item in items:
            try:
                finding = StockFinding.model_validate(item)
            except ValueError:
                continue
            if finding.symbol in allowed and counts[finding.symbol]==1:
                finding.sources = [s for s in finding.sources if s in allowed[finding.symbol]]
                findings[finding.symbol] = finding
        return findings
    except Exception:
        return {}


def assess(request: M2AnalysisRequest, now, finding=None) -> StockAnalysisResult:
    d = request.discovery
    status = state(d,now)
    row = dict(**d.market_snapshot)
    row.update(d.technical_indicators)
    row.update(symbol=d.symbol,horizon=d.trading_horizon,timestamp=d.data_timestamp,freshness=status)
    risks = list(d.warnings)
    reasons = []
    invalidation = ["Evidence expires or price loses VWAP or EMA alignment"]
    levels = {}
    direction, reports = "NEUTRAL", {}
    recommendation, strategy = "REJECT", None
    if status in ("STALE","INCOMPLETE"):
        reasons.append("No usable fresh market evidence after refresh")
    else:
        direction,reports = technical_report(row)
        reasons.append(reports["market"])
        eps = row.get("eps")
        if eps is None:
            risks.append("Earnings unavailable")
        elif eps<=0:
            risks.append("Non-positive earnings")
        else:
            reasons.append("Positive reported EPS. Valuation is unconfirmed.")
        if d.news_evidence:
            risks.append("Headline association does not establish business exposure")
            if len({n["publisher"] for n in d.news_evidence})<2:
                risks.append("No independent publisher corroboration")
        if request.analysis_mode!="TECHNICAL" and not finding:
            risks.append("AI review unavailable or malformed")
        if finding:
            reports["batchReview"] = finding.summary
            risks.extend(finding.risks+finding.contradictions)
        trend = row.get("dailySma5" if d.trading_horizon=="SWING" else "dailySma10")
        if "Instrument identity conflict" in risks:
            reasons.append("Instrument identity could not be verified")
        elif direction!="BULLISH":
            reasons.append("Long setup lacks trend confirmation")
        elif d.trading_horizon!="INTRADAY" and (not trend or row["price"]<=trend):
            reasons.append("Daily trend does not confirm the horizon")
        elif row["price"]<=row["atr"] or row["rsi"]>=80 or row["relativeVolume"]<1:
            reasons.append("Volatility, participation or RSI invalidates the setup")
        elif ("Disputed event requires confirmation" in risks or
              "Issuer industry differs from discovery sector" in risks or
              ("Event participation" in d.matched_strategies and
               d.sector_context.get("company_coverage") not in ("MULTIPLE_PUBLISHERS","OFFICIAL_MENTION")) or status!="CURRENT" or (eps is not None and eps<=0) or
              (finding and finding.contradictions) or
              (request.analysis_mode!="TECHNICAL" and not finding) or
              (request.analysis_mode=="DEEP_RESEARCH" and eps is None)):
            recommendation = "WATCH"
            reasons.append("Further confirmation required")
        else:
            recommendation = "CONSIDER_LONG"
            strategy = "Breakout" if row.get("breakout") and row["price"]>row["resistance"] else "Trend continuation"
            price, atr = row["price"],row["atr"]
            levels = dict(suggested_entry=price,stop_loss=round(price-atr,2),target=round(price+2*atr,2))
            reasons.append("Indicative close with one ATR downside and two ATR upside. M3 must reassess.")
    return StockAnalysisResult(analysis_id=request.analysis_id,correlation_id=request.correlation_id,
        discovery_id=d.discovery_id,symbol=d.symbol,exchange=d.exchange,security_id=d.security_id,
        trading_horizon=d.trading_horizon,analysis_mode=request.analysis_mode,recommendation=recommendation,
        reasoning=reasons,strategy=strategy,invalidation_conditions=invalidation,risks=list(dict.fromkeys(risks)),
        evidence=d,candle_cache_reference=request.candle_cache_reference,data_freshness=status,data_timestamp=d.data_timestamp,
        expiry=d.expiry,finding=finding,direction=direction,reports=reports,**levels)


def analyze_batch(store,market,requests,candidates,clock=now_ist,cancel=None):
    """Serialize submissions per authenticated desk. Never hold a DB transaction across provider I/O."""
    output = {}
    if len({r.discovery.symbol for r in requests}) != len(requests):
        raise ValueError("Submit one research brief per symbol per batch")
    with store.analysis_lock:
        jobs = []
        try:
            for original in requests:
                if cancel and cancel.is_set():
                    break
                request = original.model_copy(deep=True)
                d = request.discovery
                reuse_chart(store,request)
                refresh_market(request,market,clock())
                config = dict(version=2,mode=request.analysis_mode,reuse_news=request.reuse_news,
                              reuse_market_data=request.reuse_market_data,reuse_indicators=request.reuse_indicators)
                if request.analysis_mode!="TECHNICAL":
                    config["enabled"] = store.paper.controls["ai_analysis"] and store.paper.agent_enabled("ai")
                    if config["enabled"]:
                        profiles = research.settings(SimpleNamespace(paper=store.paper))
                        name = profiles["default"]
                        config["provider"] = name
                        config["settings"] = profiles["profiles"].get(name,{})
                data = d.model_dump(exclude={"discovery_id","scan_id","correlation_id"})
                fingerprint = json.dumps([data,config,state(d,clock())],sort_keys=True,default=str)
                key = "brief:"+sha256(fingerprint.encode()).hexdigest()
                with store.paper.transaction() as db:
                    prior = prior_analysis(db,key)
                    if prior and prior.status=="COMPLETED" and prior.result:
                        if prior.result["correlation_id"]!=request.correlation_id:
                            db.event("research",None,request.correlation_id,dict(module="M2",symbol=d.symbol,
                                analysis_id=prior.id,action="Reused completed assessment",status="COMPLETED"))
                            if candidates.get(d.symbol):
                                append(db,candidates[d.symbol][0],"Analysis","Reused assessment",analysis_id=prior.id)
                        output[d.symbol] = key,prior.result
                        continue
                    if prior and prior.status in ("QUEUED","RUNNING"):
                        continue
                    if prior:
                        request.analysis_id = prior.id
                    result_id,candidate = candidates.get(d.symbol,(None,None))
                    if prior:
                        candidate = prior.candidate_id
                    if not candidate:
                        candidate = manual_candidate(db,request)
                    values = dict(candidate_id=candidate,status="RUNNING",provider="LOCAL_TECHNICAL",
                                  configuration=config,started_at=clock(),attempts=1)
                    save_analysis(db,key,str(request.analysis_id),prior,values)
                jobs.append((request,key,result_id))
            for request,_,_ in jobs:
                investigate(request,market,clock())
            eligible = [r for r,_,_ in jobs if r.analysis_mode!="TECHNICAL" and
                        state(r.discovery,clock()) in ("CURRENT","PRIOR_CLOSE")]
            findings = {}
            for i in range(0,len(eligible),5):
                if not cancel or not cancel.is_set():
                    findings.update(ai_findings(store,eligible[i:i+5]))
            for request,key,result_id in jobs:
                symbol = request.discovery.symbol
                result = assess(request,clock(),findings.get(symbol))
                report = result.model_dump(mode="json")
                report["id"] = report["analysis_id"]
                with store.paper.transaction() as db:
                    existing = prior_analysis(db,key)
                    save_analysis(db,key,existing.id,existing,dict(status="COMPLETED",result=report,completed_at=clock()))
                    db.event("research",None,request.correlation_id,dict(module="M2",symbol=symbol,
                        scan_id=request.discovery.scan_id,analysis_id=report["id"],action="Stock assessment",
                        status="COMPLETED",output=report,provider=report["provider"],attempts=1))
                    if result_id:
                        append(db,result_id,"Analysis",result.recommendation,response=report)
                output[symbol] = key,report
        finally:
            for request,key,_ in jobs:
                if request.discovery.symbol not in output:
                    with store.paper.transaction() as db:
                        existing = prior_analysis(db,key)
                        save_analysis(db,key,existing.id,existing,dict(status="FAILED",completed_at=clock()))
    return output


def analyze_manual(store,market,selection,clock=None):
    clock = clock or now_ist
    now = clock()
    trace = uuid4().hex
    d = StockDiscoveryResult(discovery_id=trace+":"+selection.symbol,scan_id=trace,correlation_id=trace,
        symbol=selection.symbol,exchange="NSE",security_id=None,trading_horizon=selection.horizon,
        discovery_methods=["MANUAL"],matched_strategies=[],selection_score=0,priority="P3",score_breakdown={},
        selection_reason="Manual research",market_snapshot=dict(minutes=selection.minutes,provider=selection.provider),
        technical_indicators={},sector_context={},news_evidence=[],affordability_status="UNKNOWN",
        data_timestamp=now.isoformat(),expiry=now.isoformat(),recommended_analysis_mode=selection.analysis_mode,warnings=[])
    request = M2AnalysisRequest(correlation_id=trace,discovery=d,analysis_mode=selection.analysis_mode,requested_at=now)
    results = analyze_batch(store,market,[request],{},clock)
    if selection.symbol not in results:
        raise ValueError("Analysis already in progress")
    return StockAnalysisResult.model_validate(results[selection.symbol][1])
