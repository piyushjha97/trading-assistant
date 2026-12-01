# Direct AI stock analysis

Select a listing and horizon in the dashboard, then click **Analyze stock**. The model gives a research verdict of BUY, SELL, or WAIT. SELL expresses a bearish view. Paper-trade APIs and the local journal can be accessed independently.

The backend assembles one snapshot per request. Intraday uses completed 15-minute candles and swing uses completed daily candles. Kite supplies the stock, benchmark, and any configured sector evidence. The model receives indicators, the data cutoff, bar timing and coverage. A verdict requires valid references to supplied evidence. Numeric outputs from the model are limited to headline ratings, and the displayed stock verdict is a model judgment.

## News and numerical sentiment

The analysis service uses the existing Hypeless or Marketaux company-news adapter. This preserves source identity and timing and keeps retrieval replaceable. It does not dispatch arbitrary web searches. The headline feed may have partial coverage and currently focuses on the company. Broader sector and regulatory news need their own providers.

Once the selected feed's terms permit onward processing, set `RESEARCH_SEND_NEWS=true` in the backend's ignored `.env`. This allows the app to send up to five matched headlines, outlet names and publication times to the configured model. Python checks the returned IDs and integer scores from −2 to +2, calculates their arithmetic mean, and sends the mean and individual scores to the verdict call. With no qualifying headlines, the sentiment is unknown and the verdict uses one model call. With headlines, the analysis uses two calls. The score summarizes the supplied headlines and does not represent a calibrated price forecast.

## Fundamentals

The live company-financials feed is pending. The module accepts verified filing metrics from a local JSON file when configured. Set `RESEARCH_FUNDAMENTALS_FILE=.secrets/research-fundamentals.json` and keep the file out of Git. Key each record by exchange and symbol. The accepted fields are `published_at`, `period_end`, `source_url`, and one or both of `revenue_growth_yoy_pct` and `operating_margin_pct`. Dates are ISO timestamps with timezone offsets. Use documented, comparable values from official filings and verify permission for model processing. Records published after the analysis cutoff are excluded. The model is instructed to use these numbers modestly for intraday and give them more weight on swing when materially relevant.

The model configuration is shared with [the signal provider setup](PAPER-TRADING.md#choose-a-hosted-signal-model). With no configured model or valid response, the UI shows why an analysis was unavailable.
