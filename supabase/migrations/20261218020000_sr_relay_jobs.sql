-- Encarte pelo celular: pedidos que o PC da loja executa, e aprovação antes de aparecer para compartilhar.
-- Só acrescenta. Os encartes que já existem contam como aprovados.
alter table public.sr_relay_flyers
    add column status text not null default 'approved' check (status in ('pending', 'approved', 'returned')),
    add column author text not null default '' check (char_length(author) <= 40),
    add column author_name text not null default '' check (char_length(author_name) <= 80),
    add column note text not null default '' check (char_length(note) <= 300),
    add column decided_by text not null default '' check (char_length(decided_by) <= 80),
    add column decided_at timestamptz;
alter table public.sr_relay_stores
    add column seen_at timestamptz,
    add column options jsonb not null default '{}'::jsonb check (jsonb_typeof(options) = 'object');

create table public.sr_relay_jobs (
    store_id text not null references public.sr_relay_stores(id) on delete cascade,
    id uuid not null,
    kind text not null check (kind in ('flyer', 'photo')),
    username text not null,
    title text not null check (char_length(title) between 1 and 120),
    params jsonb not null check (jsonb_typeof(params) = 'object'),
    file jsonb not null check (jsonb_typeof(file) = 'object'),
    status text not null default 'sending' check (status in ('sending', 'queued', 'working', 'done', 'failed', 'canceled')),
    message text not null default '' check (char_length(message) <= 300),
    flyer_id uuid,
    attempts integer not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    primary key (store_id, id)
);
create index sr_relay_jobs_waiting on public.sr_relay_jobs (store_id, created_at) where status in ('queued', 'working');
alter table public.sr_relay_jobs enable row level security;
revoke all on public.sr_relay_jobs from public, anon, authenticated;
grant select, insert, update, delete on public.sr_relay_jobs to service_role;

-- Planilhas e fotos mandadas pelo celular: área privada, com endereço assinado de curta duração.
do $$
begin
    if to_regclass('storage.buckets') is not null then
        insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
        values ('pedidos', 'pedidos', false, 15728640, array['image/jpeg', 'image/png',
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/vnd.ms-excel.sheet.macroenabled.12'])
        on conflict (id) do nothing;
    end if;
end;
$$;

-- O PC diz que está ligado a cada sincronização dos pedidos de cartaz.
create function public.sr_relay_seen(p_store text) returns void
language sql security invoker set search_path = ''
as $$ update public.sr_relay_stores set seen_at = now() where id = p_store; $$;

-- O mesmo de antes; agora o aplicativo antigo só recebe o que já foi aprovado e o PC diz quem fez e se falta aprovar.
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

    if p_instance is null or (store.instance is not null and store.instance <> p_instance) then
        return jsonb_build_object('status', 409, 'data', jsonb_build_object('error', 'Esta conexão já está associada a outro PC.'));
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


create function public.sr_relay_job_path(p_store text, p_id uuid, p_file jsonb) returns text
language sql immutable set search_path = ''
as $$ select p_store || '/' || p_id || '/' || (p_file->>'file'); $$;

create function public.sr_relay_job_call(
    p_store text, p_hash text, p_instance uuid, p_op text, p_body jsonb
) returns jsonb
language plpgsql security invoker set search_path = ''
as $$
declare
    store public.sr_relay_stores%rowtype;
    account public.sr_relay_users%rowtype;
    rights jsonb;
    job public.sr_relay_jobs%rowtype;
    flyer public.sr_relay_flyers%rowtype;
    wanted uuid := (p_body->>'id')::uuid;
    needed text;
    gone jsonb;
begin
    select * into store from public.sr_relay_stores where id = p_store for update;
    if not found or p_hash is null or p_hash is distinct from
        (case when left(p_op, 8) = 'desktop_' then store.desktop_hash else store.android_hash end) then
        return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'Conexão HTTPS inválida ou expirada.'));
    end if;

    -- ---- PC ----------------------------------------------------------------------------
    if left(p_op, 8) = 'desktop_' then
        if p_instance is null or (store.instance is not null and store.instance <> p_instance) then
            return jsonb_build_object('status', 409, 'data', jsonb_build_object('error', 'Esta conexão já está associada a outro PC.'));
        end if;
        perform public.sr_relay_seen(p_store);
        if p_op = 'desktop_job_alive' then  -- ocupado com um pedido longo, mas ligado
            update public.sr_relay_jobs set updated_at = now() where store_id = p_store and status = 'working';
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
        end if;
        if p_op = 'desktop_jobs' then
            if p_body ? 'options' then
                update public.sr_relay_stores set options = p_body->'options' where id = p_store;
            end if;
            -- O PC fechou no meio: ao abrir de novo, ou depois de 20 minutos, o pedido volta para a fila; na terceira vez, desiste e avisa.
            update public.sr_relay_jobs set
                status = case when attempts >= 3 then 'failed' else 'queued' end,
                message = case when attempts >= 3 then 'O PC parou três vezes neste pedido. Mande de novo.' else '' end,
                updated_at = now()
            where store_id = p_store and status = 'working' and (updated_at < now() - interval '20 minutes' or p_body->>'fresh' = 'true');
            select * into job from public.sr_relay_jobs where store_id = p_store and status = 'queued' order by created_at, id limit 1;
            if not found then
                return jsonb_build_object('status', 200, 'data', jsonb_build_object('job', null));
            end if;
            update public.sr_relay_jobs set status = 'working', attempts = attempts + 1, updated_at = now(), message = ''
            where store_id = p_store and id = job.id;
            select * into account from public.sr_relay_users where store_id = p_store and username = job.username;
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('job', jsonb_build_object(
                'id', job.id, 'kind', job.kind, 'title', job.title, 'params', job.params, 'file', job.file,
                'path', public.sr_relay_job_path(p_store, job.id, job.file), 'username', job.username,
                'display_name', coalesce(account.display_name, job.username),
                'approved', coalesce((public.sr_relay_permissions(account.role, account.grants)->>'approve')::boolean, false))));
        end if;
        select * into job from public.sr_relay_jobs where store_id = p_store and id = wanted;
        if not found then
            return jsonb_build_object('status', 404, 'data', jsonb_build_object('error', 'Pedido não encontrado.'));
        end if;
        if p_op = 'desktop_job_update' then
            if coalesce(p_body->>'status', '') not in ('working', 'done', 'failed') then
                return jsonb_build_object('status', 400, 'data', jsonb_build_object('error', 'Situação inválida.'));
            end if;
            -- Cancelado pelo celular enquanto o PC trabalhava: continua cancelado.
            update public.sr_relay_jobs set status = p_body->>'status', message = left(coalesce(p_body->>'message', ''), 300),
                flyer_id = coalesce((p_body->>'flyer_id')::uuid, flyer_id), updated_at = now()
            where store_id = p_store and id = wanted and status = 'working';
            return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', (select status from public.sr_relay_jobs where store_id = p_store and id = wanted),
                'path', case when p_body->>'status' in ('done', 'failed') then public.sr_relay_job_path(p_store, job.id, job.file) end));
        end if;
        return jsonb_build_object('status', 404, 'data', jsonb_build_object('error', 'Operação inválida.'));
    end if;

    -- ---- Aplicativo: sempre com a conta ----------------------------------------------------
    account := public.sr_relay_session_user(p_store, p_body->>'token_hash');
    if account.username is null then
        return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'Sessão expirada. Entre novamente.'));
    end if;
    rights := public.sr_relay_permissions(account.role, account.grants);
    needed := case when p_op = 'flyer_decide' then 'approve' when p_op = 'flyers_all' then 'flyers_view' else 'flyers_make' end;
    if not (rights->>needed)::boolean then
        return jsonb_build_object('status', 403, 'data', jsonb_build_object('error', 'Seu acesso não inclui esta parte. Fale com quem cuida das contas da loja.'));
    end if;

    if p_op = 'job_options' then
        return jsonb_build_object('status', 200, 'data', store.options || jsonb_build_object('seen_at', store.seen_at,
            'online', coalesce(store.seen_at > now() - interval '3 minutes', false)));
    elsif p_op = 'job_create' then
        select * into job from public.sr_relay_jobs where store_id = p_store and id = wanted;
        if found then
            if job.username <> account.username or job.params is distinct from p_body->'params' or job.file is distinct from p_body->'file' then
                return jsonb_build_object('status', 409, 'data', jsonb_build_object('error', 'Este pedido já existe com outros dados.'));
            end if;
        else
            if (select count(*) from public.sr_relay_jobs where store_id = p_store and username = account.username and status in ('sending', 'queued', 'working')
                and created_at > now() - interval '1 day') >= 20 then
                return jsonb_build_object('status', 429, 'data', jsonb_build_object('error', 'Você já tem 20 pedidos esperando. Aguarde o PC terminar.'));
            end if;
            with old as (
                delete from public.sr_relay_jobs where store_id = p_store and (created_at < now() - interval '30 days'
                    or (status = 'sending' and created_at < now() - interval '1 day'))
                returning public.sr_relay_job_path(p_store, id, file) as path)
            select coalesce(jsonb_agg(path), '[]'::jsonb) into gone from old;
            insert into public.sr_relay_jobs (store_id, id, kind, username, title, params, file)
            values (p_store, wanted, p_body->>'kind', account.username, p_body->>'title', p_body->'params', p_body->'file')
            returning * into job;
        end if;
        return jsonb_build_object('status', 200, 'data', jsonb_build_object('id', job.id, 'status', job.status,
            'path', public.sr_relay_job_path(p_store, job.id, job.file), 'removed', coalesce(gone, '[]'::jsonb)));
    elsif p_op = 'jobs' then
        return jsonb_build_object('status', 200, 'data', jsonb_build_object(
            'online', coalesce(store.seen_at > now() - interval '3 minutes', false), 'seen_at', store.seen_at,
            'jobs', coalesce((select jsonb_agg(jsonb_build_object('id', j.id, 'kind', j.kind, 'title', j.title, 'status', j.status, 'message', j.message,
                    'flyer_id', j.flyer_id, 'created_at', j.created_at, 'updated_at', j.updated_at, 'mine', j.username = account.username,
                    'display_name', coalesce((select u.display_name from public.sr_relay_users u where u.store_id = p_store and u.username = j.username), j.username)) order by j.created_at desc)
                from (select * from public.sr_relay_jobs where store_id = p_store and status <> 'sending' and created_at > now() - interval '15 days'
                    and (username = account.username or (rights->>'approve')::boolean) order by created_at desc limit 40) j), '[]'::jsonb)));
    elsif p_op = 'flyers_all' then
        return jsonb_build_object('status', 200, 'data', jsonb_build_object('flyers', coalesce((
            select jsonb_agg(jsonb_build_object(
                'id', f.id, 'title', f.title, 'created_at', f.created_at, 'pages', f.pages, 'paths', public.sr_relay_flyer_paths(p_store, f.id, f.pages),
                'status', f.status, 'author', f.author_name, 'mine', f.author = account.username, 'note', f.note, 'decided_by', f.decided_by,
                'can_decide', (rights->>'approve')::boolean and f.status = 'pending') order by f.created_at desc)
            from (select * from public.sr_relay_flyers where store_id = p_store and ready and created_at > now() - interval '15 days'
                and (status = 'approved' or (rights->>'approve')::boolean or author = account.username)
                order by created_at desc limit 40) f), '[]'::jsonb)));
    end if;

    if p_op = 'flyer_decide' then
        if coalesce(p_body->>'decision', '') not in ('approved', 'returned') then
            return jsonb_build_object('status', 400, 'data', jsonb_build_object('error', 'Escolha aprovar ou devolver.'));
        end if;
        select * into flyer from public.sr_relay_flyers where store_id = p_store and id = wanted and ready;
        if not found then
            return jsonb_build_object('status', 404, 'data', jsonb_build_object('error', 'Encarte não encontrado.'));
        end if;
        if flyer.status <> 'pending' then
            return jsonb_build_object('status', 409, 'data', jsonb_build_object('error',
                case flyer.status when 'approved' then 'Este encarte já foi aprovado' else 'Este encarte já foi devolvido' end || coalesce(' por ' || nullif(flyer.decided_by, ''), '') || '.'));
        end if;
        update public.sr_relay_flyers set status = p_body->>'decision', note = left(coalesce(p_body->>'note', ''), 300),
            decided_by = account.display_name, decided_at = now()
        where store_id = p_store and id = wanted;
        perform public.sr_relay_note(p_store, account.username, account.display_name, 'app',
            case p_body->>'decision' when 'approved' then 'flyer_approved' else 'flyer_returned' end,
            flyer.title || coalesce(': ' || nullif(p_body->>'note', ''), ''));
        return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', p_body->>'decision'));
    end if;

    select * into job from public.sr_relay_jobs where store_id = p_store and id = wanted and username = account.username;
    if not found then
        return jsonb_build_object('status', 404, 'data', jsonb_build_object('error', 'Pedido não encontrado.'));
    end if;
    if p_op = 'job_path' then
        return jsonb_build_object('status', 200, 'data', jsonb_build_object('path', public.sr_relay_job_path(p_store, job.id, job.file), 'file', job.file, 'status', job.status));
    elsif p_op = 'job_ready' then
        if job.status = 'sending' then
            update public.sr_relay_jobs set status = 'queued', updated_at = now() where store_id = p_store and id = wanted;
            perform public.sr_relay_note(p_store, account.username, account.display_name, 'app',
                case job.kind when 'photo' then 'photo_sent' else 'flyer_requested' end, job.title);
        end if;
        return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', case when job.status = 'sending' then 'queued' else job.status end));
    elsif p_op = 'job_cancel' then
        update public.sr_relay_jobs set status = 'canceled', updated_at = now()
        where store_id = p_store and id = wanted and status in ('sending', 'queued', 'working');
        return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', (select status from public.sr_relay_jobs where store_id = p_store and id = wanted)));
    end if;
    return jsonb_build_object('status', 404, 'data', jsonb_build_object('error', 'Operação inválida.'));
end;
$$;

revoke all on function public.sr_relay_seen(text) from public, anon, authenticated;
revoke all on function public.sr_relay_job_path(text, uuid, jsonb) from public, anon, authenticated;
revoke all on function public.sr_relay_job_call(text, text, uuid, text, jsonb) from public, anon, authenticated;
grant execute on function public.sr_relay_seen(text) to service_role;
grant execute on function public.sr_relay_job_path(text, uuid, jsonb) to service_role;
grant execute on function public.sr_relay_job_call(text, text, uuid, text, jsonb) to service_role;
