-- Contract Connect: let each account save the jobs it tracks (status, follow-up date, bid, notes) and the companies it
-- follows, so they follow the user to every device. Until this runs, the pages keep them in the browser only.
-- Run once in Supabase: SQL Editor -> New query -> paste -> Run. Safe to run again. Applied to the live database 16 Dec 2026.
alter table public.profiles add column if not exists leads jsonb not null default '{}'::jsonb;
grant update (areas, trades, leads) on public.profiles to authenticated;
