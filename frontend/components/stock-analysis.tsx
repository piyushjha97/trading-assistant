"use client";

import { useState } from "react";
import { Sparkles } from "lucide-react";
import { marketDate, marketTime, type Exchange, type Horizon } from "../lib/market";

interface Report {
  as_of: string;
  last_bar: string | null;
  verdict: "BUY" | "SELL" | "WAIT" | null;
  explanation: string;
  evidence_ids: string[];
  headline_ratings: { source: { title: string; source: string; url: string }; score: number }[];
  news_sentiment: number | null;
  news_coverage: string;
  market_coverage: string;
  fundamentals_coverage: string;
  fundamentals: { metric: string; value_pct: string; period_end: string; url: string }[];
}

const coverage: Record<string, string> = {
  available: "Available", partial: "Limited", unavailable: "Unavailable", empty: "No items found",
  not_configured: "No feed connected", not_connected: "No feed connected",
  rate_limited: "Search quota reached", not_permitted: "Sharing disabled", not_loaded: "Not loaded",
};

const fundamentalLabels: Record<string, string> = {
  revenue_growth_yoy_pct: "Revenue growth (YoY)", operating_margin_pct: "Operating margin",
};

const verdictLabels = { BUY: "BUY · Bullish", SELL: "SELL · Bearish", WAIT: "WAIT · No clear signal" };

export function StockAnalysis({ exchange, symbol, horizon }: { exchange: Exchange; symbol: string; horizon: Horizon }) {
  const [report, setReport] = useState<Report | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function analyze() {
    setLoading(true);
    setReport(null);
    setError("");
    try {
      const response = await fetch("/api/research", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ exchange, symbol, horizon: horizon.toLowerCase() }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error ?? "Couldn’t load the analysis.");
      setReport(data);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Couldn’t load the analysis.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="panel rail-panel brief-panel" aria-busy={loading}>
      <div className="brief-icon"><Sparkles size={19} /></div>
      <h2>AI stock analysis</h2>
      <p>{exchange}:{symbol} · {horizon}</p>
      <button type="button" className="kite-connect paper-button" onClick={analyze} disabled={loading}>
        {loading ? "Analyzing…" : "Analyze stock"}
      </button>
      {error && <p role="alert">{error}</p>}
      {report && <div className="paper-signal-result" role="status">
        <strong>{report.verdict ? verdictLabels[report.verdict] : "Analysis unavailable"}</strong>
        <p>{report.explanation}</p>
        {report.last_bar && <p>Last completed bar started {marketDate(report.last_bar)}{horizon === "Intraday" ? ` at ${marketTime(report.last_bar)} IST` : ""}</p>}
        <p>Market context · {coverage[report.market_coverage]}</p>
        <p>News · {coverage[report.news_coverage]}</p>
        <p>Fundamentals · {coverage[report.fundamentals_coverage]}</p>
        {!!report.fundamentals?.length && <ul className="analysis-headlines">
          {report.fundamentals.map(({ metric, value_pct, period_end, url }) => (
            <li key={metric}>
              <a href={url} target="_blank" rel="noopener noreferrer">{fundamentalLabels[metric]} {value_pct}%</a>
              <p>Quarter ended {period_end}</p>
            </li>
          ))}
        </ul>}
        {report.news_sentiment !== null && <p>Headline sentiment {report.news_sentiment > 0 ? "+" : ""}{report.news_sentiment} on a −2 to +2 scale</p>}
        {!!report.headline_ratings.length && <ul className="analysis-headlines">
          {report.headline_ratings.map(({ source, score }) => (
            <li key={source.url}><a href={source.url} target="_blank" rel="noopener noreferrer">{source.title}</a>
              <p>{source.source} · {score > 0 ? "+" : ""}{score}</p></li>
          ))}
        </ul>}
      </div>}
    </section>
  );
}
