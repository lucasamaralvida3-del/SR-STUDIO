const TOKEN = /^[A-Za-z0-9_-]{43}$/;
const UUID = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const ITEM = /^[0-9a-f]{24}$/;
const ROUTE = /(?:^|\/)v1\/stores\/([0-9a-f]{24})\/v1\/(.+)$/;

const operations: Record<string, string> = {
  "GET poster-catalog/promotions": "catalog_promotions",
  "GET poster-catalog/wholesale": "catalog_wholesale",
  "POST poster-requests": "submit",
  "GET poster-requests": "my_orders",
  "PUT desktop/pairing": "desktop_pair",
  "POST desktop/sync": "desktop_sync",
  "POST desktop/ack": "desktop_ack",
  "POST desktop/orders": "desktop_order_status",
  "GET desktop/users": "desktop_users",
  "POST desktop/users": "desktop_user_upsert",
  "POST desktop/users/disable": "desktop_user_disable",
  "POST desktop/login": "desktop_login",
  "POST desktop/pin": "desktop_pin",
  "POST desktop/pcs/remove": "desktop_pc_remove",
  "POST desktop/pcs/main": "desktop_pc_main",
  "POST desktop/settings": "desktop_settings",
  "POST desktop/log": "desktop_log",
  "POST desktop/log/list": "desktop_log_list",
  "GET log": "log",
  "POST auth/login": "login",
  "POST auth/logout": "logout",
  "GET auth/session": "session_check",
  "GET flyers": "flyers",
  "POST desktop/flyers": "desktop_flyer_create",
  "POST desktop/flyers/ready": "desktop_flyer_ready",
  "POST desktop/flyers/delete": "desktop_flyer_delete",
  "GET flyers/all": "flyers_all",
  "POST flyers/decide": "flyer_decide",
  "GET jobs": "jobs",
  "GET jobs/options": "job_options",
  "POST jobs": "job_create",
  "POST jobs/ready": "job_ready",
  "POST jobs/cancel": "job_cancel",
  "POST desktop/jobs": "desktop_jobs",
  "POST desktop/jobs/update": "desktop_job_update",
  "POST desktop/jobs/alive": "desktop_job_alive",
};
const ROLES = ["operator", "publisher", "designer", "manager", "owner"];
const GRANTS = ["posters", "flyers_view", "flyers_make", "prices", "approve", "log", "users"];
// O que cada pedido do aplicativo exige. Quem decide é o servidor; esconder o botão no celular é só conforto.
const NEEDS: Record<string, string> = {
  submit: "posters", my_orders: "posters", catalog_promotions: "posters", catalog_wholesale: "posters", flyers: "flyers_view",
};
const FLYER_BUCKET = "encartes";
const FLYER_PAGE_BYTES = 15 * 1024 * 1024;
const JOB_BUCKET = "pedidos";
const JOB_FILES: Record<string, Record<string, string>> = {
  flyer: {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.ms-excel.sheet.macroenabled.12": "xlsm",
  },
  photo: { "image/jpeg": "jpg", "image/png": "png" },
};
// Estes exigem a conta; a permissão de cada um é conferida no banco.
const JOB_OPS = ["flyers_all", "flyer_decide", "jobs", "job_options", "job_create", "job_ready", "job_cancel"];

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

function account(body: Record<string, unknown>) {
  const data: Record<string, unknown> = {
    username: text(body.username, 40, "usuário", true).toLowerCase(),
    display_name: text(body.display_name, 80, "nome", true),
    role: text(body.role, 10, "perfil", true),
    actor: text(body.actor ?? "", 40, "autor"),
  };
  // Sem PIN, a conta que já existe continua com o dela.
  if (body.password !== undefined && body.password !== "") data.password = text(body.password, 128, "senha", true);
  if (!/^[a-z0-9._-]{3,40}$/.test(data.username as string) || !ROLES.includes(data.role as string) ||
      ("password" in data && !/^[0-9]{4,72}$/.test(data.password as string))) {
    throw new Error("Confira usuário, perfil e PIN numérico de 4 a 72 dígitos.");
  }
  const grants = record(body.grants ?? {});
  for (const [key, value] of Object.entries(grants)) {
    if (!GRANTS.includes(key) || typeof value !== "boolean") throw new Error("Permissão inválida.");
  }
  data.grants = grants;
  return data;
}

function events(value: unknown) {
  if (!Array.isArray(value) || !value.length || value.length > 100) throw new Error("Registro inválido.");
  return value.map((raw) => {
    const item = record(raw);
    const action = text(item.action, 30, "ação", true);
    if (!/^[a-z_]{2,30}$/.test(action)) throw new Error("Registro inválido.");
    return {
      action, username: text(item.username ?? "", 40, "autor"), display_name: text(item.display_name ?? "", 80, "autor"),
      detail: text(item.detail ?? "", 300, "detalhe"),
    };
  });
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

function flyer(body: Record<string, unknown>) {
  const id = text(body.id, 36, "encarte", true).toLowerCase();
  if (!UUID.test(id)) throw new Error("Identificador do encarte inválido.");
  const title = text(body.title, 120, "nome do encarte", true);
  if (!Array.isArray(body.pages) || !body.pages.length || body.pages.length > 60) {
    throw new Error("Envie de 1 a 60 páginas por vez.");
  }
  const integer = (value: unknown, maximum: number) => {
    if (typeof value !== "number" || !Number.isInteger(value) || value < 1 || value > maximum) {
      throw new Error("Página do encarte inválida.");
    }
    return value;
  };
  const pages = body.pages.map((value, index) => {
    const page = record(value);
    const type = text(page.type, 10, "formato", true);
    if (type !== "image/jpeg" && type !== "image/png") throw new Error("Use páginas em JPG ou PNG.");
    return {
      name: text(page.name, 90, "nome da página", true),
      type,
      size: integer(page.size, FLYER_PAGE_BYTES),
      width: integer(page.width, 20000),
      height: integer(page.height, 20000),
      file: `${String(index + 1).padStart(2, "0")}.${type === "image/png" ? "png" : "jpg"}`,
    };
  });
  const status = body.status === undefined ? "approved" : text(body.status, 10, "situação", true);
  if (!["approved", "pending"].includes(status)) throw new Error("Situação do encarte inválida.");
  return { id, title, pages, status, author: text(body.author ?? "", 40, "autor"), author_name: text(body.author_name ?? "", 80, "autor") };
}

function job(body: Record<string, unknown>) {
  const id = text(body.id, 36, "pedido", true).toLowerCase();
  if (!UUID.test(id)) throw new Error("Identificador do pedido inválido.");
  const kind = text(body.kind, 10, "tipo", true);
  const kinds = JOB_FILES[kind];
  if (!kinds) throw new Error("Tipo de pedido desconhecido.");
  const given = record(body.params ?? {});
  const params: Record<string, unknown> = kind === "photo"
    ? { name: text(given.name, 120, "produto", true), code: text(given.code ?? "", 30, "código"), white: given.white !== false }
    : {
      campaign_id: text(given.campaign_id, 80, "campanha", true), city: text(given.city ?? "", 60, "cidade"),
      date: text(given.date ?? "", 60, "validade"), model: text(given.model ?? "original", 20, "modelo", true),
      sections: given.sections === true, note: text(given.note ?? "", 200, "recado"),
    };
  const sent = record(body.file);
  const type = text(sent.type, 80, "arquivo", true).toLowerCase();
  if (!kinds[type]) throw new Error(kind === "photo" ? "Mande a foto em JPG ou PNG." : "Mande a planilha em Excel (.xlsx).");
  if (typeof sent.size !== "number" || !Number.isInteger(sent.size) || sent.size < 1 || sent.size > FLYER_PAGE_BYTES) {
    throw new Error("O arquivo passa de 15 MB.");
  }
  return {
    id, kind, title: text(body.title, 120, "título", true), params,
    file: { name: text(sent.name, 120, "arquivo", true), type, size: sent.size, file: `arquivo.${kinds[type]}` },
  };
}

async function storage(path: string, method: string, secret: string, body: unknown) {
  return await fetch(`${Deno.env.get("SUPABASE_URL")}/storage/v1/${path}`, {
    method,
    headers: { "Content-Type": "application/json", apikey: secret, Authorization: `Bearer ${secret}` },
    body: JSON.stringify(body),
  });
}

/** Endereço para mandar um arquivo direto para a área privada. */
async function uploadLink(bucket: string, path: string, secret: string) {
  const base = `${Deno.env.get("SUPABASE_URL")}/storage/v1`;
  const response = await fetch(`${base}/object/upload/sign/${bucket}/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", apikey: secret, Authorization: `Bearer ${secret}`, "x-upsert": "true" },
    body: "{}",
  });
  if (!response.ok) throw new Error("Área de arquivos indisponível.");
  return base + (await response.json()).url;
}

// deno-lint-ignore no-explicit-any
async function jobs(op: string, secret: string, call: (op: string, body: any) => Promise<any>, data: any) {
  const remove = async (paths: string[]) => {
    if (paths.length) await storage(`object/${JOB_BUCKET}`, "DELETE", secret, { prefixes: paths });
  };
  if (op === "job_ready") {
    // O pedido só entra na fila quando o arquivo chegou inteiro.
    const found = await call("job_path", data);
    if (found.status !== 200) return found;
    const cut = found.data.path.lastIndexOf("/");
    const response = await storage(`object/list/${JOB_BUCKET}`, "POST", secret, { prefix: found.data.path.slice(0, cut), limit: 10 });
    if (!response.ok) throw new Error("Área de arquivos indisponível.");
    const sizes = new Map<string, number>();
    for (const item of await response.json()) sizes.set(item.name, item.metadata?.size ?? 0);
    if (found.data.status === "sending" && sizes.get(found.data.path.slice(cut + 1)) !== found.data.file.size) {
      return { status: 409, data: { error: "O arquivo chegou incompleto. Mande de novo." } };
    }
    return await call(op, data);
  }
  const result = await call(op, data);
  if (result.status !== 200) return result;
  if (op === "job_create") {
    await remove(result.data.removed);
    const upload = result.data.status === "sending" ? await uploadLink(JOB_BUCKET, result.data.path, secret) : "";
    return { status: 200, data: { id: result.data.id, status: result.data.status, upload } };
  }
  if (op === "desktop_jobs" && result.data.job) {
    const { path, ...rest } = result.data.job;
    const response = await storage(`object/sign/${JOB_BUCKET}`, "POST", secret, { expiresIn: 3600, paths: [path] });
    if (!response.ok) throw new Error("Área de arquivos indisponível.");
    const signed = (await response.json())[0]?.signedURL;
    if (!signed) throw new Error("Área de arquivos indisponível.");
    return { status: 200, data: { job: { ...rest, url: `${Deno.env.get("SUPABASE_URL")}/storage/v1${signed}` } } };
  }
  if (op === "desktop_job_update") {
    if (result.data.path) await remove([result.data.path]);
    return { status: 200, data: { status: result.data.status } };
  }
  return result;
}

// deno-lint-ignore no-explicit-any
async function flyers(op: string, secret: string, call: (op: string, body: any) => Promise<any>, data: any) {
  const base = `${Deno.env.get("SUPABASE_URL")}/storage/v1`;
  const remove = async (paths: string[]) => {
    if (paths.length) await storage(`object/${FLYER_BUCKET}`, "DELETE", secret, { prefixes: paths });
  };
  if (op === "desktop_flyer_ready") {
    // Só aparece no celular depois que todas as páginas chegaram inteiras.
    const found = await call("desktop_flyer_paths", data);
    if (found.status !== 200) return found;
    const prefix = found.data.paths[0].slice(0, found.data.paths[0].lastIndexOf("/"));
    const response = await storage(`object/list/${FLYER_BUCKET}`, "POST", secret, { prefix, limit: 100 });
    if (!response.ok) throw new Error("Área de encartes indisponível.");
    const sizes = new Map<string, number>();
    for (const item of await response.json()) sizes.set(item.name, item.metadata?.size ?? 0);
    const missing = found.data.pages.filter((page: { file: string; size: number }) => sizes.get(page.file) !== page.size);
    if (missing.length) return { status: 409, data: { error: `Faltam ${missing.length} página(s). Envie de novo.` } };
    const done = await call(op, data);
    return { status: done.status, data: done.status === 200 ? { id: done.data.id } : done.data };
  }
  const result = await call(op, data);
  if (result.status !== 200) return result;
  if (op === "desktop_flyer_create") {
    await remove(result.data.removed);
    const uploads = [];
    for (const path of result.data.paths) uploads.push(await uploadLink(FLYER_BUCKET, path, secret));
    return { status: 200, data: { id: result.data.id, uploads } };
  }
  if (op === "desktop_flyer_delete") {
    await remove(result.data.paths);
    return { status: 200, data: { id: result.data.id } };
  }
  const paths = result.data.flyers.flatMap((item: { paths: string[] }) => item.paths);
  const links = new Map<string, string>();
  if (paths.length) {
    const response = await storage(`object/sign/${FLYER_BUCKET}`, "POST", secret, { expiresIn: 3600, paths });
    if (!response.ok) throw new Error("Área de encartes indisponível.");
    for (const item of await response.json()) if (item.signedURL) links.set(item.path, base + item.signedURL);
  }
  // deno-lint-ignore no-explicit-any
  const listed = result.data.flyers.map((item: any) => ({
    id: item.id, title: item.title, created_at: item.created_at,
    ...(op === "flyers_all" ? { status: item.status, author: item.author, mine: item.mine, note: item.note, decided_by: item.decided_by,
      can_decide: item.can_decide } : {}),
    // deno-lint-ignore no-explicit-any
    pages: item.pages.map((page: any, index: number) => ({
      name: page.name, type: page.type, size: page.size, width: page.width, height: page.height,
      url: links.get(item.paths[index]) ?? "",
    })),
  }));
  return { status: 200, data: { flyers: listed } };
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
  let data: Record<string, unknown> | ReturnType<typeof order> | ReturnType<typeof flyer> = {};
  let loginToken = "";
  try {
    if (req.method !== "GET") {
      const body = await readBody(req, op === "desktop_sync" ? 16 * 1024 * 1024 : 512 * 1024);
      if (body instanceof Response) return body;
      if (op === "submit") data = order(body);
      if (op === "desktop_sync" && "catalog" in body) data = { catalog: checkedCatalog(body.catalog) };
      if (op === "desktop_pair") {
        if (typeof body.android !== "string" || !TOKEN.test(body.android)) throw new Error("Código Android inválido.");
        data = { android_hash: await hash(body.android), ...(body.renew === true ? { renew: true } : {}) };
      }
      if (op === "desktop_user_upsert") data = account(body);
      if (op === "desktop_user_disable") {
        data = { username: text(body.username, 40, "usuário", true).toLowerCase(), actor: text(body.actor ?? "", 40, "autor") };
      }
      if (op === "desktop_login") {
        data = { username: text(body.username, 40, "usuário", true).toLowerCase(), password: text(body.password, 128, "senha", true),
          pc: text(body.pc ?? "", 60, "nome do PC") };
      }
      if (op === "desktop_pc_remove" || op === "desktop_pc_main") {
        const chosen = text(body.instance, 36, "PC", true).toLowerCase();
        if (!UUID.test(chosen)) throw new Error("Identificador do PC inválido.");
        data = { instance: chosen, username: text(body.username, 40, "usuário", true).toLowerCase(), password: text(body.password, 128, "senha", true) };
      }
      if (op === "desktop_pin") {
        data = { username: text(body.username, 40, "usuário", true).toLowerCase(), password: text(body.password, 128, "senha", true) };
        if (body.keep === true) data = { ...data, keep: true };
        else {
          const made = text(body.new_password, 128, "senha nova", true);
          if (!/^[0-9]{4,72}$/.test(made)) throw new Error("A senha nova precisa ter de 4 a 72 números.");
          data = { ...data, new_password: made };
        }
      }
      if (op === "desktop_settings") {
        if (typeof body.require_account !== "boolean") throw new Error("Ajuste inválido.");
        data = { require_account: body.require_account, actor: text(body.actor ?? "", 40, "autor") };
      }
      if (op === "desktop_log") data = { events: events(body.events) };
      if (op === "desktop_log_list" && body.before !== undefined) {
        if (!Number.isSafeInteger(body.before)) throw new Error("Registro inválido.");
        data = { before: body.before };
      }
      if (op === "login") {
        const username = text(body.username, 40, "usuário", true).toLowerCase();
        const password = text(body.password, 128, "senha", true);
        loginToken = btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(32))))
          .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
        data = { username, password, token_hash: await hash(loginToken), persistent: body.persistent === true };
      }
      if (op === "desktop_flyer_create") data = flyer(body);
      if (op === "job_create") data = job(body);
      if (op === "job_ready" || op === "job_cancel" || op === "flyer_decide" || op === "desktop_job_update") {
        const id = text(body.id, 36, "pedido", true).toLowerCase();
        if (!UUID.test(id)) throw new Error("Identificador do pedido inválido.");
        data = { id };
        if (op === "flyer_decide") {
          data = { id, decision: text(body.decision, 10, "decisão", true), note: text(body.note ?? "", 300, "recado") };
          if (data.decision === "returned" && !data.note) throw new Error("Diga o que precisa mudar.");
        }
        if (op === "desktop_job_update") {
          const made = text(body.flyer_id ?? "", 36, "encarte");
          if (made && !UUID.test(made)) throw new Error("Identificador do encarte inválido.");
          data = { id, status: text(body.status, 10, "situação", true), message: text(body.message ?? "", 300, "recado"), ...(made ? { flyer_id: made } : {}) };
        }
      }
      if (op === "desktop_jobs") {
        data = { fresh: body.fresh === true };
        if (body.options !== undefined) {
          const options = record(body.options);
          if (JSON.stringify(options).length > 64 * 1024) throw new Error("Opções grandes demais.");
          data = { ...data, options };
        }
      }
      if (op === "desktop_flyer_ready" || op === "desktop_flyer_delete") {
        const id = text(body.id, 36, "encarte", true).toLowerCase();
        if (!UUID.test(id)) throw new Error("Identificador do encarte inválido.");
        data = { id };
      }
      if (op === "desktop_order_status") {
        if (!Array.isArray(body.orders) || !body.orders.length || body.orders.length > 100) throw new Error("Situação dos pedidos inválida.");
        data = { orders: body.orders.map((raw) => {
          const item = record(raw);
          const id = text(item.id, 36, "pedido", true).toLowerCase();
          if (!UUID.test(id)) throw new Error("Identificador do pedido inválido.");
          return { id, status: text(item.status, 10, "situação", true), note: text(item.note ?? "", 200, "recado") };
        }) };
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
    const rpc = async (operation: string, body: Record<string, unknown>, name = "sr_relay_user_call") => {
      const response = await fetch(`${Deno.env.get("SUPABASE_URL")}/rest/v1/rpc/${name}`, {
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
    if (["login", "desktop_login", "desktop_pin", "desktop_pc_remove", "desktop_pc_main", "desktop_users", "desktop_user_upsert", "desktop_user_disable", "desktop_settings",
      "desktop_log", "desktop_log_list"].includes(op)) {
      const result = await rpc(op, data);
      return reply(result.status, op === "login" && result.status === 200
        ? { ...result.data, token: loginToken } : result.data);
    }
    const sessionToken = req.headers.get("x-sr-session");
    const outside = !op.startsWith("desktop_");
    // Os encartes só aparecem para quem entrou com a conta da loja.
    if ((op === "flyers" || op === "log" || op === "my_orders" || JOB_OPS.includes(op)) && !sessionToken) return reply(401, { error: "Entre com a conta da loja." });
    if (outside && !sessionToken) {
      // Aplicativo antigo, sem conta: só passa enquanto a loja deixar.
      const door = await rpc("door", {});
      if (door.status !== 200) return reply(door.status, door.data);
      if (door.data.require_account) return reply(401, { error: "Atualize o aplicativo e entre com a sua conta." });
    }
    if (sessionToken && outside) {
      if (!TOKEN.test(sessionToken)) return reply(401, { error: "Sessão inválida." });
      if (op === "log") {
        const before = Number(new URL(req.url).searchParams.get("before") ?? NaN);
        const result = await rpc("log", { token_hash: await hash(sessionToken), ...(Number.isSafeInteger(before) ? { before } : {}) });
        return reply(result.status, result.data);
      }
      if (JOB_OPS.includes(op)) {
        const token_hash = await hash(sessionToken);
        const ask = (name: string, body: Record<string, unknown>) => rpc(name, { ...body, token_hash }, "sr_relay_job_call");
        const result = op === "flyers_all" ? await flyers(op, secret, ask, data) : await jobs(op, secret, ask, data);
        return reply(result.status, result.data);
      }
      const session = await rpc("session_check", { token_hash: await hash(sessionToken) });
      if (session.status !== 200) return reply(session.status, session.data);
      // "permissions" falta só se a função subir antes do banco; aí vale a regra antiga.
      if (NEEDS[op] && session.data.permissions && !session.data.permissions[NEEDS[op]]) {
        return reply(403, { error: "Seu acesso não inclui esta parte. Fale com quem cuida das contas da loja." });
      }
      if (op === "my_orders") {
        const result = await rpc(op, { token_hash: await hash(sessionToken) }, "sr_relay_order_call");
        return reply(result.status, result.data);
      }
      if (op === "submit") data = { ...data, username: session.data.username,
        requester: session.data.display_name };
    }
    if (op === "desktop_jobs" || op === "desktop_job_update" || op === "desktop_job_alive") {
      const result = await jobs(op, secret, (name, body) => rpc(name, body, "sr_relay_job_call"), data);
      return reply(result.status, result.data);
    }
    if (op === "desktop_order_status") {
      const result = await rpc(op, data, "sr_relay_order_call");
      return reply(result.status, result.data);
    }
    if (op === "flyers" || op.startsWith("desktop_flyer_")) {
      const result = await flyers(op, secret, (name, body) => rpc(name, body, "sr_relay_flyer_call"), data);
      return reply(result.status, result.data);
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
