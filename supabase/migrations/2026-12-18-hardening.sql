-- Floor Call: security hardening (18 December 2026)
-- Run once in the Supabase SQL editor on a project set up with the earlier schema.sql. Safe to run again.
-- A fresh install doesn't need this: schema.sql already includes all of it.
--
-- What it changes:
--   1. requests  : staff can only fill in venue, member, kind and payload; only managers can answer.
--                  Nobody can move a request to another venue. Payload must be a small JSON object; replies max 500 characters.
--   2. members   : managers can only change display name, staff link and role (not user_id or invite codes).
--                  Invite codes can no longer be read back from the table by anyone.
--   3. invites   : longer codes (20 characters), typed with or without spaces/dashes; 10 wrong codes an hour per login, then a wait.
--   4. functions : every security-definer function has a fixed search_path.
--   5. venue_state: signed-in users can only read it (writes go through save_state).
--   6. save_state: refuses copies over 2 MB.

create extension if not exists pgcrypto;

-- ---------- 1. requests ----------
revoke insert, update on public.requests from authenticated;
grant select on public.requests to authenticated;
grant insert (venue_id, member_id, kind, payload) on public.requests to authenticated;
grant update (status, reply, decided_at, decided_by) on public.requests to authenticated;
revoke delete on public.requests from authenticated;   -- requests are cancelled, never deleted
-- nothing here needs TRUNCATE/REFERENCES/TRIGGER (TRUNCATE would skip row level security)
revoke truncate, references, trigger on public.venues, public.members, public.venue_state, public.rota_public, public.requests from anon, authenticated;

alter table public.requests drop constraint if exists requests_payload_object;
alter table public.requests add constraint requests_payload_object check (jsonb_typeof(payload) = 'object');
alter table public.requests drop constraint if exists requests_payload_size;
alter table public.requests add constraint requests_payload_size check (pg_column_size(payload) < 4000);
alter table public.requests drop constraint if exists requests_reply_length;
alter table public.requests add constraint requests_reply_length check (reply is null or char_length(reply) <= 500);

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

drop policy if exists req_manage on public.requests;
create policy req_manage on public.requests for update
  using (is_manager(venue_id)) with check (is_manager(venue_id));

-- ---------- 2. members ----------
revoke insert, update on public.members from authenticated;
grant insert (venue_id, role, staff_key, display_name) on public.members to authenticated;
grant update (display_name, staff_key, role) on public.members to authenticated;
revoke select on public.members from authenticated;
grant select (id, venue_id, user_id, role, staff_key, display_name, invite_expires, created_at) on public.members to authenticated;

-- ---------- 3. invites ----------
create table if not exists public.invite_attempts (
  user_id uuid not null,
  at timestamptz not null default now()
);
create index if not exists invite_attempts_idx on public.invite_attempts(user_id, at);
alter table public.invite_attempts enable row level security;   -- no policies: only the functions below touch it
revoke all on public.invite_attempts from anon, authenticated;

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

-- ---------- 4. fixed search_path on every security-definer function ----------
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

-- ---------- 5 + 6. venue_state: read-only table access; save_state refuses copies over 2 MB ----------
revoke insert, update, delete on public.venue_state from authenticated;
grant select on public.venue_state to authenticated;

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

-- execute rights (unchanged, repeated so this file is complete on its own)
revoke execute on function public.create_venue(text,text), public.make_invite(uuid), public.claim_invite(text), public.save_state(uuid,jsonb,integer) from anon, public;
grant execute on function public.create_venue(text,text), public.make_invite(uuid), public.claim_invite(text), public.save_state(uuid,jsonb,integer) to authenticated;
revoke execute on function public.requests_guard() from anon, public, authenticated;
