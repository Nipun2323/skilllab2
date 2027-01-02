-- Syncromove: a separate set of "tables" per user.
-- Each account gets two views, which Table Editor lists alongside the tables:
--   sm_user_<username>_visits      that user's check-ins (from sm_visits)
--   sm_user_<username>_locations   the locations that user entered, with the top 3 (from sm_location_events)
-- The data itself stays in the shared tables, so there is one place to write and one to query across users.
-- A trigger creates the pair whenever an account is added to sm_users; this file also creates them
-- for accounts that already exist. Safe to run again.
-- Requires 20270102000000_syncromove_live_locations.sql.

create or replace function public.sm_create_user_views(p_username text)
returns void
language plpgsql
security definer
set search_path = public
as $$
declare
  v_visits text := format('sm_user_%s_visits', p_username);
  v_locs   text := format('sm_user_%s_locations', p_username);
begin
  -- The app only allows usernames of 3-30 lowercase letters or digits; refuse anything else.
  if p_username !~ '^[a-z0-9]{3,30}$' then
    raise notice 'sm_create_user_views: skipped invalid username %', p_username;
    return;
  end if;

  execute format(
    'create or replace view public.%I with (security_invoker = true) as
       select id, arrival, location, location_id, lat, lng, source, created_at
       from public.sm_visits where username = %L order by arrival desc', v_visits, p_username);
  execute format(
    'create or replace view public.%I with (security_invoker = true) as
       select id, created_at, input, location, location_id, gps_lat, gps_lng, gps_accuracy_m, snapped_km,
              pred_1, p_1, pred_2, p_2, pred_3, p_3
       from public.sm_location_events where username = %L order by created_at desc', v_locs, p_username);

  -- Same lock-down as the base tables: nothing for the public key, read-only for the server.
  execute format('revoke all on public.%I, public.%I from anon, authenticated', v_visits, v_locs);
  execute format('grant select on public.%I, public.%I to service_role', v_visits, v_locs);
  execute format('comment on view public.%I is %L', v_visits, 'Check-ins of ' || p_username);
  execute format('comment on view public.%I is %L', v_locs, 'Locations entered by ' || p_username);
end;
$$;

revoke all on function public.sm_create_user_views(text) from public, anon, authenticated;

create or replace function public.sm_users_after_insert()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  perform public.sm_create_user_views(new.username);
  return new;
end;
$$;

revoke all on function public.sm_users_after_insert() from public, anon, authenticated;

drop trigger if exists sm_users_create_views on public.sm_users;
create trigger sm_users_create_views
  after insert on public.sm_users
  for each row execute function public.sm_users_after_insert();

-- Accounts that already exist.
do $$
declare r record;
begin
  for r in select username from public.sm_users loop
    perform public.sm_create_user_views(r.username);
  end loop;
end $$;
