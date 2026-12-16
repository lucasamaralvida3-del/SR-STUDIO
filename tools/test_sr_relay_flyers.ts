// Confere a função sr-relay com banco e Storage simulados: node --experimental-strip-types tools/test_sr_relay_flyers.ts
const STORE = "000000000000000000000003";
const ID = "10000000-0000-0000-0000-000000000001";
const desktop = "d".repeat(43), android = "a".repeat(43), session = "s".repeat(43);
// deno-lint-ignore no-explicit-any
const g = globalThis as any;
const state = { objects: new Map<string, number>(), ready: false, removed: ["old/01.jpg"], deleted: [] as string[], session: true };
// deno-lint-ignore no-explicit-any
let pages: any[] = [];
let handler: (req: Request) => Promise<Response>;
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
const paths = () => pages.map((page) => `${STORE}/${ID}/${page.file}`);
const env = { SUPABASE_URL: "https://loja.supabase.co", SUPABASE_SERVICE_ROLE_KEY: "segredo" } as Record<string, string>;
g.Deno = { ...(g.Deno ?? {}), env: { get: (name: string) => env[name] }, serve: (fn: typeof handler) => { handler = fn; } };
g.fetch = (url: string, init: { body: string; method: string }) => {
  const body = JSON.parse(init.body || "{}"), path = url.replace(env.SUPABASE_URL, "");
  if (path === "/rest/v1/rpc/sr_relay_user_call") {
    return Promise.resolve(json(state.session ? { status: 200, data: { username: "ana", display_name: "Ana" } }
      : { status: 401, data: { error: "Sessão expirada." } }));
  }
  if (path === "/rest/v1/rpc/sr_relay_flyer_call") {
    if (body.p_op === "desktop_flyer_create") pages = body.p_body.pages;
    if (body.p_op === "desktop_flyer_ready") state.ready = true;
    const data = body.p_op === "flyers"
      ? { flyers: state.ready ? [{ id: ID, title: "Quinta Filé", created_at: "2026-12-16", pages, paths: paths() }] : [] }
      : { id: ID, pages, paths: paths(), removed: state.removed };
    return Promise.resolve(json({ status: 200, data }));
  }
  if (path.startsWith("/storage/v1/object/upload/sign/encartes/")) {
    return Promise.resolve(json({ url: path.replace("/storage/v1", "") + "?token=x" }));
  }
  if (path === "/storage/v1/object/list/encartes") {
    return Promise.resolve(json([...state.objects].map(([name, size]) => ({ name, metadata: { size } }))));
  }
  if (path === "/storage/v1/object/sign/encartes") {
    return Promise.resolve(json(body.paths.map((item: string) => ({ path: item, signedURL: `/object/sign/encartes/${item}?token=y` }))));
  }
  if (path === "/storage/v1/object/encartes" && init.method === "DELETE") { state.deleted.push(...body.prefixes); return Promise.resolve(json([])); }
  throw new Error(`Chamada inesperada: ${path}`);
};
await import("../supabase/functions/sr-relay/index.ts");
async function call(method: string, path: string, body?: unknown, headers: Record<string, string> = {}) {
  const pc = path.startsWith("desktop/");
  const response = await handler(new Request(`https://loja.supabase.co/functions/v1/sr-relay/v1/stores/${STORE}/v1/${path}`, {
    method, body: body ? JSON.stringify(body) : undefined,
    headers: { Authorization: `Bearer ${pc ? desktop : android}`, "Content-Type": "application/json",
      ...(pc ? { "X-SR-PC": "00000000-0000-0000-0000-000000000003" } : {}), ...headers },
  }));
  return { status: response.status, data: await response.json() };
}
function check(ok: unknown, label: string, found?: unknown) { if (!ok) throw new Error(`${label}: ${JSON.stringify(found)}`); console.log("ok", label); }
const page = (size: number) => ({ name: "01 Quinta Filé", type: "image/jpeg", size, width: 3375, height: 4219 });
let r = await call("POST", "desktop/flyers", { id: ID, title: "Quinta Filé", pages: [page(10), { ...page(20), type: "image/png" }] });
check(r.status === 200 && r.data.uploads.length === 2, "PC recebe um endereço por página", r);
check(r.data.uploads[1] === `https://loja.supabase.co/storage/v1/object/upload/sign/encartes/${STORE}/${ID}/02.png?token=x`, "endereço certo", r);
check(state.deleted.join() === "old/01.jpg", "apaga os arquivos antigos", state.deleted);
for (const bad of [{ pages: [] }, { pages: [page(0)] }, { pages: [page(99_000_000)] }, { pages: [{ ...page(1), type: "text/html" }] }, { id: "x" }, { title: "" }]) {
  r = await call("POST", "desktop/flyers", { id: ID, title: "T", pages: [page(1)], ...bad });
  check(r.status === 400, `recusa ${JSON.stringify(bad).slice(0, 40)}`, r);
}
await call("POST", "desktop/flyers", { id: ID, title: "Quinta Filé", pages: [page(10), { ...page(20), type: "image/png" }] });
state.objects.set("01.jpg", 10);
r = await call("POST", "desktop/flyers/ready", { id: ID });
check(r.status === 409 && !state.ready, "não publica pela metade", r);
state.objects.set("02.png", 19);
check((await call("POST", "desktop/flyers/ready", { id: ID })).status === 409, "não publica arquivo cortado");
state.objects.set("02.png", 20);
r = await call("POST", "desktop/flyers/ready", { id: ID });
check(r.status === 200 && state.ready, "publica completo", r);
check((await call("GET", "flyers")).status === 401, "celular sem conta não vê");
r = await call("GET", "flyers", undefined, { "X-SR-Session": session });
check(r.status === 200 && r.data.flyers[0].pages[0].url.endsWith("/01.jpg?token=y") && !("paths" in r.data.flyers[0]), "celular recebe os endereços", r);
state.session = false;
check((await call("GET", "flyers", undefined, { "X-SR-Session": session })).status === 401, "sessão encerrada não vê");
check((await call("POST", "desktop/flyers/delete", { id: ID })).status === 200 && state.deleted.length >= 3, "PC apaga");
