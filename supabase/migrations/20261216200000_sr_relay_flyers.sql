-- Encartes prontos enviados pelo PC e vistos no aplicativo Mobile.
-- Só acrescenta: pedidos, catálogo, usuários e sessões ficam como estão.
create table public.sr_relay_flyers (
    store_id text not null references public.sr_relay_stores(id) on delete cascade,
    id uuid not null,
    title text not null check (char_length(title) between 1 and 120),
    pages jsonb not null check (jsonb_typeof(pages) = 'array'),
    ready boolean not null default false,
    created_at timestamptz not null default now(),
    primary key (store_id, id)
);
create index sr_relay_flyers_recent on public.sr_relay_flyers (store_id, created_at desc);
alter table public.sr_relay_flyers enable row level security;
revoke all on table public.sr_relay_flyers from public, anon, authenticated;
grant select, insert, update, delete on public.sr_relay_flyers to service_role;

-- As imagens ficam em uma área privada; só a função entrega endereços que expiram.
do $$
begin
    if to_regclass('storage.buckets') is not null then
        insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
        values ('encartes', 'encartes', false, 15728640, array['image/jpeg', 'image/png'])
        on conflict (id) do nothing;
    end if;
end;
$$;

create function public.sr_relay_flyer_paths(p_store text, p_id uuid, p_pages jsonb) returns jsonb
language sql immutable set search_path = ''
as $$
    select coalesce(jsonb_agg(p_store || '/' || p_id || '/' || (page->>'file') order by number), '[]'::jsonb)
    from jsonb_array_elements(p_pages) with ordinality as listed(page, number);
$$;

create function public.sr_relay_flyer_call(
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
                  where store_id = p_store and ready and created_at > now() - interval '15 days'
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
        insert into public.sr_relay_flyers (store_id, id, title, pages)
        values (p_store, flyer_id, p_body->>'title', p_body->'pages')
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

revoke all on function public.sr_relay_flyer_paths(text, uuid, jsonb) from public, anon, authenticated;
revoke all on function public.sr_relay_flyer_call(text, text, uuid, text, jsonb) from public, anon, authenticated;
grant execute on function public.sr_relay_flyer_paths(text, uuid, jsonb) to service_role;
grant execute on function public.sr_relay_flyer_call(text, text, uuid, text, jsonb) to service_role;
