# Render preview deployment

This repository can be deployed from GitHub to Render as a two-service Blueprint:
the Next.js dashboard and FastAPI API. The Blueprint is in [`render.yaml`](../render.yaml).

## Deploy from GitHub

1. Connect the repository to Render and create a Blueprint from `render.yaml`.
   Use the Singapore region for both services so they are near India and Render
   can connect them over the same regional network.
2. Provide `KITE_API_KEY`, `KITE_API_SECRET`, `GROQ_API_KEY`, and a strong,
   unique `APP_PASSWORD` when Render prompts for values. Keep the password and
   provider keys in Render's environment settings; never add them to Git.
3. Render generates `TRADING_BACKEND_TOKEN` for the API and passes it to the
   dashboard service. The dashboard connects to the API over Render's private
   regional network and sends the token only from server-side API routes; the
   FastAPI service rejects API calls without it.
4. After Render assigns the dashboard URL, register
   `https://<dashboard-host>/api/kite/callback` as the Kite Connect redirect
   URL. The dashboard is protected by a single-user HTTP Basic password; the
   browser prompts for username `research` and the `APP_PASSWORD` value.
5. Open the dashboard, connect Kite, then load market data and request an
   analysis. The backend health endpoint is public for Render health checks;
   all other `/api/v1/` routes require the server-to-server token.

The Blueprint follows the branch containing `render.yaml`. For deployment from
`main`, merge the feature branch and select `main` as the Blueprint's branch in
Render.

## Free plan limits

Render's free web services sleep after 15 minutes without requests, take about a
minute to wake, and have ephemeral filesystems. This app stores the Kite session
in `.secrets/kite-session.json`, so a sleep, restart, or redeploy drops that
session and requires connecting Kite again. The paper-trade JSON store is also
ephemeral. Render also pools 750 free instance hours per workspace each month;
the two services share that pool. These constraints make the free deployment
useful for previewing the UI and deployment flow, but unreliable for daily live
market analysis. A paid backend with persistent storage is the next step for
reliable intraday use.

This is a single-user staging gate, not a general user account system. Do not
share the preview password or use the service for broker order execution.

## References

- [Render deploys and Blueprints](https://render.com/docs/blueprint-spec)
- [Render free instance limits](https://render.com/docs/free)
- [Kite Connect authentication](https://kite.trade/docs/connect/v3/user/)
