# Direct AI stock analysis

Select a listing and horizon in the dashboard, then click **Analyze stock**. The model gives a research verdict of BUY, SELL, or WAIT. SELL expresses a bearish view. Paper-trade APIs and the local journal can be accessed independently.

The backend assembles one snapshot per request. Intraday uses completed 15-minute candles and swing uses completed daily candles. Kite supplies the stock, benchmark, and any configured sector evidence. The model receives indicators, the data cutoff, bar timing and coverage. A verdict requires valid references to supplied evidence. Numeric outputs from the model are limited to headline ratings, and the displayed stock verdict is a model judgment.

## News and numerical sentiment

The Groq-backed analysis opens a hosted browser search for recent company, sector, or market news and the latest quarterly filing. The search call sends the listing, company name, and date bounds. It has read-only browser access. It runs separately from the structured verdict because Groq browser search and strict structured output cannot run in the same request. [Groq browser search](https://console.groq.com/docs/tool-use/built-in-tools/browser-search)

The backend cross-checks proposed links and supporting passages against actual opened-page tool results and restricts accepted publishers and filing domains. News dates have day-level precision. Search coverage is partial and source attribution is shown in the dashboard. When search supplies no usable news, the existing Hypeless or Marketaux feed can supplement the analysis if `RESEARCH_SEND_NEWS=true` is enabled for that feed.

Python validates up to five headline ratings from −2 to +2 and computes their mean for the verdict call. With search and headline scoring, the request can use three model calls. Missing headlines leave sentiment unknown.

## Fundamentals

Groq searches for official consolidated results and extracts year-on-year revenue growth and operating margin when it finds supporting passages. The backend checks that the filing link was opened, the cited passage appeared there, the extracted number appears in the passage, and both metrics refer to the latest discovered quarter. When evidence is absent or fails validation, the analysis displays fundamentals as unavailable. The verdict prompt weighs fundamentals more for swing than for intraday.

Set `GROQ_RESEARCH_SEARCH_MODEL` to choose the browser-search model independently of `GROQ_SIGNAL_MODEL`. Groq applies per-model token and request limits.

The model configuration is shared with [the signal provider setup](PAPER-TRADING.md#choose-a-hosted-signal-model). With no configured model or valid response, the UI shows why an analysis was unavailable.

## Entry, exit and stop-loss

A BUY or SELL includes a conditional entry trigger, worst accepted entry, target exit, stop-loss, estimated net reward/risk, and a validity deadline. Python uses the latest completed candle's high or low, ATR, and the exchange tick size to calculate the levels, then checks the price ordering and after-cost reward/risk. A stale intraday candle or missing/invalid level turns a directional model view into WAIT and shows the reason. Swing levels are valid for at most 24 hours from analysis and should be recalculated against a new snapshot.

Groq's browser search can hit token limits before request limits. Recent accepted discoveries are reused for ten minutes per listing and horizon within one backend process. After a rate-limit response, the backend pauses new searches for the affected model and displays Groq's retry time when available. The verdict can still use the available Kite evidence. [Groq rate limits](https://console.groq.com/docs/rate-limits)
