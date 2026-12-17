-- Níveis de acesso, permissões por pessoa e registro de quem fez o quê.
-- Só acrescenta. Ninguém perde o que já fazia: "operator" vira "publisher" (Divulgação) e "manager" vira "owner" (Dono).
alter table public.sr_relay_users drop constraint if exists sr_relay_users_role_check;
update public.sr_relay_users set role = 'publisher' where role = 'operator';
-- "manager" era o nível mais alto, que também cuidava das contas: continua podendo tudo, agora como Dono.
update public.sr_relay_users set role = 'owner' where role = 'manager';
alter table public.sr_relay_users
    add constraint sr_relay_users_role_check check (role in ('operator', 'publisher', 'designer', 'manager', 'owner')),
    add column grants jsonb not null default '{}'::jsonb check (jsonb_typeof(grants) = 'object');
alter table public.sr_relay_stores add column require_account boolean not null default false;

create table public.sr_relay_log (
    id bigint generated always as identity primary key,
    store_id text not null references public.sr_relay_stores(id) on delete cascade,
    at timestamptz not null default now(),
    username text not null default '' check (char_length(username) <= 40),
    display_name text not null default '' check (char_length(display_name) <= 80),
    source text not null check (source in ('app', 'pc')),
    action text not null check (action ~ '^[a-z_]{2,30}$'),
    detail text not null default '' check (char_length(detail) <= 300)
);
create index sr_relay_log_recent on public.sr_relay_log (store_id, id desc);
alter table public.sr_relay_log enable row level security;
revoke all on public.sr_relay_log from public, anon, authenticated;
grant select, insert, delete on public.sr_relay_log to service_role;

-- O que cada nível pode. "grants" liga (true) ou desliga (false) um item para uma pessoa.
create function public.sr_relay_permissions(p_role text, p_grants jsonb) returns jsonb
language sql immutable set search_path = ''
as $$
    select jsonb_object_agg(key, case jsonb_typeof(p_grants->key) when 'boolean' then (p_grants->>key)::boolean else p_role = any(roles) end)
    from (values
        ('posters', array['operator', 'publisher', 'designer', 'manager', 'owner']),
        ('flyers_view', array['publisher', 'designer', 'manager', 'owner']),
        ('flyers_make', array['designer', 'manager', 'owner']),
        ('prices', array['manager', 'owner']),
        ('approve', array['manager', 'owner']),
        ('log', array['manager', 'owner']),
        ('users', array['owner'])
    ) as rules(key, roles);
$$;

create function public.sr_relay_note(p_store text, p_username text, p_name text, p_source text, p_action text, p_detail text)
returns void
language plpgsql security invoker set search_path = ''
as $$
begin
    insert into public.sr_relay_log (store_id, username, display_name, source, action, detail)
    values (p_store, left(coalesce(p_username, ''), 40), left(coalesce(p_name, ''), 80), p_source, p_action, left(coalesce(p_detail, ''), 300));
    -- Guarda seis meses; a limpeza roda de vez em quando, junto com uma anotação.
    if random() < 0.02 then
        delete from public.sr_relay_log where store_id = p_store and at < now() - interval '180 days';
    end if;
end;
$$;

-- Todo pedido de cartaz entra no registro com a conta que pediu.
create function public.sr_relay_note_order() returns trigger
language plpgsql security invoker set search_path = ''
as $$
begin
    perform public.sr_relay_note(new.store_id, new.selection->>'username', coalesce(new.form->>'requester', ''), 'app', 'poster_request',
        coalesce(new.form->>'name', 'Cartaz'));
    return new;
end;
$$;
create trigger sr_relay_order_noted after insert on public.sr_relay_orders
    for each row execute function public.sr_relay_note_order();

-- Quem está por trás de uma sessão do aplicativo; nulo se ela não vale mais.
create function public.sr_relay_session_user(p_store text, p_token_hash text) returns public.sr_relay_users
language sql stable security invoker set search_path = ''
as $$
    select u from public.sr_relay_user_sessions s
    join public.sr_relay_users u on u.store_id = s.store_id and u.username = s.username
    where s.store_id = p_store and s.token_hash = p_token_hash
        and (s.expires_at is null or s.expires_at > now()) and u.active;
$$;

create or replace function public.sr_relay_user_call(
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
    actor text := left(coalesce(p_body->>'actor', ''), 40);
    exists_already boolean;
begin
    select * into store from public.sr_relay_stores where id = p_store for update;
    if not found or p_hash is null then
        return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'Conexão inválida.'));
    end if;

    -- Entrar com usuário e PIN: pelo aplicativo (login) ou no próprio PC (desktop_login).
    if (p_op = 'login' and p_hash = store.android_hash)
        or (p_op = 'desktop_login' and p_hash = store.desktop_hash and p_instance is not null and (store.instance is null or store.instance = p_instance)) then
        name := p_body->>'username';
        password := p_body->>'password';
        token := p_body->>'token_hash';
        if p_op = 'login' and (token is null or token !~ '^[0-9a-f]{64}$') then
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
        if p_op = 'login' then
            insert into public.sr_relay_user_sessions(token_hash, store_id, username, expires_at)
            values (token, p_store, name, case when p_body->>'persistent' = 'true' then null else now() + interval '12 hours' end);
        end if;
        perform public.sr_relay_note(p_store, name, account.display_name, case when p_op = 'login' then 'app' else 'pc' end, 'login', '');
        return jsonb_build_object('status', 200, 'data', jsonb_build_object(
            'username', name, 'display_name', account.display_name, 'role', account.role,
            'permissions', public.sr_relay_permissions(account.role, account.grants),
            'expires_at', case when p_op = 'desktop_login' or p_body->>'persistent' = 'true' then null else now() + interval '12 hours' end
        ));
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
            return jsonb_build_object('status', 200, 'data', jsonb_build_object(
                'require_account', store.require_account,
                'users', coalesce((
                    select jsonb_agg(jsonb_build_object(
                        'username', u.username, 'display_name', u.display_name, 'role', u.role, 'active', u.active, 'grants', u.grants,
                        'permissions', public.sr_relay_permissions(u.role, u.grants),
                        'last_login', (select max(l.at) from public.sr_relay_log l where l.store_id = p_store and l.username = u.username and l.action = 'login')
                    ) order by u.username)
                    from public.sr_relay_users u where u.store_id = p_store
                ), '[]'::jsonb)));
        end if;
        if p_op = 'desktop_settings' then
            if jsonb_typeof(p_body->'require_account') is distinct from 'boolean' then
                return jsonb_build_object('status', 400, 'data', jsonb_build_object('error', 'Ajuste inválido.'));
            end if;
            update public.sr_relay_stores set require_account = (p_body->>'require_account')::boolean where id = p_store;
            perform public.sr_relay_note(p_store, actor, '', 'pc', 'settings',
                case when (p_body->>'require_account')::boolean then 'O aplicativo só aceita quem tem conta' else 'O aplicativo aceita pedidos sem conta' end);
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
        end if;
        if p_op = 'desktop_log' then
            perform public.sr_relay_note(p_store, e->>'username', e->>'display_name', 'pc', e->>'action', e->>'detail')
            from jsonb_array_elements(p_body->'events') as listed(e);
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
        end if;
        if p_op = 'desktop_log_list' then
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('log', public.sr_relay_log_page(p_store, (p_body->>'before')::bigint)));
        end if;
        name := p_body->>'username';
        if name is null or name !~ '^[a-z0-9._-]{3,40}$' then
            return jsonb_build_object('status', 400, 'data', jsonb_build_object('error', 'Usuário inválido.'));
        end if;
        select * into account from public.sr_relay_users where store_id = p_store and username = name;
        exists_already := found;
        if p_op in ('desktop_user_upsert', 'desktop_user_disable') and exists_already and account.role = 'owner' and account.active
            and (p_op = 'desktop_user_disable' or p_body->>'role' is distinct from 'owner')
            and not exists (select 1 from public.sr_relay_users where store_id = p_store and role = 'owner' and active and username <> name) then
            return jsonb_build_object('status', 409, 'data', jsonb_build_object('error', 'Deixe pelo menos um Dono. Crie ou escolha outro antes.'));
        end if;
        if p_op = 'desktop_user_upsert' then
            password := p_body->>'password';
            if (password is null and not exists_already) or (password is not null and password !~ '^[0-9]{4,72}$')
                or char_length(coalesce(p_body->>'display_name', '')) not between 1 and 80
                or coalesce(p_body->>'role', '') not in ('operator', 'publisher', 'designer', 'manager', 'owner')
                or jsonb_typeof(coalesce(p_body->'grants', '{}'::jsonb)) <> 'object' then
                return jsonb_build_object('status', 400, 'data', jsonb_build_object('error', 'Confira nome, perfil e PIN numérico de 4 a 72 dígitos.'));
            end if;
            -- Sem PIN novo, só muda nome, nível e permissões: quem está com o aplicativo aberto continua dentro.
            insert into public.sr_relay_users (store_id, username, display_name, password_hash, role, grants)
            values (p_store, name, p_body->>'display_name',
                case when password is null then account.password_hash else extensions.crypt(password, extensions.gen_salt('bf', 12)) end,
                p_body->>'role', coalesce(p_body->'grants', '{}'::jsonb))
            on conflict (store_id, username) do update set
                display_name = excluded.display_name,
                password_hash = excluded.password_hash,
                role = excluded.role,
                grants = excluded.grants,
                active = true,
                failed_attempts = 0,
                locked_until = null;
            if password is not null then
                delete from public.sr_relay_user_sessions where store_id = p_store and username = name;
            end if;
            perform public.sr_relay_note(p_store, actor, '', 'pc', case when exists_already then 'user_changed' else 'user_created' end,
                (p_body->>'display_name') || ' (' || (p_body->>'role') || ')' || case when exists_already and password is not null then ', PIN novo' else '' end);
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
        end if;
        if p_op = 'desktop_user_disable' then
            update public.sr_relay_users set active = false where store_id = p_store and username = name;
            delete from public.sr_relay_user_sessions where store_id = p_store and username = name;
            perform public.sr_relay_note(p_store, actor, '', 'pc', 'user_disabled', coalesce(account.display_name, name));
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
        end if;
    elsif p_hash = store.android_hash then
        if p_op = 'logout' then
            delete from public.sr_relay_user_sessions
            where store_id = p_store and token_hash = p_body->>'token_hash';
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
        elsif p_op = 'door' then  -- aplicativo antigo, sem conta
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('require_account', store.require_account));
        end if;
        account := public.sr_relay_session_user(p_store, p_body->>'token_hash');
        if account.username is null then
            return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'Sessão expirada. Entre novamente.'));
        end if;
        if p_op = 'session_check' then
            return jsonb_build_object('status', 200, 'data', jsonb_build_object(
                'username', account.username, 'display_name', account.display_name, 'role', account.role,
                'permissions', public.sr_relay_permissions(account.role, account.grants)
            ));
        elsif p_op = 'log' then
            if not (public.sr_relay_permissions(account.role, account.grants)->>'log')::boolean then
                return jsonb_build_object('status', 403, 'data', jsonb_build_object('error', 'Seu acesso não permite ver o registro.'));
            end if;
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('log', public.sr_relay_log_page(p_store, (p_body->>'before')::bigint)));
        end if;
    end if;
    return jsonb_build_object('status', 404, 'data', jsonb_build_object('error', 'Operação inválida.'));
end;
$$;

create function public.sr_relay_log_page(p_store text, p_before bigint) returns jsonb
language sql stable security invoker set search_path = ''
as $$
    select coalesce(jsonb_agg(jsonb_build_object('id', row.id, 'at', row.at, 'username', row.username,
        'display_name', coalesce(nullif(row.display_name, ''), u.display_name, row.username), 'source', row.source, 'action', row.action, 'detail', row.detail)
        order by row.id desc), '[]'::jsonb)
    from (select * from public.sr_relay_log where store_id = p_store and (p_before is null or id < p_before) order by id desc limit 100) as row
    left join public.sr_relay_users u on u.store_id = p_store and u.username = row.username;
$$;

revoke all on function public.sr_relay_permissions(text, jsonb) from public, anon, authenticated;
revoke all on function public.sr_relay_note(text, text, text, text, text, text) from public, anon, authenticated;
revoke all on function public.sr_relay_note_order() from public, anon, authenticated;
revoke all on function public.sr_relay_session_user(text, text) from public, anon, authenticated;
revoke all on function public.sr_relay_log_page(text, bigint) from public, anon, authenticated;
revoke all on function public.sr_relay_user_call(text, text, uuid, text, jsonb) from public, anon, authenticated;
grant execute on function public.sr_relay_permissions(text, jsonb) to service_role;
grant execute on function public.sr_relay_note(text, text, text, text, text, text) to service_role;
grant execute on function public.sr_relay_note_order() to service_role;
grant execute on function public.sr_relay_session_user(text, text) to service_role;
grant execute on function public.sr_relay_log_page(text, bigint) to service_role;
grant execute on function public.sr_relay_user_call(text, text, uuid, text, jsonb) to service_role;
