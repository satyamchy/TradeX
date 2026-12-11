"""Persist a manual M1 handoff so the research job and decision share one identity."""

from datetime import datetime, timezone
from uuid import uuid4

from modules.M6_activity.tracking import observed
from modules.M2_tradingagents.analysis.manual_seed import ManualStockSeed
from modules.M1_stock_selection.instrument_master import InstrumentResolver
from modules.M1_stock_selection.repository import CandidateRepository
from modules.contracts import Candidate, CandidateBatch, Instrument


class ManualSeedStore:
    def __init__(self, repository: CandidateRepository, resolver: InstrumentResolver):
        self._repository = repository
        self._resolver = resolver

    @observed("M1", "manual_seed")
    def save(self, seed: ManualStockSeed, *, owner_id: int) -> Candidate:
        mapping = self._resolver.resolve(seed.symbol, seed.exchange)
        mapped_id = mapping.instrument.security_id if mapping else None
        if mapped_id and seed.security_id and seed.security_id != mapped_id:
            raise ValueError("Seed security_id conflicts with the local instrument master")
        security_id = mapped_id or seed.security_id
        now = datetime.now(timezone.utc)
        candidate = Candidate(
            candidate_id=uuid4(), batch_id=uuid4(),
            instrument=Instrument(symbol=seed.symbol, exchange=seed.exchange,
                                  trading_symbol=seed.symbol, analysis_ticker=f"{seed.symbol}.NS",
                                  security_id=security_id, segment="NSE_EQ"),
            selection_mode="MANUAL", selection_reason="Manual stock seed",
            validation_status="VALID" if security_id else "ANALYSIS_ONLY",
            mapping_source=mapping.mapping_source if mapped_id else "MANUAL_PAPER_SEED",
            resolved_at=now, created_at=now,
        )
        batch = CandidateBatch(batch_id=candidate.batch_id, status="COMPLETED",
                               candidates=[candidate], created_at=now)
        self._repository.create_batch(batch, [seed.symbol], owner_id, exchange=seed.exchange, horizon="INTRADAY")
        return candidate
