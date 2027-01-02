-- Syncromove: live database on Supabase.
-- Applied automatically by the Supabase GitHub integration when this file reaches the production
-- branch (main). To apply by hand instead: Dashboard → SQL Editor → New query → paste → Run.
-- Safe to run again (everything is "if not exists" / "create or replace").
-- What it creates
--   sm_users            accounts (so sign-ups survive Streamlit restarts)
--   sm_visits           every check-in: user, place, coordinates, time, typed or live GPS
--   sm_location_events  every location a user enters for a prediction, with the top-3 result
--
-- Security
--   Row Level Security is ON with no policies, and the public (publishable/anon) key gets no
--   privileges: nobody can read or write these tables from a browser. Only the Streamlit server,
--   using your project's SECRET key (which runs as service_role), can read and write. No deletes.
--
-- Live updates
--   Both location tables are added to the supabase_realtime publication, so inserts stream live.

create table if not exists public.sm_users (
  username      text primary key,
  full_name     text not null,
  role          text not null check (role in ('admin', 'user')),
  password_hash text not null,
  created_at    timestamptz not null default now()
);

create table if not exists public.sm_visits (
  id          bigint generated always as identity primary key,
  username    text not null,
  location_id integer not null,
  location    text not null,
  lat         double precision not null,
  lng         double precision not null,
  arrival     timestamptz not null,
  source      text not null default 'checkin',
  created_at  timestamptz not null default now(),
  unique (username, arrival)
);
create index if not exists sm_visits_user_time on public.sm_visits (username, arrival desc);

create table if not exists public.sm_location_events (
  id             bigint generated always as identity primary key,
  created_at     timestamptz not null default now(),
  username       text not null,
  input          text not null,              -- 'typed' or 'live GPS'
  location_id    integer,
  location       text not null,              -- the Bangalore place the input matched
  lat            double precision,
  lng            double precision,
  gps_lat        double precision,           -- raw browser position (live GPS only)
  gps_lng        double precision,
  gps_accuracy_m double precision,
  snapped_km     double precision,           -- distance from the GPS point to the matched place
  pred_1 text, p_1 double precision,
  pred_2 text, p_2 double precision,
  pred_3 text, p_3 double precision
);
create index if not exists sm_events_time on public.sm_location_events (created_at desc);

alter table public.sm_users enable row level security;
alter table public.sm_visits enable row level security;
alter table public.sm_location_events enable row level security;

revoke all on public.sm_users, public.sm_visits, public.sm_location_events from anon, authenticated;
grant select, insert, update on public.sm_users, public.sm_visits, public.sm_location_events to service_role;

do $$
begin
  if not exists (select 1 from pg_publication_tables
                 where pubname = 'supabase_realtime' and schemaname = 'public' and tablename = 'sm_visits') then
    alter publication supabase_realtime add table public.sm_visits;
  end if;
  if not exists (select 1 from pg_publication_tables
                 where pubname = 'supabase_realtime' and schemaname = 'public' and tablename = 'sm_location_events') then
    alter publication supabase_realtime add table public.sm_location_events;
  end if;
end $$;

-- Handy view for watching locations arrive (newest first). Open it in Table Editor or query it:
--   select * from public.sm_live_locations limit 50;
create or replace view public.sm_live_locations with (security_invoker = true) as
  select created_at, username, input, location, gps_lat, gps_lng, gps_accuracy_m,
         pred_1, p_1, pred_2, p_2, pred_3, p_3
  from public.sm_location_events
  order by created_at desc;
revoke all on public.sm_live_locations from anon, authenticated;
grant select on public.sm_live_locations to service_role;
