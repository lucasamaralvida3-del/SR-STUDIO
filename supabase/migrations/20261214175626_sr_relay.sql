create table public.sr_relay_stores (
    id text primary key check (id ~ '^[0-9a-f]{24}$'),
    desktop_hash text not null check (desktop_hash ~ '^[0-9a-f]{64}$'),
    android_hash text check (android_hash ~ '^[0-9a-f]{64}$'),
    instance uuid,
    timezone text not null default 'America/Sao_Paulo',
    catalog jsonb not null default '[]'::jsonb
);

create table public.sr_relay_orders (
    store_id text not null references public.sr_relay_stores(id),
    id uuid not null,
    selection jsonb not null,
    form jsonb not null,
    created_at timestamptz not null default now(),
    delivered boolean not null default false,
    primary key (store_id, id)
);

create index sr_relay_pending on public.sr_relay_orders (store_id, created_at, id) where not delivered;
alter table public.sr_relay_stores enable row level security;
alter table public.sr_relay_orders enable row level security;
revoke all on table public.sr_relay_stores, public.sr_relay_orders from public, anon, authenticated;
grant select, insert, update on public.sr_relay_stores, public.sr_relay_orders to service_role;

create function public.sr_relay_call(p_store text, p_hash text, p_instance uuid, p_op text, p_body jsonb)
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
    form jsonb;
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
                update public.sr_relay_stores set android_hash = p_body->>'android_hash' where id = p_store;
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
        form := jsonb_build_object(
            'kind', kind, 'requester', p_body->>'requester', 'items', matches,
            'name', case when kind = 'wholesale' then 'Atacado · ' || jsonb_array_length(matches) || ' produto(s)' else campaign end
        );
    else
        form := p_body - 'id';
    end if;
    insert into public.sr_relay_orders (store_id, id, selection, form) values (p_store, request_id, p_body, form);
    return jsonb_build_object('status', 201, 'data', jsonb_build_object('id', request_id, 'status', 'pending'));
end;
$$;
revoke all on function public.sr_relay_call(text,text,uuid,text,jsonb) from public, anon, authenticated;
grant execute on function public.sr_relay_call(text,text,uuid,text,jsonb) to service_role;
