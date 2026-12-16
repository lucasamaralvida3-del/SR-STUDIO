insert into public.sr_relay_stores(id, desktop_hash, android_hash, instance)
values ('000000000000000000000003', repeat('d', 64), repeat('a', 64), '00000000-0000-0000-0000-000000000003'),
       ('000000000000000000000004', repeat('c', 64), repeat('b', 64), '00000000-0000-0000-0000-000000000004');

do $$
declare
    store text := '000000000000000000000003';
    desktop text := repeat('d', 64);
    android text := repeat('a', 64);
    pc uuid := '00000000-0000-0000-0000-000000000003';
    flyer uuid := '10000000-0000-0000-0000-000000000001';
    body jsonb := '{"id":"10000000-0000-0000-0000-000000000001","title":"Quinta Filé 17-12-2026","pages":[
        {"name":"01","type":"image/jpeg","size":10,"width":1,"height":1,"file":"01.jpg"},
        {"name":"02","type":"image/jpeg","size":20,"width":1,"height":1,"file":"02.jpg"}]}';
    result jsonb;
begin
    result := public.sr_relay_flyer_call(store, android, pc, 'desktop_flyer_create', body);
    if result->>'status' <> '401' then raise exception 'Celular conseguiu enviar encarte: %', result; end if;
    result := public.sr_relay_flyer_call(store, desktop, '00000000-0000-0000-0000-000000000009', 'desktop_flyer_create', body);
    if result->>'status' <> '409' then raise exception 'Outro PC conseguiu enviar: %', result; end if;

    result := public.sr_relay_flyer_call(store, desktop, pc, 'desktop_flyer_create', body);
    if result->>'status' <> '200' or result->'data'->'paths'->>1 <> store || '/' || flyer || '/02.jpg'
        or result->'data'->'removed' <> '[]'::jsonb then raise exception 'Envio falhou: %', result; end if;
    result := public.sr_relay_flyer_call(store, desktop, pc, 'desktop_flyer_create', body);
    if result->>'status' <> '200' then raise exception 'Reenvio igual falhou: %', result; end if;
    result := public.sr_relay_flyer_call(store, desktop, pc, 'desktop_flyer_create', jsonb_set(body, '{pages,0,size}', '99'));
    if result->>'status' <> '409' then raise exception 'Páginas trocadas com o mesmo número: %', result; end if;

    result := public.sr_relay_flyer_call(store, android, null, 'flyers', '{}');
    if result->'data'->'flyers' <> '[]'::jsonb then raise exception 'Encarte pela metade apareceu: %', result; end if;
    result := public.sr_relay_flyer_call(store, desktop, pc, 'desktop_flyer_ready', jsonb_build_object('id', flyer));
    if result->>'status' <> '200' then raise exception 'Não concluiu: %', result; end if;
    result := public.sr_relay_flyer_call(store, android, null, 'flyers', '{}');
    if jsonb_array_length(result->'data'->'flyers') <> 1 or result->'data'->'flyers'->0->>'title' <> 'Quinta Filé 17-12-2026'
        or jsonb_array_length(result->'data'->'flyers'->0->'paths') <> 2 then raise exception 'Lista errada: %', result; end if;
    result := public.sr_relay_flyer_call('000000000000000000000004', repeat('b', 64), null, 'flyers', '{}');
    if result->'data'->'flyers' <> '[]'::jsonb then raise exception 'Outra loja viu o encarte: %', result; end if;

    -- Vinte novos: o antigo sai e devolve os arquivos para apagar.
    update public.sr_relay_flyers set created_at = now() - interval '16 days' where id = flyer;
    result := public.sr_relay_flyer_call(store, android, null, 'flyers', '{}');
    if result->'data'->'flyers' <> '[]'::jsonb then raise exception 'Encarte vencido apareceu: %', result; end if;
    result := public.sr_relay_flyer_call(store, desktop, pc, 'desktop_flyer_create', jsonb_set(body, '{id}', to_jsonb(gen_random_uuid()::text)));
    if jsonb_array_length(result->'data'->'removed') <> 2 then raise exception 'Arquivos antigos não foram devolvidos: %', result; end if;
    for i in 1..25 loop
        result := public.sr_relay_flyer_call(store, desktop, pc, 'desktop_flyer_create',
            jsonb_set(body, '{id}', to_jsonb(gen_random_uuid()::text)));
    end loop;
    if (select count(*) from public.sr_relay_flyers where store_id = store) <> 20 then raise exception 'Guardou mais de 20'; end if;

    result := public.sr_relay_flyer_call(store, desktop, pc, 'desktop_flyer_delete', jsonb_build_object('id', result->'data'->>'id'));
    if result->>'status' <> '200' or jsonb_array_length(result->'data'->'paths') <> 2 then raise exception 'Não apagou: %', result; end if;
    result := public.sr_relay_flyer_call(store, desktop, pc, 'desktop_flyer_ready', jsonb_build_object('id', flyer));
    if result->>'status' <> '404' then raise exception 'Encarte apagado ainda existe: %', result; end if;
    if has_table_privilege('anon', 'public.sr_relay_flyers', 'select') or has_function_privilege('anon',
        'public.sr_relay_flyer_call(text,text,uuid,text,jsonb)', 'execute') then raise exception 'Acesso público aberto'; end if;
end;
$$;
