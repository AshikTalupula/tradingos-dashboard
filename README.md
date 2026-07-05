# TradingOS Dashboard

A read-only operations center for TradingOS, built with Streamlit. It visualizes
what the Market Scanner, Trade Advisor, Execution layer, and Position Monitor
have written to Supabase — it never writes back.

It is a **completely separate application** from the TradingOS engine
(scanner/advisor/execution/monitor, which lives in a separate private repo).
This repo has no dependency on that codebase — it only reads the Supabase
project both share.

## Security model

- **Never mutates data.** `services/supabase_client.py` is the only module
  that talks to Supabase, and every function in it ends in `.select(...)`.
  No `insert`, `update`, `upsert`, `delete`, or mutating RPC call exists
  anywhere in this codebase.
- **Never executes trades or triggers routines.** There is no trading MCP
  client, no scheduler, no webhook trigger — this app only reads and renders.
- **Key handling.** Streamlit apps run entirely server-side, so the Supabase
  key lives in `st.secrets` / environment variables and is never sent to the
  browser. For an additional, *database-enforced* guarantee (so an app-layer
  bug literally cannot write), see `supabase_readonly_policies.sql` — it adds
  SELECT-only RLS policies for the `anon` role so you can switch from the
  service key to the anon/publishable key. This is optional and not applied
  automatically; review and run it yourself in the Supabase SQL editor.

## Project layout

```
app.py                    # Home / Mission Control (entry point)
pages/                    # one file per page, Streamlit auto-builds nav
  1_Scanner.py
  2_Trade_Advisor.py
  3_Portfolio.py
  4_Open_Positions.py
  5_Trade_History.py
  6_Performance_Analytics.py
  7_AI_Insights.py
  8_System_Health.py
components/                # reusable UI: theme CSS, KPI cards, tables, badges
charts/                    # Plotly chart builders (equity, PnL, allocation)
services/                  # supabase_client.py — the only I/O boundary
utils/                     # pure calculations + formatting (no I/O)
config/                    # settings, constants, status color map
.streamlit/
  config.toml              # dark theme
  secrets.toml.example      # copy to secrets.toml, fill in, never commit
supabase_readonly_policies.sql   # optional RLS hardening (see above)
requirements.txt
```

## Local setup

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements.txt

copy .streamlit\secrets.toml.example .streamlit\secrets.toml
# edit .streamlit\secrets.toml with your SUPABASE_URL and SUPABASE_SERVICE_KEY
# (Supabase dashboard -> Project Settings -> API -> service_role key)

streamlit run app.py
```

Alternatively, for local dev only, you can skip `secrets.toml` and put
`SUPABASE_URL` / `SUPABASE_SERVICE_KEY` in a `.env` file at the repo root —
`app.py` loads it automatically via `python-dotenv` if present. `.env` is
gitignored; never commit real keys.

## Deploying to Streamlit Community Cloud

1. This repo is already pushed to GitHub as its own public repo (see below).
2. On [share.streamlit.io](https://share.streamlit.io), create a new app:
   - Repository: `AshikTalupula/tradingos-dashboard`
   - Branch: `main`
   - Main file path: `app.py`
3. In **Settings → Secrets**, paste the contents of
   `.streamlit/secrets.toml.example` with real values filled in.
4. Deploy. Streamlit Cloud installs `requirements.txt` automatically.

## Data model this app reads

| Table | Written by | Read for |
|---|---|---|
| `scan_runs`, `candidates`, `latest_scan_runs`, `latest_candidates` | Market Scanner | Scanner page, Home, AI Insights, System Health |
| `advisor_recommendations`, `advisor_runs` | Trade Advisor | Trade Advisor page, Home, AI Insights, Trade History |
| `executed_trades` | Execution | Open Positions, Trade History, Performance Analytics, Portfolio |
| `monitor_alerts`, `outcome_checks` | Position Monitor | Open Positions, AI Insights |
| `risk_settings` | Risk config (manual) | Portfolio, Home |
| `symbol_health`, `edgar_usage` | Scanner data-quality subsystem | System Health, Open Positions (current-price proxy) |

Notes on a couple of judgment calls, so they're not a surprise later:

- **"Current price" on Open Positions** comes from `symbol_health.last_price`
  — the most recent price the scanner observed for that symbol — not a live
  tick. The dashboard deliberately has no market-data API of its own; it only
  reads Supabase, per the design brief.
- **Funding paid** is read from `executed_trades.journal->funding_paid` when
  the Position Monitor has recorded it; there's no dedicated funding column
  today, so it shows `$0.00` until the Monitor starts writing that field.
- **Sector exposure** only recognizes the scanner's curated sector-ETF
  tickers (XLK, XLF, XLV, …); individual stocks bucket into "Other" until a
  stock→sector reference table exists somewhere in TradingOS.
- **Advisor/Monitor run durations** aren't tracked upstream yet, so those
  tiles on System Health say "not tracked yet" rather than guessing.
