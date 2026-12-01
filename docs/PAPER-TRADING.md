# Intraday signal evaluation and paper trades

The dashboard's **Evaluate & track** button evaluates the selected listing with the 15-minute strategy. `BUY` opens a simulated long when the entry triggers. `SELL` opens a simulated short when the entry triggers. `WAIT` records no paper position. This is a single-share simulation with a 15-basis-point round-trip cost assumption. The app sends no broker orders.

## Evaluation

The evaluator checks the latest completed stock bar, indicator warm-up, ATR, relative volume, the prior 20-bar range, the 20-period EMA and the current session's aligned Nifty 50 return. A mapped sector return can veto the signal when it disagrees. The initial strategy requires a breakout in the same direction as the benchmark. A missing sector mapping allows a benchmark-only decision. Official events, fundamentals, news and portfolio state are outside the baseline inputs.

Python calculates tick-aligned entry, entry limit, target and stop. The rule requires at least 1.5 units of estimated net reward per unit of estimated net risk at the least favorable entry in the band. A setup expires on a 15-minute boundary, at most 60 minutes after the setup bar started and by 15:15 IST. The strategy uses regular-session timing and received candle timestamps. A verified exchange calendar and special-session coverage remain future work.

The `SignalModel` interface receives candidate identity, direction and named numeric evidence after deterministic gates pass. The default `NoOpSignalModel` defers to the baseline. The optional hosted adapters can approve or abstain with references to the supplied evidence. A missing, invalid or abstaining assessment from a configured model yields `WAIT`. An accepted model response cannot set price levels.

## Choose a hosted signal model

Groq runs inference on its servers. To test its free tier, create an API key in the [Groq console](https://console.groq.com/keys). After confirming the market-data terms permit sending the derived metrics to the selected provider, set the following in the backend's ignored `.env` and restart it.

```dotenv
SIGNAL_MODEL_PROVIDER=groq
GROQ_API_KEY=
GROQ_SIGNAL_MODEL=openai/gpt-oss-20b
```

The model setting is optional. Pick a Groq model that supports strict structured output. Groq lists 30 requests per minute, 1,000 per day and separate token limits for the default model on its free tier. The backend calls Groq only for a qualifying setup, caps the output, shares identical in-flight calls within one process, and returns `WAIT` on a rate-limit response. It does not retry or switch to another provider automatically. Check the Groq console for the limits of your organization. [Groq limits](https://console.groq.com/docs/rate-limits) · [Structured outputs](https://console.groq.com/docs/structured-outputs) · [Data controls](https://console.groq.com/docs/your-data)

The evaluator depends on `SignalModel` and its assessment contract. Switch providers with `SIGNAL_MODEL_PROVIDER`, or add an implementation and wire it in `llm/providers.py`. Both hosted providers share the evidence projection and request handling. Choose `noop` to run the rules-only baseline, which is the default.

### Use OpenAI

ChatGPT and the API have separate billing. Eligible Pro and Business plans can claim API credits for a linked API organization. The app needs an API project key. [Billing overview](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform) · [Eligible API credits](https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions)

Confirm that sending the allowed derived evidence to OpenAI is permitted by the market-data agreement before enabling the adapter. Set the following in the backend's ignored `.env` and restart it.

```dotenv
SIGNAL_MODEL_PROVIDER=openai
OPENAI_API_KEY=
OPENAI_SIGNAL_MODEL=gpt-5.4-mini-2026-03-17
```

The model setting is optional. The adapter calls the GPT Responses API only when a setup passes the Python gates. It sends the opaque candidate ID, direction, and allowlisted indicator and benchmark or sector values. Requests use Structured Outputs, `store=false`, bounded timeouts, and no automatic retries. Equivalent concurrent calls share a response within one backend process. A model timeout, missing key, or API error produces `WAIT` with a reason. Set `SIGNAL_MODEL_PROVIDER=noop` for the rules-only baseline. [Model reference](https://developers.openai.com/api/docs/models/gpt-5.4-mini) · [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs) · [Data controls](https://developers.openai.com/api/docs/guides/your-data)

## Simulation

Open **Paper trades** and select **Check outcome** to replay eligible candles through the latest completed bar. Later refreshes catch up from the saved cursor. The tracker uses only candles that start after the signal. It skips entries that gap beyond the allowed price band and uses conservative fills when price order within the candle is ambiguous. An opening gap through a stop may fill worse than the stop. A completed position is booked at a target, stop or time exit without needing the model.

The journal records entry and exit bar timestamps, simulated prices, exit reason, gross and net P&L, and `WIN`, `LOSS` or `FLAT` based on net P&L. Unfilled or unresolved positions are recorded separately. Missing intraday bars can make an outcome unresolved. This implementation simulates each signal independently, so its history is not a portfolio or a return estimate. Outcome checks run on request and can be repeated without replaying already processed bars.

## Storage

The local POSIX store writes `.cache/paper-trades.json` with advisory locking and atomic replacement. The journal is ignored by Git. Each schema-versioned record pairs one immutable signal plan with the latest execution state. Decimal values serialize as strings and timestamps include offsets.

For a shared or hosted journal, use **MongoDB** with one document per signal. Use `plan.signal_id` as the unique document ID, BSON UTC dates and Decimal128 for numeric values. Index active status and expiry for refresh jobs and index exchange, symbol and signal time for history. Compare and update using a revision to keep concurrent refreshes from overwriting newer state. The adapter would implement the existing `PaperTradeStore` protocol. SQLite is the simpler migration if the app remains local and SQL analytics becomes the priority. [MongoDB data modeling](https://www.mongodb.com/docs/manual/data-modeling/) · [SQLite usage](https://www.sqlite.org/whentouse.html)

## Local endpoints

- `POST /api/v1/analyses` evaluates one exchange and symbol and registers an eligible setup once for its completed bar and policy.
- `GET /api/v1/paper-trades` returns the stored journal.
- `POST /api/v1/paper-trades/{signal_id}/refresh` checks an existing setup against completed Kite candles.
