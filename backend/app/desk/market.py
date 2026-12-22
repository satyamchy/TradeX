"""Shared one-minute history, completed IST bars and local studies."""
from datetime import datetime, time, timedelta
from .rules import enrich
from math import sin, isfinite
from statistics import fmean, pstdev
from threading import Lock
from time import monotonic
from app.trading.nse_session import IST, now_ist

FIELDS = ("timestamp", "open", "high", "low", "close", "volume")


def sample(start, end):
    result = {k: [] for k in FIELDS}
    while start < end:
        if start.weekday() < 5:
            t = datetime.combine(start, time(9, 15), IST)
            for i in range(375):
                p = 100 + 3*sin(i/21) + sin(i/6)
                row = [int(t.timestamp())+60*i, p, p+.4, p-.4, p+.2*sin(i), 500+i]
                for k, v in zip(FIELDS, row):
                    result[k].append(round(v, 2))
        start += timedelta(days=1)
    return result


def aggregate(data, minutes, now):
    groups = {}
    for stamp, o, h, l, c, v in zip(*(data[k] for k in FIELDS), strict=True):
        t = datetime.fromtimestamp(stamp, IST)
        offset = t.hour*60+t.minute-555
        if t.weekday() >= 5 or not 0 <= offset < 375 or t.second or stamp+60 > now:
            continue
        if not all(map(isfinite, (o,h,l,c,v))) or not (0 < l <= min(o,c) <= max(o,c) <= h and v >= 0):
            raise ValueError("Invalid OHLCV")
        start = stamp-offset%minutes*60
        if start in groups and stamp in groups[start]:
            raise ValueError("Duplicate candle")
        groups.setdefault(start, {})[stamp] = (o,h,l,c,v)
    bars = []
    for start, group in sorted(groups.items()):
        if len(group) != minutes:
            continue
        rows = [group[k] for k in sorted(group)]
        bars.append(dict(time=start, open=rows[0][0], high=max(r[1] for r in rows),
                         low=min(r[2] for r in rows), close=rows[-1][3], volume=sum(r[4] for r in rows)))
    return bars


def studies(bars, fast=9, slow=21):
    prices, ranges, volumes = [], [], []
    ema = {}
    day = None
    for b in bars:
        current = datetime.fromtimestamp(b["time"], IST).date()
        if day != current:
            day, pv, vol = current, 0, 0
        p,h,l,v = (b[k] for k in ("close","high","low","volume"))
        prev = prices[-1] if prices else p
        ranges.append(max(h,prev)-min(l,prev))
        prices.append(p)
        volumes.append(v)
        pv += (p+h+l)*v/3
        vol += v
        for n in {fast,slow,12,26}:
            last = ema.get(n,p)
            ema[n] = last+2*(p-last)/(n+1)
        window = prices[-20:]
        mean, width = fmean(window), 2*pstdev(window)
        changes = [y-x for x,y in zip(prices[-15:],prices[-15:][1:])]
        total = sum(map(abs,changes))
        b.update(fast=ema[fast], slow=ema[slow], sma=mean, upper=mean+width, lower=mean-width,
                 rsi=100*sum(max(x,0) for x in changes)/total if total else 50,
                 macd=ema[12]-ema[26], atr=fmean(ranges[-14:]), vwap=pv/vol if vol else None,
                 avgVolume=fmean(volumes[-20:]),shortSma=fmean(prices[-6:]),longSma=fmean(prices[-30:]))
    return enrich(bars)


class Market:
    def __init__(self, broker):
        self.broker, self.cache, self.lock = broker, {}, Lock()

    def load(self, request):
        today = now_ist().date()
        end = request.end or today
        start = request.start or end-timedelta(days=6)
        if not 0 <= (end-start).days <= 29 or end > today:
            raise ValueError("Choose up to 30 days ending today or earlier")
        if getattr(request,"source",None)=="Yahoo" and request.symbol!="DEMO":
            from .scanner.providers import Yahoo
            if request.minutes not in (5,15):
                raise ValueError("Yahoo research supports 5 or 15 minute bars")
            cache_key=("Yahoo",request.symbol,request.minutes)
            with self.lock:
                stamp,rows=self.cache.get(cache_key,(-100,[]))
                if not rows or monotonic()-stamp>=90:
                    rows=Yahoo().fetch([request.symbol],request.minutes).get(request.symbol,[])
                    if len(self.cache)>=16:
                        self.cache.pop(next(iter(self.cache)))
                    self.cache[cache_key]=(monotonic(),rows)
            now=now_ist().timestamp()
            bars=[b.copy() for b in rows if start<=datetime.fromtimestamp(b["time"],IST).date()<=end
                  and b["time"]+request.minutes*60<=now and all(isfinite(v) for v in b.values())]
            if not bars:
                raise ValueError("No completed Yahoo candles in this range")
            return dict(source="Yahoo · delayed / unverified",symbol=request.symbol,
                        bars=studies(bars,request.fast,request.slow))
        key = request.symbol, start, end+timedelta(days=1)
        demo = request.symbol == "DEMO"
        with self.lock:
            if key not in self.cache or monotonic()-self.cache[key][0] >= 30:
                data = sample(*key[1:]) if demo else self.broker.history(*key)
                if len(self.cache) >= 16:
                    self.cache.pop(next(iter(self.cache)))
                self.cache[key] = monotonic(), data
            data = self.cache[key][1]
        bars = aggregate(data, request.minutes, now_ist().timestamp())
        if not bars:
            raise ValueError("No completed bars for this range")
        return dict(source="Synthetic replay" if demo else "Dhan", symbol=request.symbol,
                    bars=studies(bars,request.fast,request.slow))


    def quotes(self, symbols):
        with self.lock:
            stamp, key, data = getattr(self,"recent",(0,None,None))
            if key == symbols and monotonic()-stamp < 4:
                return data
            if stamp and monotonic()-stamp < 1:
                raise BlockingIOError
            data = self.broker.quotes(symbols)
            self.recent = monotonic(),symbols,data
            return data
