insert into public.sr_relay_stores(id, desktop_hash, android_hash, instance)
values ('000000000000000000000001', repeat('d', 64), repeat('a', 64), '00000000-0000-0000-0000-000000000001');

do $$
declare
    store text := '000000000000000000000001';
    desktop text := repeat('d', 64);
    android text := repeat('a', 64);
    pc uuid := '00000000-0000-0000-0000-000000000001';
    result jsonb;
    i integer;
begin
    result := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert',
        '{"username":"maria","display_name":"Maria Silva","role":"operator","password":"123"}');
    if result->>'status' <> '400' then raise exception 'Aceitou PIN com três dígitos'; end if;

    result := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert',
        '{"username":"maria","display_name":"Maria Silva","role":"operator","password":"abcd"}');
    if result->>'status' <> '400' then raise exception 'Aceitou senha não numérica'; end if;

    result := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert',
        '{"username":"maria","display_name":"Maria Silva","role":"operator","password":"1234"}');
    if result->>'status' <> '200' then raise exception 'Não criou conta: %', result; end if;

    result := public.sr_relay_user_call(store, desktop, '00000000-0000-0000-0000-000000000002', 'desktop_users', '{}');
    if result->>'status' <> '401' then raise exception 'Outro PC obteve a lista de contas'; end if;

    result := public.sr_relay_user_call(store, android, null, 'login',
        '{"username":"maria","password":"errada","token_hash":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}');
    if result->>'status' <> '401' then raise exception 'Aceitou senha incorreta'; end if;

    for i in 1..4 loop
        result := public.sr_relay_user_call(store, android, null, 'login',
            '{"username":"maria","password":"0000","token_hash":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}');
        if result->>'status' <> '401' then raise exception 'Aceitou PIN incorreto'; end if;
    end loop;
    result := public.sr_relay_user_call(store, android, null, 'login',
        '{"username":"maria","password":"1234","token_hash":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}');
    if result->>'status' <> '401' then raise exception 'Não bloqueou após cinco tentativas'; end if;
    update public.sr_relay_users set locked_until = now() - interval '1 minute' where store_id = store and username = 'maria';

    result := public.sr_relay_user_call(store, android, null, 'login',
        '{"username":"maria","password":"1234","token_hash":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}');
    if result->>'status' <> '200' or result->'data'->>'display_name' <> 'Maria Silva'
        then raise exception 'Login falhou: %', result; end if;

    result := public.sr_relay_user_call(store, android, null, 'session_check',
        '{"token_hash":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}');
    if result->>'status' <> '200' then raise exception 'Sessão falhou'; end if;

    result := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert',
        '{"username":"maria","display_name":"Maria Silva","role":"manager","password":"5678"}');
    if result->>'status' <> '200' then raise exception 'Redefinição falhou'; end if;
    result := public.sr_relay_user_call(store, android, null, 'session_check',
        '{"token_hash":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}');
    if result->>'status' <> '401' then raise exception 'Sessão anterior continuou após redefinição'; end if;

    result := public.sr_relay_user_call(store, android, null, 'login',
        '{"username":"maria","password":"5678","token_hash":"cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"}');
    if result->>'status' <> '200' then raise exception 'Nova senha não funcionou'; end if;

    result := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_disable', '{"username":"maria"}');
    if result->>'status' <> '200' then raise exception 'Desativação falhou'; end if;
    result := public.sr_relay_user_call(store, android, null, 'session_check',
        '{"token_hash":"cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"}');
    if result->>'status' <> '401' then raise exception 'Sessão desativada continuou ativa'; end if;

    result := public.sr_relay_call(store, android, null, 'catalog_wholesale', '{}'::jsonb);
    if result->>'status' <> '200' then raise exception 'Compatibilidade do catálogo legado falhou'; end if;
end;
$$;
