-- Troca de senha pela própria pessoa. "given_pin": a senha ainda é a que outra pessoa deu (conta nova ou redefinida).
-- Quem cuida das contas continua redefinindo a senha de qualquer um; aí o SR Studio volta a oferecer a troca.
-- Só acrescenta: ninguém perde o acesso nem a senha de agora.
alter table public.sr_relay_users add column given_pin boolean not null default true;
-- Quem já entrou em um PC não está mais no primeiro uso.
update public.sr_relay_users u set given_pin = false
where exists (select 1 from public.sr_relay_log l
    where l.store_id = u.store_id and l.username = u.username and l.action = 'login' and l.source = 'pc');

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
            'given_pin', account.given_pin,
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

revoke all on function public.sr_relay_user_call(text, text, uuid, text, jsonb) from public, anon, authenticated;
grant execute on function public.sr_relay_user_call(text, text, uuid, text, jsonb) to service_role;
