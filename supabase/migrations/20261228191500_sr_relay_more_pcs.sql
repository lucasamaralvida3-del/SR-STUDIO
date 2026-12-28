-- Mais de um PC na mesma loja. O principal (sr_relay_stores.instance) continua sendo o único que recebe os pedidos do celular,
-- publica o catálogo e faz os encartes pedidos; os outros entram com as contas da loja e mandam encartes para o aplicativo.
-- Só acrescenta: contas, senhas, sessões e pedidos ficam como estão, e o PC de agora continua sendo o principal.
create table public.sr_relay_pcs (
    store_id text not null references public.sr_relay_stores(id) on delete cascade,
    instance uuid not null,
    name text not null default '' check (char_length(name) <= 60),
    added_by text not null default '' check (char_length(added_by) <= 80),
    added_at timestamptz not null default now(),
    seen_at timestamptz,
    primary key (store_id, instance)
);
alter table public.sr_relay_pcs enable row level security;
revoke all on table public.sr_relay_pcs from public, anon, authenticated;
grant select, insert, update, delete on public.sr_relay_pcs to service_role;
insert into public.sr_relay_pcs (store_id, instance) select id, instance from public.sr_relay_stores where instance is not null;

-- O principal também fica na lista, com nome e última entrada.
create function public.sr_relay_list_main_pc() returns trigger
language plpgsql security invoker set search_path = ''
as $$
begin
    if new.instance is not null then
        insert into public.sr_relay_pcs (store_id, instance) values (new.id, new.instance) on conflict do nothing;
    end if;
    return null;
end;
$$;
revoke all on function public.sr_relay_list_main_pc() from public, anon, authenticated;
grant execute on function public.sr_relay_list_main_pc() to service_role;
create trigger sr_relay_main_pc after insert or update of instance on public.sr_relay_stores
    for each row execute function public.sr_relay_list_main_pc();

-- Ligado quando o principal muda: o código dos celulares fica valendo até alguém pedir outro.
alter table public.sr_relay_stores add column keep_android boolean not null default false;

create function public.sr_relay_pc_known(p_store public.sr_relay_stores, p_instance uuid) returns boolean
language sql stable security invoker set search_path = ''
as $$
    select p_instance is not null and (p_store.instance is null or p_store.instance = p_instance
        or exists (select 1 from public.sr_relay_pcs where store_id = p_store.id and instance = p_instance));
$$;
revoke all on function public.sr_relay_pc_known(public.sr_relay_stores, uuid) from public, anon, authenticated;
grant execute on function public.sr_relay_pc_known(public.sr_relay_stores, uuid) to service_role;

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
        or (p_op = 'desktop_login' and p_hash = store.desktop_hash and p_instance is not null) then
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
        if p_op = 'desktop_login' then
            token := left(coalesce(p_body->>'pc', ''), 60);
            if store.instance is null then  -- loja nova: o primeiro PC que entra é o principal
                update public.sr_relay_stores set instance = p_instance where id = p_store;
            end if;
            if not public.sr_relay_pc_known(store, p_instance) then
                -- PC novo: a senha certa de um Dono é o que autoriza. Os outros entram depois.
                if account.role <> 'owner' then
                    return jsonb_build_object('status', 403, 'data', jsonb_build_object('error',
                        'Este PC ainda não foi autorizado. Entre uma vez com a conta de um Dono; depois a sua conta funciona aqui.'));
                elsif (select count(*) from public.sr_relay_pcs where store_id = p_store) >= 20 then
                    return jsonb_build_object('status', 409, 'data', jsonb_build_object('error',
                        'A loja já tem 20 PCs autorizados. Remova um que não é mais usado em Contas e acesso.'));
                end if;
                insert into public.sr_relay_pcs (store_id, instance, name, added_by) values (p_store, p_instance, token, account.display_name);
                perform public.sr_relay_note(p_store, name, account.display_name, 'pc', 'pc_added', token);
            end if;
            insert into public.sr_relay_pcs as pc (store_id, instance, name, seen_at) values (p_store, p_instance, token, now())
            on conflict (store_id, instance) do update set seen_at = now(), name = case when token = '' then pc.name else token end;
        end if;
        if p_op = 'login' then
            insert into public.sr_relay_user_sessions(token_hash, store_id, username, expires_at)
            values (token, p_store, name, case when p_body->>'persistent' = 'true' then null else now() + interval '12 hours' end);
        end if;
        perform public.sr_relay_note(p_store, name, account.display_name, case when p_op = 'login' then 'app' else 'pc' end, 'login', '');
        return jsonb_build_object('status', 200, 'data', jsonb_build_object(
            'username', name, 'display_name', account.display_name, 'role', account.role,
            'permissions', public.sr_relay_permissions(account.role, account.grants),
            'given_pin', account.given_pin,
            'expires_at', case when p_op = 'desktop_login' or p_body->>'persistent' = 'true' then null else now() + interval '12 hours' end
        ));
    end if;

    if left(p_op, 8) = 'desktop_' then
        if p_hash <> store.desktop_hash then
            return jsonb_build_object('status', 401, 'data', jsonb_build_object('reason', 'store_code', 'error',
                case when p_hash = store.android_hash then 'Este é o código do celular. Para ligar um PC, use o código que aparece no PC principal, em Contas e acesso.'
                else 'O código da loja colado neste PC não confere. Copie de novo no PC principal, em Contas e acesso.' end));
        end if;
        if not public.sr_relay_pc_known(store, p_instance) then
            return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'PC não autorizado.'));
        end if;
        if store.instance is null then
            update public.sr_relay_stores set instance = p_instance where id = p_store;
        end if;
        if p_op = 'desktop_users' then
            return jsonb_build_object('status', 200, 'data', jsonb_build_object(
                'require_account', store.require_account,
                'pcs', (select coalesce(jsonb_agg(jsonb_build_object('instance', pc.instance, 'name', pc.name, 'added_by', pc.added_by,
                    'added_at', pc.added_at, 'seen_at', pc.seen_at, 'main', pc.instance = store.instance, 'mine', pc.instance = p_instance)
                    order by pc.instance = store.instance desc, pc.added_at), '[]'::jsonb) from public.sr_relay_pcs pc where pc.store_id = p_store),
                'users', coalesce((
                    select jsonb_agg(jsonb_build_object(
                        'username', u.username, 'display_name', u.display_name, 'role', u.role, 'active', u.active, 'grants', u.grants,
                        'permissions', public.sr_relay_permissions(u.role, u.grants), 'given_pin', u.given_pin,
                        'last_login', (select max(l.at) from public.sr_relay_log l where l.store_id = p_store and l.username = u.username and l.action = 'login')
                    ) order by u.username)
                    from public.sr_relay_users u where u.store_id = p_store
                ), '[]'::jsonb)));
        end if;
        -- A própria pessoa troca a senha (ou decide ficar com a que recebeu). Exige a senha de agora.
        if p_op = 'desktop_pin' then
            name := p_body->>'username';
            password := p_body->>'password';
            select * into account from public.sr_relay_users where store_id = p_store and username = name for update;
            if not found or not account.active or account.locked_until > now()
                or password is null or extensions.crypt(password, account.password_hash) <> account.password_hash then
                if found and account.active then
                    update public.sr_relay_users set
                        failed_attempts = case when failed_attempts >= 4 then 0 else failed_attempts + 1 end,
                        locked_until = case when failed_attempts >= 4 then now() + interval '15 minutes' else locked_until end
                    where store_id = p_store and username = name;
                end if;
                return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'A senha atual não confere.'));
            end if;
            if p_body->>'keep' = 'true' then
                update public.sr_relay_users set given_pin = false, failed_attempts = 0, locked_until = null
                where store_id = p_store and username = name;
                return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
            end if;
            token := p_body->>'new_password';
            if token is null or token !~ '^[0-9]{4,72}$' then
                return jsonb_build_object('status', 400, 'data', jsonb_build_object('error', 'A senha nova precisa ter de 4 a 72 números.'));
            elsif token = password then
                return jsonb_build_object('status', 400, 'data', jsonb_build_object('error', 'Escolha uma senha diferente da atual.'));
            end if;
            update public.sr_relay_users set password_hash = extensions.crypt(token, extensions.gen_salt('bf', 12)),
                given_pin = false, failed_attempts = 0, locked_until = null
            where store_id = p_store and username = name;
            -- Quem sabia a senha antiga sai do aplicativo; a pessoa entra de novo com a dela.
            delete from public.sr_relay_user_sessions where store_id = p_store and username = name;
            perform public.sr_relay_note(p_store, name, account.display_name, 'pc', 'pin_changed', '');
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
        end if;
        if p_op in ('desktop_pc_remove', 'desktop_pc_main') then
            -- Exige a senha de um Dono, mesmo com o programa já aberto na conta de outra pessoa.
            name := p_body->>'username';
            password := p_body->>'password';
            select * into account from public.sr_relay_users where store_id = p_store and username = name for update;
            if not found or not account.active or account.role <> 'owner' or account.locked_until > now()
                or password is null or extensions.crypt(password, account.password_hash) <> account.password_hash then
                if found and account.active then
                    update public.sr_relay_users set
                        failed_attempts = case when failed_attempts >= 4 then 0 else failed_attempts + 1 end,
                        locked_until = case when failed_attempts >= 4 then now() + interval '15 minutes' else locked_until end
                    where store_id = p_store and username = name;
                end if;
                return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'Confira a senha. Só um Dono muda os PCs da loja.'));
            end if;
            update public.sr_relay_users set failed_attempts = 0, locked_until = null where store_id = p_store and username = name;
            select pc.name into token from public.sr_relay_pcs pc where pc.store_id = p_store and pc.instance = (p_body->>'instance')::uuid;
            if not found then
                return jsonb_build_object('status', 404, 'data', jsonb_build_object('error', 'Este PC não está mais na lista.'));
            elsif store.instance = (p_body->>'instance')::uuid then
                if p_op = 'desktop_pc_main' then
                    return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
                end if;
                return jsonb_build_object('status', 409, 'data', jsonb_build_object('error', 'Este é o PC principal. Escolha outro como principal antes de remover.'));
            end if;
            if p_op = 'desktop_pc_remove' then
                delete from public.sr_relay_pcs where store_id = p_store and instance = (p_body->>'instance')::uuid;
            else
                -- Os celulares continuam com o código de antes: o PC novo só troca se alguém pedir.
                update public.sr_relay_stores set instance = (p_body->>'instance')::uuid, keep_android = android_hash is not null where id = p_store;
            end if;
            perform public.sr_relay_note(p_store, name, account.display_name, 'pc', case when p_op = 'desktop_pc_main' then 'pc_main' else 'pc_removed' end, token);
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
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
            insert into public.sr_relay_users (store_id, username, display_name, password_hash, role, grants, given_pin)
            values (p_store, name, p_body->>'display_name',
                case when password is null then account.password_hash else extensions.crypt(password, extensions.gen_salt('bf', 12)) end,
                p_body->>'role', coalesce(p_body->'grants', '{}'::jsonb),
                case when password is null then coalesce(account.given_pin, true) else actor <> name end)
            on conflict (store_id, username) do update set
                display_name = excluded.display_name,
                password_hash = excluded.password_hash,
                role = excluded.role,
                grants = excluded.grants,
                given_pin = excluded.given_pin,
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

create or replace function public.sr_relay_flyer_call(
    p_store text, p_hash text, p_instance uuid, p_op text, p_body jsonb
) returns jsonb
language plpgsql security invoker set search_path = ''
as $$
declare
    store public.sr_relay_stores%rowtype;
    flyer public.sr_relay_flyers%rowtype;
    flyer_id uuid;
    removed jsonb := '[]'::jsonb;
begin
    select * into store from public.sr_relay_stores where id = p_store for update;
    if not found or p_hash is null or p_hash is distinct from
        (case when left(p_op, 8) = 'desktop_' then store.desktop_hash else store.android_hash end) then
        return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'Conexão HTTPS inválida ou expirada.'));
    end if;

    if p_op = 'flyers' then
        return jsonb_build_object('status', 200, 'data', jsonb_build_object('flyers', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', recent.id, 'title', recent.title, 'created_at', recent.created_at, 'pages', recent.pages,
                'paths', public.sr_relay_flyer_paths(p_store, recent.id, recent.pages)
            ) order by recent.created_at desc)
            from (select * from public.sr_relay_flyers
                  where store_id = p_store and ready and status = 'approved' and created_at > now() - interval '15 days'
                  order by created_at desc limit 20) as recent
        ), '[]'::jsonb)));
    end if;

    if not public.sr_relay_pc_known(store, p_instance) then
        return jsonb_build_object('status', 409, 'data', jsonb_build_object('error', 'Este PC não está autorizado na loja. Feche o SR Studio e entre com a conta de um Dono.'));
    end if;
    flyer_id := (p_body->>'id')::uuid;
    if flyer_id is null then
        return jsonb_build_object('status', 400, 'data', jsonb_build_object('error', 'Encarte inválido.'));
    end if;
    select * into flyer from public.sr_relay_flyers where store_id = p_store and id = flyer_id;

    if p_op = 'desktop_flyer_create' then
        if found and flyer.pages is distinct from p_body->'pages' then
            return jsonb_build_object('status', 409, 'data', jsonb_build_object('error', 'Este encarte já foi enviado com outras páginas.'));
        end if;
        -- Abre espaço: envios que pararam no meio, mais de 15 dias ou além dos 20 últimos.
        with old as (
            delete from public.sr_relay_flyers as gone
            where gone.store_id = p_store and gone.id <> flyer_id and (
                gone.created_at < now() - interval '15 days'
                or (not gone.ready and gone.created_at < now() - interval '1 day')
                or gone.id in (select id from public.sr_relay_flyers where store_id = p_store and id <> flyer_id
                               order by created_at desc offset 19))
            returning public.sr_relay_flyer_paths(p_store, gone.id, gone.pages) as paths
        )
        select coalesce(jsonb_agg(path), '[]'::jsonb) into removed
        from old, jsonb_array_elements_text(old.paths) as each_path(path);
        insert into public.sr_relay_flyers (store_id, id, title, pages, status, author, author_name)
        values (p_store, flyer_id, p_body->>'title', p_body->'pages', coalesce(p_body->>'status', 'approved'),
            coalesce(p_body->>'author', ''), coalesce(p_body->>'author_name', ''))
        on conflict (store_id, id) do nothing;
        return jsonb_build_object('status', 200, 'data', jsonb_build_object('id', flyer_id, 'removed', removed,
            'paths', public.sr_relay_flyer_paths(p_store, flyer_id, p_body->'pages')));
    end if;

    if not found then
        return jsonb_build_object('status', 404, 'data', jsonb_build_object('error', 'Encarte não encontrado.'));
    end if;
    if p_op = 'desktop_flyer_paths' then
        null;
    elsif p_op = 'desktop_flyer_ready' then
        update public.sr_relay_flyers set ready = true where store_id = p_store and id = flyer_id;
    elsif p_op = 'desktop_flyer_delete' then
        delete from public.sr_relay_flyers where store_id = p_store and id = flyer_id;
    else
        return jsonb_build_object('status', 404, 'data', jsonb_build_object('error', 'Operação inválida.'));
    end if;
    return jsonb_build_object('status', 200, 'data', jsonb_build_object('id', flyer_id, 'pages', flyer.pages,
        'paths', public.sr_relay_flyer_paths(p_store, flyer_id, flyer.pages)));
end;
$$;

create or replace function public.sr_relay_call(p_store text, p_hash text, p_instance uuid, p_op text, p_body jsonb)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
    store public.sr_relay_stores%rowtype;
    existing public.sr_relay_orders%rowtype;
    today text;
    request_id uuid;
    order_form jsonb;
    matches jsonb;
    kind text;
    group_count integer;
    campaign text;
    eligible jsonb;
begin
    select * into store from public.sr_relay_stores where id = p_store for update;
    if p_hash is null or not found
        or (case when left(p_op, 8) = 'desktop_' then store.desktop_hash else store.android_hash end)
            is distinct from p_hash then
        return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'Conexão HTTPS inválida ou expirada.'));
    end if;

    if left(p_op, 8) = 'desktop_' then
        if p_instance is null then
            return jsonb_build_object('status', 400, 'data', jsonb_build_object('error', 'Identificador do PC inválido.'));
        end if;
        if store.instance is not null and store.instance <> p_instance then
            return jsonb_build_object('status', 409, 'data', jsonb_build_object('error', 'Esta conexão já está associada a outro PC.'));
        end if;
        if store.instance is null then
            update public.sr_relay_stores set instance = p_instance where id = p_store;
        end if;

        case p_op
            when 'desktop_pair' then
                if p_body->>'android_hash' is null or p_body->>'android_hash' = store.desktop_hash then
                    return jsonb_build_object('status', 400, 'data', jsonb_build_object('error', 'Use um código separado para o Android.'));
                end if;
                if store.keep_android and p_body->>'renew' is distinct from 'true' and p_body->>'android_hash' is distinct from store.android_hash then
                    return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok', 'kept', true));
                end if;
                update public.sr_relay_stores set android_hash = p_body->>'android_hash', keep_android = false where id = p_store;
            when 'desktop_sync' then
                if p_body ? 'catalog' then
                    update public.sr_relay_stores set catalog = p_body->'catalog' where id = p_store;
                end if;
                return jsonb_build_object('status', 200, 'data', jsonb_build_object(
                    'requests', coalesce((
                        select jsonb_agg(jsonb_build_object('id', id, 'form', form, 'created_at', created_at)
                                         order by created_at, id)
                        from (
                            select id, form, created_at,
                                   sum(octet_length(form::text)) over (order by created_at, id) as bytes,
                                   row_number() over (order by created_at, id) as position
                            from public.sr_relay_orders
                            where store_id = p_store and not delivered
                            order by created_at, id
                            limit 50
                        ) pending
                        where bytes <= 6291456 or position = 1
                    ), '[]'::jsonb)
                ));
            when 'desktop_ack' then
                update public.sr_relay_orders set delivered = true
                where store_id = p_store and not delivered and id in (
                    select id::uuid from jsonb_array_elements_text(p_body->'ids') as a(id)
                );
            else
                return jsonb_build_object('status', 404, 'data', jsonb_build_object('error', 'Endereço inválido.'));
        end case;
        return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
    end if;

    today := to_char(now() at time zone store.timezone, 'YYYY-MM-DD');
    if p_op = 'catalog_wholesale' then
        return jsonb_build_object('status', 200, 'data', jsonb_build_object('items', coalesce((
            select jsonb_agg(item->'public' order by seq)
            from jsonb_array_elements(store.catalog) with ordinality as rows(item, seq)
            where item->>'kind' = 'wholesale'
        ), '[]'::jsonb)));
    end if;

    select coalesce(jsonb_agg(item order by seq), '[]'::jsonb) into eligible
    from jsonb_array_elements(store.catalog) with ordinality as rows(item, seq)
    where item->>'kind' = 'wholesale'
        or (item->>'kind' = 'promotion' and today between item->'bounds'->>0 and item->'bounds'->>1);

    if p_op = 'catalog_promotions' then
        return jsonb_build_object('status', 200, 'data', jsonb_build_object('campaigns', coalesce((
            select jsonb_agg(jsonb_build_object('id', group_id, 'name', name, 'validity', validity, 'items', items)
                             order by first_seq)
            from (
                select item->>'group' as group_id, item->>'title' as name,
                       to_char((item->'bounds'->>0)::date, 'DD/MM/YYYY') || ' a ' ||
                       to_char((item->'bounds'->>1)::date, 'DD/MM/YYYY') as validity,
                       min(seq) as first_seq, jsonb_agg(item->'public' order by seq) as items
                from jsonb_array_elements(eligible) with ordinality as rows(item, seq)
                where item->>'kind' = 'promotion'
                group by item->>'group', item->>'title', item->'bounds'
            ) campaigns
        ), '[]'::jsonb)));
    end if;

    if p_op <> 'submit' then
        return jsonb_build_object('status', 404, 'data', jsonb_build_object('error', 'Endereço inválido.'));
    end if;
    request_id := (p_body->>'id')::uuid;
    select * into existing from public.sr_relay_orders where store_id = p_store and id = request_id;
    if found then
        if existing.selection is distinct from p_body then
            return jsonb_build_object('status', 409, 'data', jsonb_build_object('error', 'O protocolo já existe com dados diferentes.'));
        end if;
        return jsonb_build_object('status', 200, 'data', jsonb_build_object(
            'id', request_id, 'status', case when existing.delivered then 'delivered' else 'pending' end
        ));
    end if;

    if p_body ? 'items' then
        select jsonb_agg(jsonb_build_object('copies', sel->'copies', 'product', item->'product') order by seq),
               min(item->>'kind'), count(distinct (item->>'kind', item->>'group')), min(item->>'title')
        into matches, kind, group_count, campaign
        from jsonb_array_elements(p_body->'items') with ordinality as choices(sel, seq)
        join jsonb_array_elements(eligible) as rows(item) on item->>'id' = sel->>'id';
        if matches is null or group_count <> 1 or jsonb_array_length(matches) <> jsonb_array_length(p_body->'items') then
            return jsonb_build_object('status', 409, 'data', jsonb_build_object('error', 'A lista mudou ou a promoção encerrou. Atualize a seleção.'));
        end if;
        order_form := jsonb_build_object(
            'kind', kind, 'requester', p_body->>'requester', 'items', matches,
            'name', case when kind = 'wholesale' then 'Atacado · ' || jsonb_array_length(matches) || ' produto(s)' else campaign end
        );
    else
        order_form := p_body - 'id';
    end if;
    insert into public.sr_relay_orders (store_id, id, selection, form) values (p_store, request_id, p_body, order_form);
    return jsonb_build_object('status', 201, 'data', jsonb_build_object('id', request_id, 'status', 'pending'));
end;
$$;
