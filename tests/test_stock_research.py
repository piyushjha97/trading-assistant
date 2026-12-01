import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from trading_assistant.llm.research import ResearchReport, run_research
from trading_assistant.market_context import SourceItem
from trading_assistant.research_fundamentals import filing_evidence

CUTOFF = datetime(2026, 12, 1, 9, tzinfo=timezone.utc)


def headline(record_id):
    return SourceItem(
        record_id=record_id, title=f"Headline {record_id}", source="Fixture",
        url=f"https://example.org/{record_id}", published_at=CUTOFF - timedelta(hours=1), known_at=CUTOFF,
    )


def report():
    return ResearchReport(
        as_of=CUTOFF, last_bar=CUTOFF - timedelta(minutes=15), explanation="",
        news_coverage="partial", market_coverage="available", fundamentals_coverage="available",
    )


def test_model_gets_backend_calculated_sentiment_and_fundamentals():
    model = Mock()
    model.complete.side_effect = [
        '{"headline_ratings":[{"headline_id":"news_1","score":2},{"headline_id":"news_2","score":-1}]}',
        '{"verdict":"BUY","evidence_ids":["rsi","news_1","operating_margin_pct"],"explanation":"Fixture."}',
    ]
    evidence = {"rsi": "58", "operating_margin_pct": "20"}
    result = run_research(model, "NSE:INFY", "intraday", evidence, (headline("1"), headline("2")), report())
    assert result.verdict == "BUY"
    assert result.news_sentiment == 0.5
    assert [rating.score for rating in result.headline_ratings] == [2, -1]
    final_input = json.loads(model.complete.call_args.args[0])
    assert final_input["headline_mean_sentiment"] == 0.5
    assert final_input["evidence"] == evidence
    assert "example.org" not in model.complete.call_args.args[0]


def test_foreign_headlines_block_the_verdict():
    model = Mock()
    model.complete.return_value = '{"headline_ratings":[{"headline_id":"not_supplied","score":2}]}'
    result = run_research(model, "NSE:INFY", "intraday", {"rsi": "58"}, (headline("1"),), report())
    assert result.verdict is None
    assert result.explanation == "The headline scores failed evidence validation."
    model.complete.assert_called_once()


def test_no_headlines_uses_one_call_and_validates_evidence_ids():
    model = Mock()
    model.complete.return_value = '{"verdict":"BUY","evidence_ids":["not_supplied"],"explanation":"Fixture."}'
    result = run_research(model, "NSE:INFY", "intraday", {"rsi": "58"}, (), report())
    assert result.verdict is None
    assert result.news_sentiment is None
    model.complete.assert_called_once()


def test_filing_metrics_exclude_future_publication(tmp_path):
    file = tmp_path / "fundamentals.json"
    file.write_text(json.dumps({"NSE:INFY": {
        "period_end": (CUTOFF - timedelta(days=90)).isoformat(),
        "published_at": (CUTOFF + timedelta(minutes=1)).isoformat(),
        "source_url": "https://example.org/filing",
        "operating_margin_pct": "20.1",
    }}))
    assert filing_evidence(file, "NSE:INFY", CUTOFF) == ("unavailable", {})
    status, evidence = filing_evidence(file, "NSE:INFY", CUTOFF + timedelta(days=1))
    assert status == "available"
    assert evidence["operating_margin_pct"] == "20.1"
