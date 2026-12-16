insert into public.sr_relay_stores(id, desktop_hash, android_hash, instance)
values ('000000000000000000000002', repeat('d', 64), repeat('a', 64), '00000000-0000-0000-0000-000000000002');

do $$
declare
    store text := '000000000000000000000002';
    desktop text := repeat('d', 64);
    android text := repeat('a', 64);
    pc uuid := '00000000-0000-0000-0000-000000000002';
    persistent_token text := repeat('e', 64);
    temporary_token text := repeat('f', 64);
    result jsonb;
begin
    result := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_upsert',
        '{"username":"joao","display_name":"João SR","role":"operator","password":"1234"}');
    if result->>'status' <> '200' then raise exception 'Conta não foi criada: %', result; end if;

    result := public.sr_relay_user_call(store, android, null, 'login',
        jsonb_build_object('username','joao','password','1234','token_hash',persistent_token,'persistent',true));
    if result->>'status' <> '200' then raise exception 'Login persistente falhou: %', result; end if;
    if (select expires_at is not null from public.sr_relay_user_sessions where token_hash = persistent_token)
        then raise exception 'Sessão persistente recebeu prazo de expiração'; end if;

    result := public.sr_relay_user_call(store, android, null, 'session_check',
        jsonb_build_object('token_hash',persistent_token));
    if result->>'status' <> '200' then raise exception 'Sessão persistente não validou'; end if;

    result := public.sr_relay_user_call(store, android, null, 'login',
        jsonb_build_object('username','joao','password','1234','token_hash',temporary_token));
    if result->>'status' <> '200' then raise exception 'Login legado falhou'; end if;
    if (select expires_at is null from public.sr_relay_user_sessions where token_hash = temporary_token)
        then raise exception 'Sessão legada ficou sem prazo'; end if;

    result := public.sr_relay_user_call(store, android, null, 'logout',
        jsonb_build_object('token_hash',persistent_token));
    if result->>'status' <> '200' then raise exception 'Saída manual falhou'; end if;
    result := public.sr_relay_user_call(store, android, null, 'session_check',
        jsonb_build_object('token_hash',persistent_token));
    if result->>'status' <> '401' then raise exception 'Sessão continuou ativa após saída'; end if;

    result := public.sr_relay_user_call(store, desktop, pc, 'desktop_user_disable',
        '{"username":"joao"}');
    result := public.sr_relay_user_call(store, android, null, 'session_check',
        jsonb_build_object('token_hash',temporary_token));
    if result->>'status' <> '401' then raise exception 'Sessão não foi revogada pelo PC'; end if;
end;
$$;
