-- Mais de um PC na loja: quem autoriza, o que cada um pode, remover e trocar o principal.
do $$
declare
    store text := '0000000000000000000000c5'; desktop text := repeat('5', 64); android text := repeat('6', 64); other text := repeat('7', 64);
    pc uuid := '00000000-0000-0000-0000-0000000000a1'; new_pc uuid := '00000000-0000-0000-0000-0000000000a2'; third uuid := '00000000-0000-0000-0000-0000000000a3';
    r jsonb; page jsonb := '[{"name":"01","type":"image/jpeg","size":3,"width":10,"height":10,"file":"01.jpg"}]';
begin
    delete from public.sr_relay_stores where id = store;
    insert into public.sr_relay_stores(id, desktop_hash, android_hash, instance) values (store, desktop, android, pc);
    if (select count(*) from public.sr_relay_pcs where store_id = store and instance = pc) <> 1 then raise exception 'O principal não entrou na lista'; end if;
    perform public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert', '{"username":"dono","display_name":"Dono","role":"owner","password":"4321"}');
    perform public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert', '{"username":"gestor","display_name":"Gestor","role":"manager","password":"1234"}');

    -- PC novo: nada passa antes de um Dono entrar nele.
    r := public.sr_relay_user_call(store, desktop, new_pc, 'desktop_login', '{"username":"gestor","password":"1234"}');
    if r->>'status' <> '403' or r->'data'->>'error' not like '%Dono%' then raise exception 'Gestor autorizou: %', r; end if;
    r := public.sr_relay_user_call(store, desktop, new_pc, 'desktop_login', '{"username":"dono","password":"9999"}');
    if r->>'status' <> '401' then raise exception 'PIN errado autorizou: %', r; end if;
    r := public.sr_relay_user_call(store, desktop, new_pc, 'desktop_users', '{}');
    if r->>'status' <> '401' then raise exception 'PC novo viu as contas: %', r; end if;
    r := public.sr_relay_user_call(store, desktop, new_pc, 'desktop_pc_main', jsonb_build_object('instance', new_pc, 'username', 'dono', 'password', '4321'));
    if r->>'status' <> '401' then raise exception 'PC novo se promoveu: %', r; end if;
    r := public.sr_relay_flyer_call(store, desktop, new_pc, 'desktop_flyer_create', jsonb_build_object('id', new_pc, 'title', 'x', 'pages', page));
    if r->>'status' <> '409' then raise exception 'PC novo mandou encarte: %', r; end if;
    r := public.sr_relay_user_call(store, other, new_pc, 'desktop_login', '{"username":"dono","password":"4321"}');
    if r->>'status' = '200' or r->'data'->>'reason' <> 'store_code' then raise exception 'Entrou sem o código da loja: %', r; end if;
    r := public.sr_relay_user_call(store, android, new_pc, 'desktop_login', '{"username":"dono","password":"4321"}');
    if r->>'status' <> '401' or r->'data'->>'error' not like '%celular%' then raise exception 'Não avisou que o código é o do celular: %', r; end if;

    -- O Dono entra e autoriza; os outros passam a entrar.
    r := public.sr_relay_user_call(store, desktop, new_pc, 'desktop_login', '{"username":"dono","password":"4321","pc":"CAIXA-02"}');
    if r->>'status' <> '200' then raise exception 'Dono não autorizou: %', r; end if;
    r := public.sr_relay_user_call(store, desktop, new_pc, 'desktop_login', '{"username":"gestor","password":"1234"}');
    if r->>'status' <> '200' then raise exception 'Gestor não entrou: %', r; end if;
    r := public.sr_relay_user_call(store, desktop, new_pc, 'desktop_users', '{}');
    if jsonb_array_length(r->'data'->'pcs') <> 2 or not (r->'data'->'pcs'->0->>'main')::boolean or (r->'data'->'pcs'->0->>'mine')::boolean
        or r->'data'->'pcs'->1->>'name' <> 'CAIXA-02' or r->'data'->'pcs'->1->>'added_by' <> 'Dono' or not (r->'data'->'pcs'->1->>'mine')::boolean then
        raise exception 'Lista de PCs errada: %', r; end if;
    r := public.sr_relay_flyer_call(store, desktop, new_pc, 'desktop_flyer_create', jsonb_build_object('id', new_pc, 'title', 'x', 'pages', page));
    if r->>'status' <> '200' then raise exception 'PC autorizado não mandou encarte: %', r; end if;
    if (select instance from public.sr_relay_stores where id = store) <> pc then raise exception 'O principal mudou sozinho'; end if;

    -- Pedidos, catálogo e código do celular continuam só com o principal.
    r := public.sr_relay_call(store, desktop, new_pc, 'desktop_sync', '{"catalog":[]}');
    if r->>'status' <> '409' then raise exception 'PC extra recebeu pedidos: %', r; end if;
    r := public.sr_relay_call(store, desktop, new_pc, 'desktop_pair', jsonb_build_object('android_hash', other, 'renew', true));
    if r->>'status' <> '409' or (select android_hash from public.sr_relay_stores where id = store) <> android then raise exception 'PC extra desligou os celulares: %', r; end if;
    r := public.sr_relay_job_call(store, desktop, new_pc, 'desktop_jobs', '{}');
    if r->>'status' <> '409' then raise exception 'PC extra pegou o encarte pedido: %', r; end if;

    -- Trocar o principal exige a senha de um Dono, e os celulares continuam ligados.
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_pc_main', jsonb_build_object('instance', new_pc, 'username', 'gestor', 'password', '1234'));
    if r->>'status' <> '401' then raise exception 'Gestor trocou o principal: %', r; end if;
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_pc_main', jsonb_build_object('instance', new_pc, 'username', 'dono', 'password', '4321'));
    if r->>'status' <> '200' then raise exception 'Não trocou: %', r; end if;
    r := public.sr_relay_call(store, desktop, new_pc, 'desktop_pair', jsonb_build_object('android_hash', other));
    if not (r->'data'->>'kept')::boolean or (select android_hash from public.sr_relay_stores where id = store) <> android then raise exception 'Trocar o principal desligou os celulares: %', r; end if;
    if public.sr_relay_call(store, desktop, new_pc, 'desktop_sync', '{}')->>'status' <> '200' or public.sr_relay_call(store, desktop, pc, 'desktop_sync', '{}')->>'status' <> '409' then
        raise exception 'Os pedidos não mudaram de PC'; end if;
    r := public.sr_relay_call(store, desktop, new_pc, 'desktop_pair', jsonb_build_object('android_hash', other, 'renew', true));
    if (select android_hash from public.sr_relay_stores where id = store) <> other then raise exception 'Trocar o código a pedido não funcionou: %', r; end if;

    -- Remover: vale na hora; o principal não sai.
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_pc_remove', jsonb_build_object('instance', new_pc, 'username', 'dono', 'password', '4321'));
    if r->>'status' <> '409' then raise exception 'Removeu o principal: %', r; end if;
    r := public.sr_relay_user_call(store, desktop, new_pc, 'desktop_pc_remove', jsonb_build_object('instance', third, 'username', 'dono', 'password', '4321'));
    if r->>'status' <> '404' then raise exception 'Removeu quem não existe: %', r; end if;
    r := public.sr_relay_user_call(store, desktop, new_pc, 'desktop_pc_remove', jsonb_build_object('instance', pc, 'username', 'dono', 'password', '4321'));
    if r->>'status' <> '200' then raise exception 'Não removeu: %', r; end if;
    if public.sr_relay_user_call(store, desktop, pc, 'desktop_login', '{"username":"gestor","password":"1234"}')->>'status' <> '403'
        or public.sr_relay_user_call(store, desktop, pc, 'desktop_users', '{}')->>'status' <> '401' then raise exception 'PC removido continuou dentro'; end if;
    if (select array_agg(action order by id) from public.sr_relay_log where store_id = store and action like 'pc\_%') <> array['pc_added', 'pc_main', 'pc_removed'] then
        raise exception 'Registro dos PCs incompleto'; end if;

    -- Cinco senhas erradas bloqueiam também aqui, e a loja nova aceita o primeiro PC como principal.
    for turn in 1..5 loop
        perform public.sr_relay_user_call(store, desktop, new_pc, 'desktop_pc_remove', jsonb_build_object('instance', pc, 'username', 'dono', 'password', '0000'));
    end loop;
    if public.sr_relay_user_call(store, desktop, new_pc, 'desktop_login', '{"username":"dono","password":"4321"}')->>'status' <> '401' then raise exception 'Não bloqueou'; end if;
    delete from public.sr_relay_pcs where store_id = store;
    update public.sr_relay_stores set instance = null where id = store;
    r := public.sr_relay_user_call(store, desktop, third, 'desktop_login', '{"username":"gestor","password":"1234"}');
    if r->>'status' <> '200' or (select instance from public.sr_relay_stores where id = store) <> third then raise exception 'Loja nova sem principal: %', r; end if;
    delete from public.sr_relay_log where store_id = store;
    delete from public.sr_relay_flyers where store_id = store;
    delete from public.sr_relay_users where store_id = store;
    delete from public.sr_relay_stores where id = store;
end;
$$;
