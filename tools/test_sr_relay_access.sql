-- Níveis, permissões por pessoa, registro e "precisa ter conta".
insert into public.sr_relay_stores(id, desktop_hash, android_hash, instance)
values ('000000000000000000000006', repeat('d', 64), repeat('a', 64), '00000000-0000-0000-0000-000000000006');

do $$
declare
    store text := '000000000000000000000006';
    desktop text := repeat('d', 64);
    android text := repeat('a', 64);
    pc uuid := '00000000-0000-0000-0000-000000000006';
    ana text := repeat('1', 64);
    r jsonb;
    p jsonb;
begin
    if public.sr_relay_permissions('operator', '{}') <> '{"posters":true,"flyers_view":false,"flyers_make":false,"prices":false,"approve":false,"log":false,"users":false}'::jsonb
        then raise exception 'Operador com permissão errada: %', public.sr_relay_permissions('operator', '{}'); end if;
    if (select count(*) from jsonb_each_text(public.sr_relay_permissions('owner', '{}')) where value = 'true') <> 7 then raise exception 'Dono não pode tudo'; end if;
    p := public.sr_relay_permissions('designer', '{"prices":true,"flyers_view":false,"log":"sim","foguete":true}');
    if not (p->>'prices')::boolean or (p->>'flyers_view')::boolean or (p->>'log')::boolean or p ? 'foguete' then raise exception 'Exceções da pessoa erradas: %', p; end if;

    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert', '{"username":"lucas","display_name":"Lucas","role":"owner","password":"4321","actor":""}');
    if r->>'status' <> '200' then raise exception 'Não criou o Dono: %', r; end if;
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert', '{"username":"ana","display_name":"Ana","role":"operator","actor":"lucas"}');
    if r->>'status' <> '400' then raise exception 'Criou conta sem PIN'; end if;
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert', '{"username":"ana","display_name":"Ana","role":"chefe","password":"1234"}');
    if r->>'status' <> '400' then raise exception 'Aceitou nível inventado'; end if;
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert', '{"username":"ana","display_name":"Ana","role":"operator","password":"1234","actor":"lucas"}');

    -- O último Dono não pode sair.
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_disable', '{"username":"lucas"}');
    if r->>'status' <> '409' then raise exception 'Ficou sem Dono'; end if;
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert', '{"username":"lucas","display_name":"Lucas","role":"manager"}');
    if r->>'status' <> '409' then raise exception 'Rebaixou o último Dono'; end if;

    r := public.sr_relay_user_call(store, android, null, 'login', jsonb_build_object('username','ana','password','1234','token_hash',ana,'persistent',true));
    if r->'data'->>'role' <> 'operator' or (r->'data'->'permissions'->>'flyers_view')::boolean then raise exception 'Login sem permissões certas: %', r; end if;

    -- Mudar o nível sem trocar o PIN vale na hora e não derruba a sessão.
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert', '{"username":"ana","display_name":"Ana Paula","role":"designer","grants":{"prices":true},"actor":"lucas"}');
    r := public.sr_relay_user_call(store, android, null, 'session_check', jsonb_build_object('token_hash', ana));
    if r->>'status' <> '200' or r->'data'->>'display_name' <> 'Ana Paula' or not (r->'data'->'permissions'->>'prices')::boolean then raise exception 'Mudança de nível não valeu: %', r; end if;
    r := public.sr_relay_user_call(store, android, null, 'login', jsonb_build_object('username','ana','password','1234','token_hash',repeat('2', 64)));
    if r->>'status' <> '200' then raise exception 'PIN mudou sem pedir'; end if;

    -- Registro: só quem pode vê.
    r := public.sr_relay_user_call(store, android, null, 'log', jsonb_build_object('token_hash', ana));
    if r->>'status' <> '403' then raise exception 'Encartes viu o registro: %', r; end if;
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_log', jsonb_build_object('events', jsonb_build_array(
        jsonb_build_object('username','lucas','display_name','Lucas','action','price_changed','detail','Acém: 12,89 para 11,90'))));
    if r->>'status' <> '200' then raise exception 'PC não anotou: %', r; end if;
    insert into public.sr_relay_orders(store_id, id, selection, form) values
        (store, '60000000-0000-0000-0000-000000000001', '{"username":"ana"}', '{"requester":"Ana Paula","name":"Café 500 g"}');
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert', '{"username":"ana","display_name":"Ana Paula","role":"manager"}');
    r := public.sr_relay_user_call(store, android, null, 'log', jsonb_build_object('token_hash', ana));
    if r->>'status' <> '200' or r->'data'->'log'->0->>'action' <> 'user_changed' or r->'data'->'log'->1->>'action' <> 'poster_request'
        or r->'data'->'log'->1->>'display_name' <> 'Ana Paula' or r->'data'->'log'->2->>'detail' <> 'Acém: 12,89 para 11,90' then raise exception 'Registro errado: %', r; end if;
    r := public.sr_relay_user_call(store, android, null, 'log', jsonb_build_object('token_hash', ana, 'before', r->'data'->'log'->2->'id'));
    if r->'data'->'log'->0->>'action' = 'price_changed' then raise exception 'Página seguinte do registro repetiu'; end if;

    -- Entrar no PC confere o mesmo PIN, com o mesmo bloqueio, e não abre sessão de aplicativo.
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_login', '{"username":"lucas","password":"4321"}');
    if r->>'status' <> '200' or not (r->'data'->'permissions'->>'users')::boolean then raise exception 'Não entrou no PC: %', r; end if;
    -- Outro PC só entra depois de autorizado por um Dono (o resto está em test_sr_relay_pcs.sql).
    r := public.sr_relay_user_call(store, desktop, '00000000-0000-0000-0000-000000000009', 'desktop_login', '{"username":"ana","password":"1234"}');
    if r->>'status' <> '403' then raise exception 'Outro PC entrou: %', r; end if;
    r := public.sr_relay_user_call(store, android, null, 'desktop_login', '{"username":"lucas","password":"4321"}');
    if r->>'status' = '200' then raise exception 'O código do aplicativo entrou como PC'; end if;
    if exists (select 1 from public.sr_relay_user_sessions where store_id = store and username = 'lucas') then raise exception 'PC abriu sessão'; end if;

    r := public.sr_relay_user_call(store, android, null, 'door', '{}');
    if (r->'data'->>'require_account')::boolean then raise exception 'Porta fechada sem pedir'; end if;
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_settings', '{"require_account":true,"actor":"lucas"}');
    r := public.sr_relay_user_call(store, android, null, 'door', '{}');
    if not (r->'data'->>'require_account')::boolean then raise exception 'Porta não fechou'; end if;
    r := public.sr_relay_user_call(store, desktop, pc, 'desktop_users', '{}');
    if jsonb_array_length(r->'data'->'users') <> 2 or r->'data'->'users'->0->>'last_login' is null or not (r->'data'->>'require_account')::boolean then raise exception 'Lista errada: %', r; end if;
    if r::text like '%password%' then raise exception 'A lista mostrou a senha'; end if;
end;
$$;
