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

export async function call(method: string, path: string, body?: unknown, session = "", pc = PC) {
  const response = await handler(new Request(`https://loja.supabase.co/functions/v1/sr-relay/v1/stores/${STORE}/v1/${path}`, {
    method, body: body ? JSON.stringify(body) : undefined,
    headers: { Authorization: `Bearer ${path.startsWith("desktop/") ? desktop : android}`, "Content-Type": "application/json",
      ...(path.startsWith("desktop/") ? { "X-SR-PC": pc } : {}), ...(session ? { "X-SR-Session": session } : {}) },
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
check((await call("GET", "poster-requests")).status === 401 && (await call("GET", "poster-requests", undefined, tokens.dono)).data.orders.length === 0, "cada pessoa vê só os pedidos dela");
const mine = async () => (await call("GET", "poster-requests", undefined, tokens.caixa)).data.orders[0];
check((await mine()).status === "pending" && (await mine()).name === "Café 500 g" && (await mine()).copies === 1, "o pedido aparece na lista de quem pediu", await mine());
await call("POST", "desktop/ack", { ids: [order(1).id] });
check((await mine()).status === "delivered", "chegou ao PC");
check((await call("POST", "desktop/orders", { orders: [{ id: order(1).id, status: "rejected", note: "Preço errado" }] })).status === 200 && (await mine()).status === "rejected" && (await mine()).note === "Preço errado", "a recusa chega com o motivo");
await call("POST", "desktop/orders", { orders: [{ id: order(1).id, status: "sent" }, { id: order(9).id, status: "sent" }, { id: order(1).id, status: "sent" }] });
check((await mine()).status === "sent" && (await mine()).note === "" && (await mine()).status_at, "e a impressão também");
for (const bad of [[], [{ id: "x", status: "sent" }], "x"]) check((await call("POST", "desktop/orders", { orders: bad })).status === 400, "recusa aviso estragado");
await call("POST", "desktop/orders", { orders: [{ id: order(1).id, status: "inventado" }] });
check((await mine()).status === "sent", "situação desconhecida não muda nada");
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

// ---- Outro PC (Beta 1.49) ------------------------------------------------------------------
const SECOND = "00000000-0000-0000-0000-0000000000f3";
const there = (path: string, body: unknown, method = "POST") => call(method, `desktop/${path}`, body, "", SECOND);
r = await there("login", { username: "gestor", password: "1234", pc: "CAIXA-02" });
check(r.status === 403 && r.data.error.includes("Dono"), "PC novo pede um Dono", r);
check((await there("login", { username: "dono", password: "1234", pc: "x".repeat(61) })).status === 400, "nome de PC grande demais é recusado");
check((await there("login", { username: "dono", password: "1234", pc: "CAIXA-02" })).status === 200 && (await there("login", { username: "gestor", password: "1234" })).status === 200, "Dono autoriza e os outros entram");
r = await there("users", undefined, "GET");
check(r.data.pcs.length === 2 && r.data.pcs[1].name === "CAIXA-02" && r.data.pcs[1].mine && r.data.pcs[0].main, "a lista mostra os dois", r.data.pcs);
check((await there("sync", {})).status === 409 && (await there("pairing", { android: "Z".repeat(43), renew: true }, "PUT")).status === 409, "pedidos e celulares continuam com o principal");
check((await call("GET", "poster-catalog/wholesale", undefined, tokens.gestor)).status === 200, "o celular nem percebe");
check((await call("POST", "desktop/pcs/remove", { instance: SECOND, username: "gestor", password: "1234" })).status === 401, "Gestor não remove PC");
check((await call("POST", "desktop/pcs/remove", { instance: "x", username: "dono", password: "1234" })).status === 400, "identificador estranho é recusado");
check((await call("POST", "desktop/pcs/main", { instance: SECOND, username: "dono", password: "1234" })).status === 200 && (await there("sync", {})).status === 200 && (await call("POST", "desktop/sync", {})).status === 409, "troca o principal");
r = await there("pairing", { android: "Z".repeat(43) }, "PUT");
check(r.data.kept === true && (await call("GET", "poster-catalog/wholesale", undefined, tokens.gestor)).status === 200, "os celulares continuam ligados depois da troca", r);
check((await there("pcs/main", { instance: PC, username: "dono", password: "1234" })).status === 200 && (await call("PUT", "desktop/pairing", { android })).data.kept === undefined, "volta ao de antes");
check((await call("POST", "desktop/pcs/remove", { instance: SECOND, username: "dono", password: "1234" })).status === 200 && (await there("login", { username: "gestor", password: "1234" })).status === 403, "removido não entra mais");

// ---- A própria senha (Beta 1.23) ---------------------------------------------------------
await person("novata", "operator", { actor: "dono" });
const enter = (password: string) => call("POST", "desktop/login", { username: "novata", password });
const phone = await call("POST", "auth/login", { username: "novata", password: "1234", persistent: true });
r = await enter("1234");
check(r.data.given_pin === true, "conta nova entra com a senha que recebeu", r);
check((await call("POST", "desktop/pin", { username: "novata", password: "9999", new_password: "5678" })).status === 401, "sem a senha atual não troca");
for (const bad of ["12", "abcd", "1234"]) check((await call("POST", "desktop/pin", { username: "novata", password: "1234", new_password: bad })).status === 400, `recusa a senha ${bad}`);
check((await call("POST", "desktop/pin", { username: "novata", password: "1234" })).status === 400, "recusa sem senha nova");
r = await call("POST", "desktop/pin", { username: "Novata", password: "1234", new_password: "5678" });
check(r.status === 200 && (await enter("1234")).status === 401 && (await enter("5678")).data.given_pin === false, "troca, e só a nova vale", r);
check((await call("GET", "auth/session", undefined, phone.data.token)).status === 401, "o celular entra de novo com a senha nova");
check((await person("novata", "operator", { actor: "dono", password: "4321" })).status === 200 && (await enter("4321")).data.given_pin === true, "quem cuida das contas redefine quando a pessoa perde a senha");
check((await call("POST", "desktop/pin", { username: "novata", password: "4321", keep: true })).status === 200 && (await enter("4321")).data.given_pin === false, "ficar com a senha não pergunta de novo");
check((await call("POST", "desktop/users", { username: "novata", display_name: "Novata Silva", role: "operator", actor: "dono" })).status === 200 && (await enter("4321")).data.given_pin === false, "mudar o nome não mexe na senha");
check((await call("GET", "log", undefined, (await call("POST", "auth/login", { username: "dono", password: "1234" })).data.token)).data.log.some((row: { action: string }) => row.action === "pin_changed"), "a troca fica no registro");
for (let turn = 0; turn < 5; turn++) await call("POST", "desktop/pin", { username: "novata", password: "0000", new_password: "5678" });
check((await enter("4321")).status === 401, "cinco erros bloqueiam por 15 minutos");
sql(`delete from public.sr_relay_users where store_id = '${STORE}' and username = 'novata'`);

// ---- Encarte pelo celular ------------------------------------------------------------------------
const sheet = { name: "Quinta.xlsx", type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", size: 5 };
const uuid = (n: number) => `80000000-0000-0000-0000-00000000000${n}`;
const ask = (n: number, extra = {}) => ({ id: uuid(n), kind: "flyer", title: "Quinta Filé 17/12", params: { campaign_id: "quinta-file", city: "santa-juliana", date: "17/12/2026" }, file: sheet, ...extra });
check((await call("POST", "jobs", ask(1))).status === 401 && (await call("POST", "jobs", ask(1), tokens.social)).status === 403, "só quem cria encarte pede encarte");
for (const bad of [{ kind: "foguete" }, { file: { ...sheet, type: "text/html" } }, { file: { ...sheet, size: 99_000_000 } }, { params: {} }, { title: "" }, { id: "x" }]) {
  check((await call("POST", "jobs", ask(1, bad), tokens.arte)).status === 400, `recusa ${JSON.stringify(bad).slice(0, 40)}`);
}
r = await call("GET", "jobs/options", undefined, tokens.arte);
check(r.status === 200 && r.data.online === false, "PC ainda não apareceu", r);
r = await call("POST", "desktop/jobs", { options: { campaigns: [{ id: "quinta-file", name: "Quinta Filé" }] } });
check(r.status === 200 && r.data.job === null, "PC sem nada para fazer", r);
r = await call("GET", "jobs/options", undefined, tokens.arte);
check(r.data.online && r.data.campaigns[0].id === "quinta-file", "celular sabe que o PC está ligado e o que ele monta", r);
r = await call("POST", "jobs", ask(1), tokens.arte);
check(r.status === 200 && r.data.upload.includes(`/pedidos/${STORE}/${uuid(1)}/arquivo.xlsx`), "recebe o endereço da planilha", r);
check((await call("POST", "jobs/ready", { id: uuid(1) }, tokens.arte)).status === 409, "sem a planilha não entra na fila");
files.set(`pedidos/${STORE}/${uuid(1)}/arquivo.xlsx`, new Uint8Array(5));
check((await call("POST", "jobs/ready", { id: uuid(1) }, tokens.gestor)).status === 404, "ninguém mexe no pedido do outro");
check((await call("POST", "jobs/ready", { id: uuid(1) }, tokens.arte)).data.status === "queued", "entra na fila");
check((await call("POST", "jobs", ask(1), tokens.arte)).data.status === "queued" && (await call("POST", "jobs", ask(1, { title: "x", params: { campaign_id: "outra" } }), tokens.arte)).status === 409, "repetir o envio não duplica");
r = await call("POST", "desktop/jobs", {});
check(r.data.job.id === uuid(1) && r.data.job.username === "arte" && r.data.job.approved === false && r.data.job.url.includes("token=y") && !("path" in r.data.job), "PC pega o pedido", r);
check((await call("POST", "desktop/jobs", {})).data.job === null, "e não pega duas vezes");
check((await call("POST", "desktop/jobs/alive", {})).status === 200, "PC avisa que continua ligado");
const flyerPage = { name: "01", type: "image/jpeg", size: 3, width: 10, height: 10 };
r = await call("POST", "desktop/flyers", { id: uuid(5), title: "Quinta Filé", pages: [flyerPage], status: "pending", author: "arte", author_name: "Arte" });
files.set(`encartes/${STORE}/${uuid(5)}/01.jpg`, new Uint8Array(3));
check(r.status === 200 && (await call("POST", "desktop/flyers/ready", { id: uuid(5) })).status === 200, "PC manda o encarte para aprovar", r);
check((await call("POST", "desktop/jobs/update", { id: uuid(1), status: "done", flyer_id: uuid(5) })).data.status === "done" && ![...files.keys()].some((name) => name.startsWith("pedidos/")), "termina e apaga a planilha");
r = await call("GET", "jobs", undefined, tokens.arte);
check(r.data.jobs.length === 1 && r.data.jobs[0].flyer_id === uuid(5) && r.data.jobs[0].mine, "quem pediu acompanha", r);

// ---- Aprovação --------------------------------------------------------------------------------------
const seen = async (who: string, path = "flyers/all") => (await call("GET", path, undefined, tokens[who])).data.flyers.map((f: { id: string }) => f.id);
check(!(await seen("social")).includes(uuid(5)) && !(await seen("social", "flyers")).includes(uuid(5)) && !(await seen("gestor", "flyers")).includes(uuid(5)), "sem aprovar, não aparece para compartilhar");
check((await seen("arte")).includes(uuid(5)) && (await seen("gestor")).includes(uuid(5)), "quem fez e quem aprova veem");
check((await call("POST", "flyers/decide", { id: uuid(5), decision: "approved" }, tokens.arte)).status === 403, "quem fez não aprova o próprio");
check((await call("POST", "flyers/decide", { id: uuid(5), decision: "returned" }, tokens.gestor)).status === 400, "devolver pede o motivo");
r = await call("POST", "flyers/decide", { id: uuid(5), decision: "approved", note: "Ficou ótimo" }, tokens.gestor);
check(r.status === 200 && (await seen("social")).includes(uuid(5)) && (await seen("social", "flyers")).includes(uuid(5)), "aprovado aparece para todos", r);
r = await call("POST", "flyers/decide", { id: uuid(5), decision: "returned", note: "x" }, tokens.dono);
check(r.status === 409 && r.data.error.includes("gestor"), "a decisão é uma só", r);
check((await call("GET", "log", undefined, tokens.gestor)).data.log.slice(0, 3).some((row: { action: string }) => row.action === "flyer_approved"), "a aprovação fica no registro");

// ---- Foto, cancelar e PC que fechou no meio --------------------------------------------------------------
const photo = { id: uuid(2), kind: "photo", title: "Café 500 g", params: { name: "Café 500 g", code: "789" }, file: { name: "foto.jpg", type: "image/jpeg", size: 4 } };
check((await call("POST", "jobs", photo, tokens.arte)).status === 200, "manda foto");
files.set(`pedidos/${STORE}/${uuid(2)}/arquivo.jpg`, new Uint8Array(4));
await call("POST", "jobs/ready", { id: uuid(2) }, tokens.arte);
check((await call("POST", "desktop/jobs", {})).data.job.params.white === true, "PC recebe a foto");
check((await call("POST", "jobs/cancel", { id: uuid(2) }, tokens.arte)).data.status === "canceled" && (await call("POST", "desktop/jobs/update", { id: uuid(2), status: "done" })).data.status === "canceled", "cancelado continua cancelado");
await call("POST", "jobs", { ...photo, id: uuid(3) }, tokens.gestor);
files.set(`pedidos/${STORE}/${uuid(3)}/arquivo.jpg`, new Uint8Array(4));
await call("POST", "jobs/ready", { id: uuid(3) }, tokens.gestor);
for (let turn = 1; turn <= 3; turn++) {
  check((await call("POST", "desktop/jobs", { fresh: turn === 2 })).data.job?.approved === true, `tentativa ${turn}`);
  if (turn !== 1) sql(`update public.sr_relay_jobs set updated_at = now() - interval '21 minutes' where id = '${uuid(3)}'`);
}
check((await call("POST", "desktop/jobs", {})).data.job === null && (await call("GET", "jobs", undefined, tokens.gestor)).data.jobs.find((j: { id: string }) => j.id === uuid(3)).status === "failed", "três paradas viram aviso");

// ---- Aplicativo antigo, sem conta -----------------------------------------------------------------
check((await call("POST", "poster-requests", order(3))).status === 201, "sem conta passa enquanto a loja deixa");
check((await call("POST", "desktop/settings", { require_account: true })).status === 200, "PC exige conta");
check((await call("POST", "poster-requests", order(4))).status === 401 && (await call("GET", "poster-catalog/wholesale")).status === 401, "sem conta não passa mais");
check((await call("POST", "desktop/users/disable", { username: "social", actor: "dono" })).status === 200, "desativa");
check((await call("GET", "flyers", undefined, tokens.social)).status === 401, "conta desativada perde o acesso na hora");
