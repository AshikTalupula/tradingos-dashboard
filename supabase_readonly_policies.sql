-- OPTIONAL hardening step for the TradingOS Dashboard.
--
-- Today the dashboard connects with the service_role key (server-side only,
-- via Streamlit secrets — never shipped to the browser) and enforces
-- read-only behavior at the application layer: services/supabase_client.py
-- only ever calls `.select(...)`.
--
-- For a second, DATABASE-ENFORCED layer of protection (so a bug in the app
-- layer literally cannot write), run this once in the Supabase SQL editor,
-- then switch the dashboard to the anon/publishable key instead of the
-- service_role key. All tables already have RLS enabled with zero policies,
-- which means the anon key currently sees ZERO rows until this is applied.
--
-- This is additive and non-destructive: it only adds SELECT policies for the
-- `anon` role. It does not touch existing data, and does not grant anon any
-- write access (no INSERT/UPDATE/DELETE policy is created).

do $$
declare
  t text;
begin
  for t in
    select unnest(array[
      'scan_runs', 'candidates', 'advisor_recommendations', 'advisor_runs',
      'outcome_checks', 'risk_settings', 'executed_trades', 'monitor_alerts',
      'symbol_health', 'edgar_usage', 'outcome_tracking'
    ])
  loop
    execute format(
      'create policy if not exists %I on public.%I for select to anon using (true);',
      t || '_dashboard_read', t
    );
  end loop;
end $$;
