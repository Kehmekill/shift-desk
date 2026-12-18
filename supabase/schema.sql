-- Floor Call: team sign-in and sync
-- Run once in the Supabase SQL editor. Safe to run again (it drops and recreates the policies and functions).
-- Already set up from an older copy of this file? Run the files in supabase/migrations/ instead (oldest first).
-- This file includes everything in those migrations, so a fresh install ends up the same.
--
-- Privacy design:
--   venue_state  : the manager's full copy of the app (contacts, pay rates, notes). Managers only.
--   rota_public  : the published rota (first names, roles, shift times, days off). Everyone at the venue.
--   requests     : time off, swap/cover and availability requests. The person who made it, and managers.
--   members      : who can sign in to which venue, and as what. Managers see all; staff see only themselves.
-- Nobody can join a venue without a one-time invite code from a manager (20 characters, 10 wrong tries an hour at most).
-- Invite codes are never readable from the members table; make_invite() hands the code to the manager once.

create extension if not exists pgcrypto;

-- ---------- tables ----------
create table if not exists public.venues (
  id uuid primary key default gen_random_uuid(),
  name text not null default 'My venue',
  created_at timestamptz not null default now()
);

create table if not exists public.members (
  id uuid primary key default gen_random_uuid(),
  venue_id uuid not null references public.venues(id) on delete cascade,
  user_id uuid references auth.users(id) on delete set null,
  role text not null check (role in ('owner','manager','staff')),
  staff_key text,
  display_name text not null default '',
  invite_code text unique,
  invite_expires timestamptz,
  created_at timestamptz not null default now(),
  unique (venue_id, user_id)
);
create index if not exists members_user_idx on public.members(user_id);

create table if not exists public.venue_state (
  venue_id uuid primary key references public.venues(id) on delete cascade,
  data jsonb not null default '{}'::jsonb,
  version integer not null default 0,
  updated_at timestamptz not null default now(),
  updated_by uuid
);

create table if not exists public.rota_public (
  venue_id uuid not null references public.venues(id) on delete cascade,
  week date not null,
  data jsonb not null default '{}'::jsonb,
  published_at timestamptz not null default now(),
  primary key (venue_id, week)
);

create table if not exists public.requests (
  id uuid primary key default gen_random_uuid(),
  venue_id uuid not null references public.venues(id) on delete cascade,
  member_id uuid not null references public.members(id) on delete cascade,
  kind text not null check (kind in ('timeoff','swap','availability')),
  payload jsonb not null default '{}'::jsonb,
  status text not null default 'pending' check (status in ('pending','approved','declined','cancelled')),
  reply text constraint requests_reply_length check (reply is null or char_length(reply) <= 500),
  created_at timestamptz not null default now(),
  decided_at timestamptz,
  decided_by uuid,
  constraint requests_payload_object check (jsonb_typeof(payload) = 'object'),
  constraint requests_payload_size check (pg_column_size(payload) < 4000)
);
create index if not exists requests_venue_idx on public.requests(venue_id, status);

-- failed invite-code tries, for the 10-an-hour limit in claim_invite()
create table if not exists public.invite_attempts (
  user_id uuid not null,
  at timestamptz not null default now()
);
create index if not exists invite_attempts_idx on public.invite_attempts(user_id, at);

-- ---------- helper functions (run with owner rights so policies don't loop) ----------
create or replace function public.is_member(v uuid) returns boolean
language sql stable security definer set search_path = public, pg_temp as $$
  select exists(select 1 from members where venue_id = v and user_id = auth.uid());
$$;

create or replace function public.is_manager(v uuid) returns boolean
language sql stable security definer set search_path = public, pg_temp as $$
  select exists(select 1 from members where venue_id = v and user_id = auth.uid() and role in ('owner','manager'));
$$;

create or replace function public.is_owner(v uuid) returns boolean
language sql stable security definer set search_path = public, pg_temp as $$
  select exists(select 1 from members where venue_id = v and user_id = auth.uid() and role = 'owner');
$$;

-- Create a venue and become its owner. One venue per call; the caller must be signed in.
create or replace function public.create_venue(p_name text, p_display text) returns uuid
language plpgsql security definer set search_path = public, pg_temp as $$
declare v uuid;
begin
  if auth.uid() is null then raise exception 'not signed in'; end if;
  if exists(select 1 from members where user_id = auth.uid() and role = 'owner') then
    raise exception 'you already own a venue';
  end if;
  insert into venues(name) values (coalesce(nullif(trim(p_name),''),'My venue')) returning id into v;
  insert into members(venue_id, user_id, role, display_name) values (v, auth.uid(), 'owner', coalesce(p_display,''));
  insert into venue_state(venue_id) values (v);
  return v;
end $$;

-- A manager makes (or remakes) a one-time invite code for a member row. Valid for 14 days.
create or replace function public.make_invite(p_member uuid) returns text
language plpgsql security definer set search_path = public, extensions, pg_temp as $$
declare v uuid; r text; code text;
begin
  select venue_id, role into v, r from members where id = p_member;
  if v is null or not is_manager(v) then raise exception 'not allowed'; end if;
  if r = 'owner' then raise exception 'not allowed'; end if;
  if r = 'manager' and not is_owner(v) then raise exception 'only the owner can invite managers'; end if;
  code := upper(encode(gen_random_bytes(10), 'hex'));
  update members set invite_code = code, invite_expires = now() + interval '14 days', user_id = null where id = p_member;
  return code;
end $$;

-- Someone signed in uses an invite code to join a venue. Spaces and dashes in the code are ignored.
-- Returns the venue id, or null if the code is wrong or has run out (a null answer is logged as a failed try).
-- More than 10 failed tries in an hour: refused until the hour has passed.
create or replace function public.claim_invite(p_code text) returns uuid
language plpgsql security definer set search_path = public, pg_temp as $$
declare m members%rowtype; c text;
begin
  if auth.uid() is null then raise exception 'not signed in'; end if;
  if (select count(*) from invite_attempts where user_id = auth.uid() and at > now() - interval '1 hour') >= 10 then
    raise exception 'too many tries, wait an hour';
  end if;
  c := upper(regexp_replace(coalesce(p_code,''), '[^0-9A-Za-z]', '', 'g'));
  select * into m from members where invite_code = c and c <> '' and user_id is null and invite_expires > now() for update;
  if m.id is null then
    delete from invite_attempts where user_id = auth.uid() and at < now() - interval '1 day';
    insert into invite_attempts(user_id) values (auth.uid());
    return null;
  end if;
  if exists(select 1 from members where venue_id = m.venue_id and user_id = auth.uid()) then
    raise exception 'you are already in this venue';
  end if;
  update members set user_id = auth.uid(), invite_code = null, invite_expires = null where id = m.id;
  return m.venue_id;
end $$;

-- Save the manager copy only if nobody else saved since (version check). Returns the new version, or -1 on conflict.
create or replace function public.save_state(p_venue uuid, p_data jsonb, p_base integer) returns integer
language plpgsql security definer set search_path = public, pg_temp as $$
declare nv integer;
begin
  if not is_manager(p_venue) then raise exception 'not allowed'; end if;
  if pg_column_size(p_data) > 2 * 1024 * 1024 then raise exception 'the venue copy is too big to save (over 2 MB)'; end if;
  update venue_state set data = p_data, version = version + 1, updated_at = now(), updated_by = auth.uid()
    where venue_id = p_venue and version = p_base returning version into nv;
  return coalesce(nv, -1);
end $$;

-- Staff can only cancel (their reply/decision fields stay as they were); managers' decisions are stamped with who and when.
-- A request can never be moved to another venue or person.
create or replace function public.requests_guard() returns trigger
language plpgsql security definer set search_path = public, pg_temp as $$
begin
  if new.venue_id is distinct from old.venue_id or new.member_id is distinct from old.member_id
     or new.kind is distinct from old.kind or new.payload is distinct from old.payload or new.created_at is distinct from old.created_at then
    raise exception 'not allowed';
  end if;
  if is_manager(old.venue_id) then
    if new.status is distinct from old.status and new.status in ('approved','declined') then
      new.decided_by := auth.uid(); new.decided_at := now();
    end if;
  else
    new.reply := old.reply; new.decided_at := old.decided_at; new.decided_by := old.decided_by;
  end if;
  return new;
end $$;
drop trigger if exists requests_guard on public.requests;
create trigger requests_guard before update on public.requests for each row execute function public.requests_guard();

-- ---------- row level security ----------
alter table public.venues enable row level security;
alter table public.members enable row level security;
alter table public.venue_state enable row level security;
alter table public.rota_public enable row level security;
alter table public.requests enable row level security;
alter table public.invite_attempts enable row level security;   -- no policies: only claim_invite() touches it

drop policy if exists venues_read on public.venues;
create policy venues_read on public.venues for select using (is_member(id));
drop policy if exists venues_update on public.venues;
create policy venues_update on public.venues for update using (is_manager(id)) with check (is_manager(id));

drop policy if exists members_read on public.members;
create policy members_read on public.members for select using (user_id = auth.uid() or is_manager(venue_id));
drop policy if exists members_insert on public.members;
create policy members_insert on public.members for insert
  with check (is_manager(venue_id) and user_id is null and invite_code is null
              and (role = 'staff' or (role = 'manager' and is_owner(venue_id))));
drop policy if exists members_update on public.members;
create policy members_update on public.members for update
  using (is_manager(venue_id) and role <> 'owner' and (role = 'staff' or is_owner(venue_id)))
  with check (is_manager(venue_id) and role <> 'owner' and (role = 'staff' or is_owner(venue_id)));
drop policy if exists members_delete on public.members;
create policy members_delete on public.members for delete
  using (is_manager(venue_id) and role <> 'owner' and (role = 'staff' or is_owner(venue_id)));

drop policy if exists state_read on public.venue_state;
create policy state_read on public.venue_state for select using (is_manager(venue_id));

drop policy if exists rota_read on public.rota_public;
create policy rota_read on public.rota_public for select using (is_member(venue_id));
drop policy if exists rota_write on public.rota_public;
create policy rota_write on public.rota_public for all using (is_manager(venue_id)) with check (is_manager(venue_id));

drop policy if exists req_read on public.requests;
create policy req_read on public.requests for select
  using (is_manager(venue_id) or member_id in (select id from members where user_id = auth.uid()));
drop policy if exists req_insert on public.requests;
create policy req_insert on public.requests for insert
  with check (status = 'pending' and member_id in (select id from members where user_id = auth.uid() and venue_id = requests.venue_id));
drop policy if exists req_manage on public.requests;
create policy req_manage on public.requests for update
  using (is_manager(venue_id)) with check (is_manager(venue_id));
drop policy if exists req_cancel on public.requests;
create policy req_cancel on public.requests for update
  using (status = 'pending' and member_id in (select id from members where user_id = auth.uid()))
  with check (status = 'cancelled' and member_id in (select id from members where user_id = auth.uid()));

-- Staff can't read or write venue_state at all; managers write it only through save_state().
revoke all on public.venue_state from anon;
revoke all on public.venues, public.members, public.rota_public, public.requests, public.invite_attempts from anon;
revoke all on public.invite_attempts from authenticated;
revoke execute on function public.create_venue(text,text), public.make_invite(uuid), public.claim_invite(text), public.save_state(uuid,jsonb,integer) from anon, public;
grant execute on function public.create_venue(text,text), public.make_invite(uuid), public.claim_invite(text), public.save_state(uuid,jsonb,integer) to authenticated;
grant execute on function public.is_member(uuid), public.is_manager(uuid), public.is_owner(uuid) to authenticated;
revoke execute on function public.requests_guard() from anon, public, authenticated;
-- Table access for signed-in users. Row level security above still decides which rows each person can see or change.
-- (Needed on newer Supabase projects, which no longer grant API access to new tables automatically.)
grant usage on schema public to authenticated;
grant select, insert, update, delete on public.venues, public.rota_public to authenticated;
-- venue_state: read only (managers write it through save_state()).
revoke insert, update, delete on public.venue_state from authenticated;
grant select on public.venue_state to authenticated;
-- members: managers can add people and change name, staff link and role; nobody can read invite codes or set user_id.
revoke select, insert, update on public.members from authenticated;
grant select (id, venue_id, user_id, role, staff_key, display_name, invite_expires, created_at) on public.members to authenticated;
grant insert (venue_id, role, staff_key, display_name) on public.members to authenticated;
grant update (display_name, staff_key, role) on public.members to authenticated;
grant delete on public.members to authenticated;
-- requests: staff fill in venue, member, kind and payload; only the status/answer fields can change afterwards.
revoke insert, update on public.requests from authenticated;
grant select on public.requests to authenticated;
grant insert (venue_id, member_id, kind, payload) on public.requests to authenticated;
grant update (status, reply, decided_at, decided_by) on public.requests to authenticated;
revoke delete on public.requests from authenticated;   -- requests are cancelled, never deleted
-- nothing here needs TRUNCATE/REFERENCES/TRIGGER (TRUNCATE would skip row level security)
revoke truncate, references, trigger on public.venues, public.members, public.venue_state, public.rota_public, public.requests from anon, authenticated;
