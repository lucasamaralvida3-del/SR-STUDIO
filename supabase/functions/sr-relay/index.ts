const TOKEN = /^[A-Za-z0-9_-]{43}$/;
const UUID = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const ITEM = /^[0-9a-f]{24}$/;
const ROUTE = /(?:^|\/)v1\/stores\/([0-9a-f]{24})\/v1\/(.+)$/;

const operations: Record<string, string> = {
  "GET poster-catalog/promotions": "catalog_promotions",
  "GET poster-catalog/wholesale": "catalog_wholesale",
  "POST poster-requests": "submit",
  "PUT desktop/pairing": "desktop_pair",
  "POST desktop/sync": "desktop_sync",
  "POST desktop/ack": "desktop_ack",
  "GET desktop/users": "desktop_users",
  "POST desktop/users": "desktop_user_upsert",
  "POST desktop/users/disable": "desktop_user_disable",
  "POST auth/login": "login",
  "POST auth/logout": "logout",
  "GET auth/session": "session_check",
};

function reply(status: number, data: unknown) {
  return Response.json(data, { status, headers: { "Cache-Control": "no-store" } });
}

async function hash(value: string) {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return Array.from(new Uint8Array(bytes), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

function record(value: unknown): Record<string, unknown> {
  if (value === null || typeof value !== "object" || Array.isArray(value)) throw new Error("Dados inválidos.");
  return value as Record<string, unknown>;
}

function text(value: unknown, length: number, label: string, required = false) {
  if (typeof value !== "string") throw new Error(`Confira o campo ${label}.`);
  const clean = value.trim();
  if (clean.length > length || (required && !clean) || /[\p{C}\p{Zl}\p{Zp}]/u.test(clean)) {
    throw new Error(`Confira o campo ${label}.`);
  }
  return clean;
}

function price(value: unknown, label: string, required = true) {
  const input = text(value, 10, label, required);
  if (!input) return "";
  if (!/^[0-9]{1,6}([.,][0-9]{1,2})?$/.test(input)) throw new Error(`Confira o ${label}.`);
  const result = Number(input.replace(",", "."));
  if (result <= 0) throw new Error(`Confira o ${label}.`);
  return result.toFixed(2);
}

function order(body: Record<string, unknown>) {
  const id = text(body.id, 36, "protocolo", true).toLowerCase();
  if (!UUID.test(id)) throw new Error("Identificador da solicitação inválido.");
  const requester = text(body.requester, 60, "solicitante", true);
  if ("items" in body) {
    if (!Array.isArray(body.items) || !body.items.length) throw new Error("Selecione pelo menos um produto.");
    const unique = new Set<string>();
    const items = body.items.map((value) => {
      const item = record(value);
      const id = text(item.id, 24, "produto", true);
      const copies = item.copies;
      if (!ITEM.test(id) || unique.has(id)) throw new Error("Seleção de cartaz inválida ou repetida.");
      if (typeof copies !== "number" || !Number.isInteger(copies) || copies < 1 || copies > 100) {
        throw new Error("Informe uma quantidade de 1 a 100 cartazes por produto.");
      }
      unique.add(id);
      return { id, copies };
    });
    return { id, requester, items };
  }

  const kind = text(body.kind, 12, "tipo", true);
  const unit = text(body.unit, 2, "unidade", true);
  if (!["promotion", "club", "wholesale"].includes(kind) || !["UN", "KG"].includes(unit)) {
    throw new Error("Confira o tipo e a unidade do cartaz.");
  }
  const form = {
    id, requester, kind, unit,
    name: text(body.name, 120, "produto", true),
    code: text(body.code ?? "", 30, "código"),
    price: price(body.price, "preço principal"),
  };
  if (kind === "wholesale") {
    const quantity = text(body.quantity, 6, "quantidade mínima", true).replace(".", ",");
    const pattern = unit === "KG" ? /^[0-9]{1,3}(,[0-9]{1,2})?$/ : /^[0-9]{1,6}$/;
    if (!pattern.test(quantity) || Number(quantity.replace(",", ".")) <= 0) {
      throw new Error("Confira a quantidade mínima.");
    }
    return { ...form, quantity, secondary_price: price(body.secondary_price, "preço de atacado") };
  }
  const promo = {
    ...form,
    campaign: text(body.campaign ?? "", 60, "campanha"),
    validity: text(body.validity ?? "", 60, "validade"),
    limit: text(body.limit ?? "", 30, "limite por CPF"),
  };
  return kind === "club" ? promo : {
    ...promo, secondary_price: price(body.secondary_price ?? "", "preço Clube", false),
  };
}

async function readBody(req: Request, maximum: number) {
  if (req.headers.get("content-type")?.split(";")[0].trim() !== "application/json") {
    return reply(415, { error: "Formato da solicitação inválido." });
  }
  const reader = req.body?.getReader();
  if (!reader) throw new Error("Solicitação vazia.");
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let length = 0;
  let text = "";
  while (true) {
    const part = await reader.read();
    if (part.done) break;
    length += part.value.byteLength;
    if (length > maximum) {
      await reader.cancel();
      return reply(413, { error: "Solicitação muito grande." });
    }
    text += decoder.decode(part.value, { stream: true });
  }
  return record(JSON.parse(text + decoder.decode()));
}

function checkedCatalog(value: unknown) {
  if (!Array.isArray(value)) throw new Error("Catálogo inválido.");
  const unique = new Set<string>();
  for (const raw of value) {
    const item = record(raw);
    const view = record(item.public);
    const product = record(item.product);
    const id = text(item.id, 24, "cartaz", true);
    if (!ITEM.test(id) || unique.has(id) || id !== view.id || product.image_path !== "") {
      throw new Error("Catálogo inválido.");
    }
    unique.add(id);
    if (item.kind === "wholesale" && item.bounds === null) continue;
    if (item.kind !== "promotion" || !Array.isArray(item.bounds) || item.bounds.length !== 2 ||
      item.bounds.some((date) => typeof date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(date)) ||
      item.bounds[0] > item.bounds[1] || typeof item.group !== "string" || !ITEM.test(item.group)) {
      throw new Error("Validade de promoção inválida.");
    }
  }
  return value;
}

Deno.serve(async (req) => {
  const path = new URL(req.url).pathname;
  if (req.method === "GET" && path.endsWith("/health")) return reply(200, { status: "ok" });
  const route = ROUTE.exec(path);
  const op = route && operations[`${req.method} ${route[2]}`];
  if (!route || !op) return reply(404, { error: "Endereço inválido." });
  const token = req.headers.get("authorization")?.match(/^Bearer ([A-Za-z0-9_-]{43})$/)?.[1];
  if (!token) return reply(401, { error: "Conexão HTTPS inválida ou expirada." });
  const instance = op.startsWith("desktop_") ? req.headers.get("x-sr-pc") : null;
  if (op.startsWith("desktop_") && (!instance || !UUID.test(instance))) {
    return reply(400, { error: "Identificador do PC inválido." });
  }
  let data: Record<string, unknown> | ReturnType<typeof order> = {};
  let loginToken = "";
  try {
    if (req.method !== "GET") {
      const body = await readBody(req, op === "desktop_sync" ? 16 * 1024 * 1024 : 512 * 1024);
      if (body instanceof Response) return body;
      if (op === "submit") data = order(body);
      if (op === "desktop_sync" && "catalog" in body) data = { catalog: checkedCatalog(body.catalog) };
      if (op === "desktop_pair") {
        if (typeof body.android !== "string" || !TOKEN.test(body.android)) throw new Error("Código Android inválido.");
        data = { android_hash: await hash(body.android) };
      }
      if (op === "desktop_user_upsert") {
        data = {
          username: text(body.username, 40, "usuário", true).toLowerCase(),
          display_name: text(body.display_name, 80, "nome", true),
          role: text(body.role, 8, "perfil", true),
          password: text(body.password, 128, "senha", true),
        };
        if (!/^[a-z0-9._-]{3,40}$/.test(data.username as string) ||
            !["manager", "operator"].includes(data.role as string) ||
            !/^[0-9]{4,72}$/.test(data.password as string)) {
          throw new Error("Confira usuário, perfil e PIN numérico de 4 a 72 dígitos.");
        }
      }
      if (op === "desktop_user_disable") {
        data = { username: text(body.username, 40, "usuário", true).toLowerCase() };
      }
      if (op === "login") {
        const username = text(body.username, 40, "usuário", true).toLowerCase();
        const password = text(body.password, 128, "senha", true);
        loginToken = btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(32))))
          .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
        data = { username, password, token_hash: await hash(loginToken), persistent: body.persistent === true };
      }
      if (op === "desktop_ack") {
        if (!Array.isArray(body.ids) || body.ids.length > 50 || body.ids.some((id) => typeof id !== "string" || !UUID.test(id))) {
          throw new Error("Confirmações inválidas.");
        }
        data = { ids: body.ids };
      }
    }
  } catch (error) {
    return reply(400, { error: error instanceof Error ? error.message : "Confira os dados da solicitação." });
  }
  try {
    const secret = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
    const rpc = async (operation: string, body: Record<string, unknown>) => {
      const response = await fetch(`${Deno.env.get("SUPABASE_URL")}/rest/v1/rpc/sr_relay_user_call`, {
        method: "POST",
        headers: { "Content-Type": "application/json", apikey: secret, Authorization: `Bearer ${secret}` },
        body: JSON.stringify({ p_store: route[1], p_hash: await hash(token), p_instance: instance,
          p_op: operation, p_body: body }),
      });
      if (!response.ok) throw new Error("Autenticação indisponível.");
      return await response.json();
    };
    if (op === "logout" || op === "session_check") {
      const sessionToken = req.headers.get("x-sr-session");
      if (!sessionToken || !TOKEN.test(sessionToken)) return reply(401, { error: "Sessão inválida." });
      const result = await rpc(op, { token_hash: await hash(sessionToken) });
      return reply(result.status, result.data);
    }
    if (op === "login" || op === "desktop_users" || op === "desktop_user_upsert" || op === "desktop_user_disable") {
      const result = await rpc(op, data);
      return reply(result.status, op === "login" && result.status === 200
        ? { ...result.data, token: loginToken } : result.data);
    }
    const sessionToken = req.headers.get("x-sr-session");
    if (sessionToken && !op.startsWith("desktop_")) {
      if (!TOKEN.test(sessionToken)) return reply(401, { error: "Sessão inválida." });
      const session = await rpc("session_check", { token_hash: await hash(sessionToken) });
      if (session.status !== 200) return reply(session.status, session.data);
      if (op === "submit") data = { ...data, username: session.data.username,
        requester: session.data.display_name };
    }
    const response = await fetch(`${Deno.env.get("SUPABASE_URL")}/rest/v1/rpc/sr_relay_call`, {
      method: "POST",
      headers: { "Content-Type": "application/json", apikey: secret, Authorization: `Bearer ${secret}` },
      body: JSON.stringify({ p_store: route[1], p_hash: await hash(token), p_instance: instance, p_op: op, p_body: data }),
    });
    if (response.ok) {
      const result = await response.json();
      return reply(result.status, result.data);
    }
    console.error("sr-relay RPC", response.status);
  } catch {
    console.error("sr-relay RPC indisponível");
  }
  return reply(503, { error: "Fila HTTPS temporariamente indisponível." });
});
