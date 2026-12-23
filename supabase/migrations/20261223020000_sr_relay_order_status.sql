-- O pedido de cartaz conta para o celular como está: aprovado, recusado ou impresso.
-- Quem sabe é o PC da loja, que avisa depois de cada sincronização. Só acrescenta.
alter table public.sr_relay_orders
    add column status text not null default 'pending' check (status in ('pending', 'approved', 'rejected', 'printing', 'sent')),
    add column status_note text not null default '' check (char_length(status_note) <= 200),
    add column status_at timestamptz;

create function public.sr_relay_order_call(p_store text, p_hash text, p_instance uuid, p_op text, p_body jsonb) returns jsonb
language plpgsql security invoker set search_path = ''
as $$
declare
    store public.sr_relay_stores%rowtype;
    account public.sr_relay_users%rowtype;
begin
    select * into store from public.sr_relay_stores where id = p_store;
    if not found or p_hash is null then
        return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'Conexão inválida.'));
    end if;
    if p_op = 'desktop_order_status' then
        if p_hash <> store.desktop_hash or p_instance is null or store.instance is distinct from p_instance then
            return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'PC não autorizado.'));
        end if;
        update public.sr_relay_orders o set status = told.status, status_note = left(coalesce(told.note, ''), 200), status_at = now()
        from jsonb_to_recordset(p_body->'orders') as told(id uuid, status text, note text)
        where o.store_id = p_store and o.id = told.id
            and told.status in ('pending', 'approved', 'rejected', 'printing', 'sent')
            and (o.status, o.status_note) is distinct from (told.status, left(coalesce(told.note, ''), 200));
        return jsonb_build_object('status', 200, 'data', jsonb_build_object('status', 'ok'));
    end if;
    if p_op = 'my_orders' and p_hash = store.android_hash then
        account := public.sr_relay_session_user(p_store, p_body->>'token_hash');
        if account.username is null then
            return jsonb_build_object('status', 401, 'data', jsonb_build_object('error', 'Sessão expirada. Entre novamente.'));
        end if;
        -- Cada pessoa vê só os pedidos dela, dos últimos 30 dias.
        return jsonb_build_object('status', 200, 'data', jsonb_build_object('orders', coalesce((
            select jsonb_agg(jsonb_build_object('id', o.id, 'name', coalesce(o.form->>'name', 'Cartaz'), 'created_at', o.created_at,
                'names', (select coalesce(jsonb_agg(name), '[]'::jsonb) from (
                    select coalesce(nullif(item->'product'->>'display_name', ''), item->'product'->>'original_name') as name
                    from jsonb_array_elements(case when jsonb_typeof(o.form->'items') = 'array' then o.form->'items' else '[]'::jsonb end) as rows(item) limit 4) as first
                    where name is not null),
                'products', case when jsonb_typeof(o.form->'items') = 'array' then jsonb_array_length(o.form->'items') else 1 end,
                'copies', case when jsonb_typeof(o.form->'items') = 'array'
                    then (select coalesce(sum((item->>'copies')::integer), 0) from jsonb_array_elements(o.form->'items') as rows(item)) else 1 end,
                'status', case when o.status = 'pending' and o.delivered then 'delivered' else o.status end,
                'note', o.status_note, 'status_at', o.status_at) order by o.created_at desc)
            from (select * from public.sr_relay_orders where store_id = p_store and selection->>'username' = account.username
                and created_at > now() - interval '30 days' order by created_at desc limit 60) as o
        ), '[]'::jsonb)));
    end if;
    return jsonb_build_object('status', 404, 'data', jsonb_build_object('error', 'Operação inválida.'));
end;
$$;

create index sr_relay_orders_person on public.sr_relay_orders (store_id, (selection->>'username'), created_at desc);
revoke all on function public.sr_relay_order_call(text, text, uuid, text, jsonb) from public, anon, authenticated;
grant execute on function public.sr_relay_order_call(text, text, uuid, text, jsonb) to service_role;
