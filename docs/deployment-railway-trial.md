# Railway trial deployment for testing

Use this for a short, always-awake test deployment from GitHub. Railway's free
plan sleeps services; its trial keeps them running but includes only a one-time
$5 usage grant for up to 30 days. The services stop when the trial ends or its
credit is used. See [Railway trial limits](https://docs.railway.com/pricing/free-trial).

## Create two GitHub services

Create a Railway project from the GitHub repository and add two services from
the same repo. Connect each service to the `ft/deployment-testing` branch.

### API service

- Root directory: `/`
- Build command: `pip install .`
- Start command: `uvicorn trading_assistant.main:app --app-dir src --host 0.0.0.0 --port $PORT`
- Health check path: `/api/v1/health`
- Python version: `3.12`
- Attach a volume mounted at `/data`.

Set these API service variables in Railway. Keep every secret in the dashboard:

| Variable | Value |
| --- | --- |
| `KITE_API_KEY` | Kite Connect API key |
| `KITE_API_SECRET` | Kite Connect API secret |
| `KITE_SESSION_PATH` | `/data/kite-session.json` |
| `GROQ_API_KEY` | Groq key |
| `SIGNAL_MODEL_PROVIDER` | `groq` |
| `RESEARCH_SEND_NEWS` | `true` |
| `TRADING_BACKEND_TOKEN` | Generate a long random secret |

Generate a public Railway domain for the API service. The API rejects all
`/api/v1/` requests without the backend token, except its health check.

### Dashboard service

- Root directory: `/frontend`
- Build command: `npm ci && npm run build`
- Start command: `npm start`
- Generate a public Railway domain.

Set these dashboard service variables:

| Variable | Value |
| --- | --- |
| `TRADING_BACKEND_URL` | `https://<API-service-domain>` |
| `TRADING_BACKEND_TOKEN` | The same secret as on the API service |
| `APP_PASSWORD` | A strong, unique test password |

The dashboard uses HTTP Basic authentication with username `research` and the
`APP_PASSWORD` value. Share that password only with the single tester.

## Kite callback and first sign-in

After Railway assigns the dashboard domain, set the Kite Connect application's
redirect URL to `https://<dashboard-domain>/api/kite/callback`. Then open the
hosted dashboard and select **Connect Kite**. The hosted backend stores the
session on `/data/kite-session.json`; do not sign in on localhost for this test.
The Kite access token expires at 6:00 a.m. IST each day, so reconnect through the
hosted dashboard after it expires.

This is for a limited test only. The Railway trial can end early when its usage
credit is exhausted. Railway's Free plan sleeps after 5–10 minutes of outbound
inactivity, so it will reintroduce a wake delay after the trial. See [Railway
pricing plans](https://docs.railway.com/pricing/plans).
