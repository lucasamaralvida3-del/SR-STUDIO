create extension if not exists pgcrypto with schema extensions;

create table public.sr_relay_users (
    store_id text not null references public.sr_relay_stores(id) on delete cascade,
    username text not null check (username ~ '^[a-z0-9._-]{3,40}$'),
    display_name text not null check (char_length(display_name) between 1 and 80),
    password_hash text not null,
    role text not null check (role in ('manager', 'operator')),
    active boolean not null default true,
    failed_attempts integer not null default 0,
    locked_until timestamptz,
    created_at timestamptz not null default now(),
    primary key (store_id, username)
);

create table public.sr_relay_user_sessions (
    token_hash text primary key check (token_hash ~ '^[0-9a-f]{64}$'),
    store_id text not null,
    username text not null,
    expires_at timestamptz not null default now() + interval '12 hours',
    created_at timestamptz not null default now(),
    foreign key (store_id, username) references public.sr_relay_users(store_id, username) on delete cascade
);
create index sr_relay_user_sessions_owner on public.sr_relay_user_sessions(store_id, username);

alter table public.sr_relay_users enable row level security;
alter table public.sr_relay_user_sessions enable row level security;
revoke all on public.sr_relay_users, public.sr_relay_user_sessions from public, anon, authenticated;
grant select, insert, update, delete on public.sr_relay_users, public.sr_relay_user_sessions to service_role;

create function public.sr_relay_user_call(
    p_store text, p_hash text, p_instance uuid, p_op text, p_body jsonb
) returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
    store public.sr_relay_stores%rowtype;
    account public.sr_relay_users%rowtype;
    name text;
    password text;
    token text;
begin
    select * into store from public.sr_relay_stores where id = p_store for update;
    if not found or p_hash is null then
        return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'Conexão inválida.'));
    end if;

    if left(p_op, 8) = 'desktop_' then
        if p_hash <> store.desktop_hash or p_instance is null
            or (store.instance is not null and store.instance <> p_instance) then
            return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'PC não autorizado.'));
        end if;
        if store.instance is null then
            update public.sr_relay_stores set instance = p_instance where id = p_store;
        end if;
        if p_op = 'desktop_users' then
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('users', coalesce((
                select jsonb_agg(jsonb_build_object(
                    'username', username, 'display_name', display_name, 'role', role, 'active', active
                ) order by username)
                from public.sr_relay_users where store_id = p_store
            ), '[]'::jsonb)));
        end if;
        name := p_body->>'username';
        if name is null or name !~ '^[a-z0-9._-]{3,40}$' then
            return jsonb_build_object('status', 400, 'data', jsonb_build_object('error', 'Usuário inválido.'));
        end if;
        if p_op = 'desktop_user_upsert' then
            password := p_body->>'password';
            if password is null or char_length(password) < 12 or octet_length(password) > 72
                or char_length(coalesce(p_body->>'display_name', '')) not between 1 and 80
                or coalesce(p_body->>'role', '') not in ('manager', 'operator') then
                return jsonb_build_object('status', 400, 'data', jsonb_build_object('error', 'Confira nome, perfil e senha de ao menos 12 caracteres.'));
            end if;
            insert into public.sr_relay_users (store_id, username, display_name, password_hash, role)
            values (p_store, name, p_body->>'display_name', extensions.crypt(password, extensions.gen_salt('bf', 12)), p_body->>'role')
            on conflict (store_id, username) do update set
                display_name = excluded.display_name,
                password_hash = excluded.password_hash,
                role = excluded.role,
                active = true,
                failed_attempts = 0,
                locked_until = null;
            delete from public.sr_relay_user_sessions where store_id = p_store and username = name;
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
        end if;
        if p_op = 'desktop_user_disable' then
            update public.sr_relay_users set active = false where store_id = p_store and username = name;
            delete from public.sr_relay_user_sessions where store_id = p_store and username = name;
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
        end if;
    elsif p_op = 'login' and p_hash = store.android_hash then
        name := p_body->>'username';
        password := p_body->>'password';
        token := p_body->>'token_hash';
        if token is null or token !~ '^[0-9a-f]{64}$' then
            return jsonb_build_object('status', 400, 'data', jsonb_build_object('error', 'Sessão inválida.'));
        end if;
        select * into account from public.sr_relay_users
        where store_id = p_store and username = name for update;
        if not found or not account.active or account.locked_until > now()
            or password is null or extensions.crypt(password, account.password_hash) <> account.password_hash then
            if found and account.active then
                update public.sr_relay_users set
                    failed_attempts = case when failed_attempts >= 4 then 0 else failed_attempts + 1 end,
                    locked_until = case when failed_attempts >= 4 then now() + interval '15 minutes' else locked_until end
                where store_id = p_store and username = name;
            end if;
            return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'Usuário ou senha inválidos.'));
        end if;
        update public.sr_relay_users set failed_attempts = 0, locked_until = null
        where store_id = p_store and username = name;
        insert into public.sr_relay_user_sessions(token_hash, store_id, username)
        values (token, p_store, name);
        return jsonb_build_object('status', 200, 'data', jsonb_build_object(
            'username', name, 'display_name', account.display_name, 'role', account.role,
            'expires_at', now() + interval '12 hours'
        ));
    elsif p_op = 'session_check' and p_hash = store.android_hash then
        select u.* into account from public.sr_relay_user_sessions s
        join public.sr_relay_users u on u.store_id = s.store_id and u.username = s.username
        where s.store_id = p_store and s.token_hash = p_body->>'token_hash'
            and s.expires_at > now() and u.active;
        if found then
            return jsonb_build_object('status', 200, 'data', jsonb_build_object(
                'username', account.username, 'display_name', account.display_name, 'role', account.role
            ));
        end if;
        return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'Sessão expirada. Entre novamente.'));
    end if;
    return jsonb_build_object('status', 404, 'data', jsonb_build_object('error', 'Operação inválida.'));
end;
$$;

revoke all on function public.sr_relay_user_call(text,text,uuid,text,jsonb) from public, anon, authenticated;
grant execute on function public.sr_relay_user_call(text,text,uuid,text,jsonb) to service_role;
