// A função sr-relay de verdade falando com um Postgres de verdade (só o Storage é simulado).
// Uso: RELAY_DB="host=... dbname=... user=..." node --experimental-strip-types tools/test_sr_relay_e2e.ts
import { execFileSync } from "node:child_process";
const DB = process.env.RELAY_DB;
if (!DB) throw new Error("Defina RELAY_DB com um banco de teste já migrado.");
const STORE = "0000000000000000000000e2", PC = "00000000-0000-0000-0000-0000000000e2";
const desktop = "D".repeat(43), android = "A".repeat(43);
// deno-lint-ignore no-explicit-any
const g = globalThis as any;
let handler: (req: Request) => Promise<Response>;
export const files = new Map<string, Uint8Array>();
const env = { SUPABASE_URL: "https://loja.supabase.co", SUPABASE_SERVICE_ROLE_KEY: "segredo" } as Record<string, string>;
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
const quote = (value: unknown) => value === null || value === undefined ? "null" : `'${String(value).replaceAll("'", "''")}'`;
export const sql = (query: string) => execFileSync("psql", [DB, "-v", "ON_ERROR_STOP=1", "-Atqc", query], { encoding: "utf8" }).trim();
const hash = async (value: string) => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value))),
  (byte) => byte.toString(16).padStart(2, "0")).join("");

g.Deno = { env: { get: (name: string) => env[name] }, serve: (fn: typeof handler) => { handler = fn; } };
g.fetch = (url: string, init: { body: string; method: string }) => {
  const path = url.replace(env.SUPABASE_URL, ""), body = JSON.parse(init?.body || "{}");
  const call = /^\/rest\/v1\/rpc\/(sr_relay_\w+)$/.exec(path)?.[1];
  if (call) {
    const raw = sql(`set role service_role; select public.${call}(${quote(body.p_store)}, ${quote(body.p_hash)}, ${quote(body.p_instance)}, ${quote(body.p_op)}, ${quote(JSON.stringify(body.p_body))}::jsonb)`);
    return Promise.resolve(json(JSON.parse(raw)));
  }
  const upload = /^\/storage\/v1\/object\/upload\/sign\/(\w+)\/(.+)$/.exec(path);
  if (upload) return Promise.resolve(json({ url: `/object/upload/sign/${upload[1]}/${upload[2]}?token=x` }));
  const list = /^\/storage\/v1\/object\/list\/(\w+)$/.exec(path);
  if (list) {
    const start = `${list[1]}/${body.prefix}/`;
    return Promise.resolve(json([...files].filter(([name]) => name.startsWith(start)).map(([name, data]) => ({ name: name.slice(start.length), metadata: { size: data.length } }))));
  }
  const sign = /^\/storage\/v1\/object\/sign\/(\w+)$/.exec(path);
  if (sign) return Promise.resolve(json(body.paths.map((item: string) => ({ path: item, signedURL: `/object/sign/${sign[1]}/${item}?token=y` }))));
  const gone = /^\/storage\/v1\/object\/(\w+)$/.exec(path);
  if (gone && init.method === "DELETE") { for (const item of body.prefixes) files.delete(`${gone[1]}/${item}`); return Promise.resolve(json([])); }
  throw new Error(`Chamada inesperada: ${init?.method} ${path}`);
};
await import("../supabase/functions/sr-relay/index.ts");

export async function call(method: string, path: string, body?: unknown, session = "") {
  const response = await handler(new Request(`https://loja.supabase.co/functions/v1/sr-relay/v1/stores/${STORE}/v1/${path}`, {
    method, body: body ? JSON.stringify(body) : undefined,
    headers: { Authorization: `Bearer ${path.startsWith("desktop/") ? desktop : android}`, "Content-Type": "application/json",
      ...(path.startsWith("desktop/") ? { "X-SR-PC": PC } : {}), ...(session ? { "X-SR-Session": session } : {}) },
  }));
  return { status: response.status, data: await response.json() };
}
export function check(ok: unknown, label: string, found?: unknown) {
  if (!ok) throw new Error(`${label}: ${JSON.stringify(found)}`);
  console.log("ok", label);
}
sql(`delete from public.sr_relay_orders where store_id = '${STORE}'; delete from public.sr_relay_stores where id = '${STORE}';
     insert into public.sr_relay_stores(id, desktop_hash, android_hash, instance) values ('${STORE}', '${await hash(desktop)}', '${await hash(android)}', '${PC}')`);

// ---- Contas e níveis -------------------------------------------------------------------
const person = (username: string, role: string, extra = {}) => call("POST", "desktop/users", { username, display_name: username, role, password: "1234", actor: "", ...extra });
for (const [name, role] of [["dono", "owner"], ["gestor", "manager"], ["arte", "designer"], ["social", "publisher"], ["caixa", "operator"]]) {
  const made = await person(name, role);
  check(made.status === 200, `cria ${role}`, made);
}
for (const bad of [{ role: "chefe" }, { password: "12" }, { grants: { foguete: true } }, { grants: { prices: "sim" } }, { grants: [] }]) {
  const r = await person("outro", "operator", bad);
  check(r.status === 400, `recusa ${JSON.stringify(bad)}`, r);
}
const tokens: Record<string, string> = {};
for (const name of ["dono", "gestor", "arte", "social", "caixa"]) {
  const r = await call("POST", "auth/login", { username: name, password: "1234", persistent: true });
  check(r.status === 200 && r.data.permissions.posters, `${name} entra`, r);
  tokens[name] = r.data.token;
}
const order = (id: number) => ({ id: `70000000-0000-0000-0000-00000000000${id}`, requester: "x", kind: "club", unit: "UN", name: "Café 500 g", price: "9,90" });
check((await call("POST", "poster-requests", order(1), tokens.caixa)).status === 201, "Operador pede cartaz");
check((await call("GET", "flyers", undefined, tokens.caixa)).status === 403, "Operador não vê encarte");
check((await call("GET", "flyers", undefined, tokens.social)).status === 200, "Divulgação vê encarte");
let r = await call("POST", "desktop/users", { username: "caixa", display_name: "Caixa", role: "operator", grants: { flyers_view: true, posters: false } });
check(r.status === 200, "muda permissões sem PIN", r);
check((await call("GET", "flyers", undefined, tokens.caixa)).status === 200, "exceção da pessoa vale na hora");
check((await call("POST", "poster-requests", order(2), tokens.caixa)).status === 403, "e o que foi desligado também");
check((await call("GET", "poster-catalog/promotions", undefined, tokens.caixa)).status === 403, "catálogo fechado para quem não pede cartaz");

// ---- Registro ------------------------------------------------------------------------------
check((await call("GET", "log")).status === 401 && (await call("GET", "log", undefined, tokens.arte)).status === 403, "registro fechado para os outros níveis");
check((await call("POST", "desktop/log", { events: [{ action: "price_changed", username: "gestor", display_name: "Gestor", detail: "Acém: 12,89 para 11,90" }] })).status === 200, "PC anota");
check((await call("POST", "desktop/log", { events: [{ action: "DROP TABLE" }] })).status === 400, "anotação estranha é recusada");
r = await call("GET", "log", undefined, tokens.gestor);
check(r.status === 200 && r.data.log[0].detail === "Acém: 12,89 para 11,90" && r.data.log.some((row: { action: string; username: string }) => row.action === "poster_request" && row.username === "caixa"), "Gestor vê quem fez o quê", r);
check(!(await call("GET", `log?before=${r.data.log[0].id}`, undefined, tokens.gestor)).data.log.some((row: { id: number }) => row.id >= r.data.log[0].id), "registro tem páginas");

// ---- PC ---------------------------------------------------------------------------------------
r = await call("POST", "desktop/login", { username: "Gestor", password: "1234" });
check(r.status === 200 && r.data.permissions.approve && !r.data.permissions.users && !("token" in r.data), "entra no PC com o mesmo PIN", r);
check((await call("POST", "desktop/login", { username: "gestor", password: "9999" })).status === 401, "PIN errado não entra");
check((await call("POST", "desktop/users/disable", { username: "dono" })).status === 409, "a loja não fica sem Dono");

// ---- Aplicativo antigo, sem conta -----------------------------------------------------------------
check((await call("POST", "poster-requests", order(3))).status === 201, "sem conta passa enquanto a loja deixa");
check((await call("POST", "desktop/settings", { require_account: true })).status === 200, "PC exige conta");
check((await call("POST", "poster-requests", order(4))).status === 401 && (await call("GET", "poster-catalog/wholesale")).status === 401, "sem conta não passa mais");
check((await call("POST", "desktop/users/disable", { username: "social", actor: "dono" })).status === 200, "desativa");
check((await call("GET", "flyers", undefined, tokens.social)).status === 401, "conta desativada perde o acesso na hora");
