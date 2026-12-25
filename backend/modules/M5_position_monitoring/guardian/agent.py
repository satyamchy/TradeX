"""Advisory inference with a strict structured response and a transparent offline fallback."""
from decimal import Decimal as D
import httpx
from modules.M5_position_monitoring.approvals import sale_terms, tick
from modules.M5_position_monitoring.guardian.prompts import SYSTEM
from schemas.guardian_schema import Advice,Evidence


class PositionGuardianAgent:
    def __init__(self,config):
        self.config = config

    def _infer(self,evidence):
        response = httpx.post("http://127.0.0.1:11434/api/chat",timeout=self.config.timeout,
            trust_env=False,json={"model":self.config.model,"stream":False,"format":Advice.model_json_schema(),
            "messages":[{"role":"system","content":SYSTEM},{"role":"user","content":evidence.model_dump_json()}]})
        response.raise_for_status()
        return Advice.model_validate_json(response.json()["message"]["content"])

    def run(self,evidence:Evidence):
        model = self.config.model
        warning = None
        if model:
            try:
                advice = self._infer(evidence)
            except (httpx.HTTPError,ValueError,KeyError,TypeError):
                warning = "Local model unavailable or invalid output. Using technical rules."
                model = ""
        if not model:
            advice = self._technical(evidence)
        qty = max(1,evidence.quantity//2) if advice.recommendation=="PARTIAL_EXIT" else evidence.quantity
        terms = sale_terms(evidence.average,qty,advice.sellPrice)
        action = {"EXIT_RECOMMENDED": "SELL", "TRAILING_STOP": "HOLD", "SET_TARGET": "HOLD"}.get(
            advice.recommendation, advice.recommendation)
        return dict(**advice.model_dump(mode="json"),action=action,source=model or "Technical rules",warning=warning,
                    targetPct=str(round((advice.sellPrice/evidence.average-1)*100,2)),
                    quantity=qty,expectedNet=terms["net"],estimatedFees=terms["fees"],
                    observed=evidence.timestamp,indicators=evidence.indicators)

    @staticmethod
    def _technical(e):
        p = e.price
        b = e.indicators
        distance = max(D(".05"),D(str(b.get("atr") or p*D(".02"))))
        floor = D(sale_terms(e.average,e.quantity,p)["breakEven"])
        target = max(floor,tick(p+distance*2))
        weak = bool(b and b["fast"]<b["slow"] and p<D(str(b["vwap"] or p)))
        action = "HOLD"
        reason = "Insufficient confirmation for a change."
        if weak:
            action = "EXIT_RECOMMENDED"
            reason = "Fast EMA is below slow EMA and the close is below session VWAP."
        elif b.get("sma200") and p < D(str(b["sma200"])) and b["rsi"] < 40:
            action = "EXIT_RECOMMENDED"
            reason = "The mark is below the 200-session average and RSI is below 40."
        elif b and b["rsi"]>=70 and p>=floor:
            action = "PARTIAL_EXIT" if e.quantity>1 else "BOOK_PROFIT"
            reason = "RSI is elevated while the mark covers estimated costs."
        elif p>floor+distance:
            action,reason = "TRAILING_STOP","The mark exceeds estimated break-even by more than one volatility band."
        elif b and b["fast"]>b["slow"]:
            action,reason = "SET_TARGET","EMA 9 is above EMA 21. Review the two-ATR objective."
        if action in ("EXIT_RECOMMENDED","PARTIAL_EXIT","BOOK_PROFIT"):
            target = max(D(".05"),tick(p,False))
        return Advice(recommendation=action,sellPrice=target,cutoff=max(D(".05"),tick(p-distance,False)),
                      confidence=.55 if b else .2,reasoning=reason,
                      risk=("Below estimated break-even. " if p<floor else "")+
                      ("No candle history. Using 2% price distance. " if not b else "")+
                      "Technical estimate only. Check thesis, liquidity and quote age.")
