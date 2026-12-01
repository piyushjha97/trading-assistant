from datetime import datetime
from decimal import Decimal
from pathlib import Path

from pydantic import AwareDatetime, BaseModel, ConfigDict, HttpUrl, TypeAdapter, ValidationError


class FilingMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    published_at: AwareDatetime
    period_end: AwareDatetime
    source_url: HttpUrl
    revenue_growth_yoy_pct: Decimal | None = None
    operating_margin_pct: Decimal | None = None


def filing_evidence(path: Path | None, listing: str, cutoff: datetime) -> tuple[str, dict[str, str]]:
    if path is None:
        return "not_connected", {}
    try:
        filings = TypeAdapter(dict[str, FilingMetrics]).validate_json(path.read_bytes())
    except (OSError, ValidationError):
        return "unavailable", {}
    filing = filings.get(listing)
    if filing is None or not filing.period_end <= filing.published_at <= cutoff:
        return "unavailable", {}
    evidence = {
        name: str(getattr(filing, name))
        for name in ("revenue_growth_yoy_pct", "operating_margin_pct")
        if getattr(filing, name) is not None
    }
    if not evidence:
        return "unavailable", {}
    evidence["fundamental_period_end"] = filing.period_end.date().isoformat()
    evidence["fundamental_published_at"] = filing.published_at.isoformat()
    return "available", evidence
