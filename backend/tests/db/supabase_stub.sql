-- Lo mínimo de Supabase para aplicar supabase/migrations/ en un Postgres vacío (tests y CI):
-- los roles del Data API, auth.users y auth.uid(). En Supabase esto ya existe.
create role anon nologin;
create role authenticated nologin;
create role service_role nologin bypassrls;

create schema auth;
grant usage on schema auth to authenticated, service_role;
create table auth.users (id uuid primary key, raw_user_meta_data jsonb);
create function auth.uid() returns uuid language sql stable
  as $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
grant execute on function auth.uid() to authenticated;
grant usage on schema public to anon, authenticated, service_role;
