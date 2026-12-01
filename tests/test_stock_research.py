import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from trading_assistant.llm.research import ResearchReport, run_research
from trading_assistant.market_context import SourceItem
from trading_assistant.llm.discovery import parse_discovery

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


def test_discovery_rejects_unopened_headline_and_unsubstantiated_filing():
    published = "2026-11-30"
    filing = "https://www.infosys.com/investors/results"
    news = "https://www.reuters.com/technology/valid"
    data = {"choices": [{
        "finish_reason": "stop",
        "message": {
            "content": json.dumps({
                "news": [
                    {"title": "Infosys updates outlook", "published_on": published, "url": news},
                    {"title": "Invented", "published_on": published, "url": "https://www.reuters.com/invalid"},
                ],
                "fundamentals": [
                    {"metric": "operating_margin_pct", "value_pct": "20.1", "period_end": "2026-09-30",
                     "published_on": published, "url": filing, "quote": "Operating margin 20.1%"},
                    {"metric": "revenue_growth_yoy_pct", "value_pct": "99", "period_end": "2026-09-30",
                     "published_on": published, "url": filing, "quote": "Operating margin 20.1%"},
                ],
            }),
            "executed_tools": [{"name": "browser.open", "search_results": {"results": [
                {"url": filing, "content": "L7: Operating margin 20.1%"},
                {"url": news, "content": "L4: Infosys updates outlook"},
            ]}}],
        },
    }]}
    result = parse_discovery(data, CUTOFF, 2)
    assert [item.title for item in result.news] == ["Infosys updates outlook"]
    assert [item.metric for item in result.fundamentals] == ["operating_margin_pct"]


def test_search_respects_provider_retry_after(monkeypatch):
    from types import SimpleNamespace

    from trading_assistant.llm.discovery import discover_sources

    post = Mock(return_value=SimpleNamespace(status_code=429, headers={"Retry-After": "90"}))
    monkeypatch.setattr("trading_assistant.llm.discovery.requests.post", post)

    first = discover_sources("quota-fixture", "NSE:INFY", "Infosys", CUTOFF, 2)
    second = discover_sources("quota-fixture", "NSE:AWL", "AWL", CUTOFF, 2)
    assert first.status == "rate_limited"
    assert first.retry_at is not None
    assert second == first
    post.assert_called_once()
