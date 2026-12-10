// buscador.mjs: what Google Search Console says about the web, with no dependencies.
// It compares the last 28 days of Google traffic with the 28 before and, for the pages
// that lose the most, looks for the reason: Google stopped indexing them, they no longer
// exist, or they dropped positions for the searches that brought visits.
//
// Credentials: a Google Cloud service account (JSON) added as a user of the Search
// Console property. GSC_CREDENTIALS = the JSON itself or the path to the file, or the
// config's "searchConsole": { "credenciales": "<path>", "propiedad": "sc-domain:example.com" }.

import { createSign } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";

const API = "https://www.googleapis.com/webmasters/v3";
const INSPECCION = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect";
const DIAS = 28;
const RETRASO = 3; // Search Console data is final ~3 days later

export function credencialesBuscador(config) {
  const v = process.env.GSC_CREDENTIALS || config.searchConsole?.credenciales;
  if (!v) return null;
  const texto = v.trim().startsWith("{") ? v : existsSync(v) ? readFileSync(v, "utf8") : null;
  if (!texto) return null;
  try {
    const j = JSON.parse(texto);
    return j.client_email && j.private_key ? j : null;
  } catch { return null; }
}

// Returns { datos } or { error: "<plain reason>" }.
// simular: tests only, { propiedad, totales: {ahora, antes}, paginas: {ahora, antes},
// busquedas: {"/ruta": {ahora, antes}}, inspeccion: {"/ruta": {...}}, estado: {"/ruta": 404} }
export async function revisarBuscador({ origen, dominio, credenciales, propiedad, simular, pedir }) {
  const api = simular ? apiSimulada(simular) : await apiReal(credenciales, pedir);
  if (api.error) return api;
  const prop = propiedad || simular?.propiedad || (await api.elegirPropiedad(origen, dominio));
  if (!prop) return { error: "sin-propiedad" };

  const fin = dia(-RETRASO), desde = dia(-RETRASO - DIAS + 1);
  const finAntes = dia(-RETRASO - DIAS), desdeAntes = dia(-RETRASO - 2 * DIAS + 1);
  const [tAhora, tAntes, pAhora, pAntes] = await Promise.all([
    api.consulta(prop, { startDate: desde, endDate: fin }, "totales", "ahora"),
    api.consulta(prop, { startDate: desdeAntes, endDate: finAntes }, "totales", "antes"),
    api.consulta(prop, { startDate: desde, endDate: fin, dimensions: ["page"], rowLimit: 1000 }, "paginas", "ahora"),
    api.consulta(prop, { startDate: desdeAntes, endDate: finAntes, dimensions: ["page"], rowLimit: 1000 }, "paginas", "antes"),
  ]);
  if ([tAhora, tAntes, pAhora, pAntes].some((x) => x?.error)) return { error: [tAhora, tAntes, pAhora, pAntes].find((x) => x?.error).error };

  const total = (t) => ({ clics: t.rows?.[0]?.clicks || 0, impresiones: t.rows?.[0]?.impressions || 0, posicion: redondear(t.rows?.[0]?.position) });
  const porRuta = (p) => {
    const m = new Map();
    for (const r of p.rows || []) {
      const ruta = rutaDe(r.keys[0], origen);
      if (!ruta) continue;
      const a = m.get(ruta) || { clics: 0, impresiones: 0, url: r.keys[0] };
      a.clics += r.clicks; a.impresiones += r.impressions;
      m.set(ruta, a);
    }
    return m;
  };
  const ahora = porRuta(pAhora), antes = porRuta(pAntes);

  // Pages that lose the most: at least 10 visits before and a loss of 5 or a third
  const caen = [...antes.entries()]
    .map(([ruta, a]) => ({ ruta, url: a.url, antes: a.clics, clics: ahora.get(ruta)?.clics || 0 }))
    .filter((p) => p.antes >= 10 && p.antes - p.clics >= Math.max(5, p.antes / 3))
    .sort((a, b) => (a.clics - a.antes) - (b.clics - b.antes))
    .slice(0, 5);

  // Why: is it still in Google, does it still exist, which searches it lost
  await Promise.all(caen.map(async (p, i) => {
    p.estado = await api.estado(p.ruta, origen);
    p.indice = await api.inspeccionar(prop, p.url, p.ruta);
    if (i < 3) {
      const filtro = [{ filters: [{ dimension: "page", operator: "equals", expression: p.url }] }];
      const [qa, qb] = await Promise.all([
        api.consulta(prop, { startDate: desde, endDate: fin, dimensions: ["query"], dimensionFilterGroups: filtro, rowLimit: 50 }, "busquedas", "ahora", p.ruta),
        api.consulta(prop, { startDate: desdeAntes, endDate: finAntes, dimensions: ["query"], dimensionFilterGroups: filtro, rowLimit: 50 }, "busquedas", "antes", p.ruta),
      ]);
      const a = new Map((qa.rows || []).map((r) => [r.keys[0], r]));
      p.busquedas = (qb.rows || [])
        .map((r) => ({ busqueda: r.keys[0], antes: r.clicks, clics: a.get(r.keys[0])?.clicks || 0, posicionAntes: redondear(r.position), posicion: redondear(a.get(r.keys[0])?.position) }))
        .filter((q) => q.antes - q.clics >= 2)
        .sort((x, y) => (x.clics - x.antes) - (y.clics - y.antes))
        .slice(0, 3);
    }
  }));

  const top = [...ahora.entries()].sort((a, b) => b[1].clics - a[1].clics).slice(0, 10).map(([ruta, a]) => ({ ruta, clics: a.clics }));
  return {
    datos: {
      propiedad: prop,
      periodo: { desde, hasta: fin, antesDesde: desdeAntes, antesHasta: finAntes },
      ...total(tAhora),
      antes: total(tAntes),
      caen,
      paginasTop: top,
    },
  };
}

// Plain reason why Google no longer shows a page, or null if it still does
export function motivoFueraDeGoogle(p) {
  if ([404, 410].includes(p.estado)) return "no-existe";
  const i = p.indice;
  if (!i) return null;
  if (i.robotsTxtState === "DISALLOWED") return "robots";
  if (["BLOCKED_BY_META_TAG", "BLOCKED_BY_HTTP_HEADER"].includes(i.indexingState)) return "noindex";
  if (["NOT_FOUND", "SOFT_404"].includes(i.pageFetchState)) return "no-existe";
  if (i.googleCanonical && i.userCanonical && i.googleCanonical !== i.userCanonical) return "duplicada";
  if (i.verdict && i.verdict !== "PASS" && i.verdict !== "VERDICT_UNSPECIFIED") return "fuera";
  return null;
}

// ─── the real API ────────────────────────────────────────────
async function apiReal(sa, pedir) {
  const token = await pedirToken(sa, pedir);
  if (!token) return { error: "credenciales" };
  const auth = { authorization: `Bearer ${token}`, "content-type": "application/json" };
  return {
    async elegirPropiedad(origen, dominio) {
      const r = await pedir(`${API}/sites`, { headers: auth });
      if (!r?.ok) return null;
      const sitios = ((await r.json()).siteEntry || []).filter((s) => s.permissionLevel !== "siteUnverifiedUser").map((s) => s.siteUrl);
      return sitios.find((s) => s === `sc-domain:${dominio}`) || sitios.find((s) => s === `${origen}/`) || sitios.find((s) => s.startsWith(origen)) || null;
    },
    async consulta(prop, cuerpo) {
      const r = await pedir(`${API}/sites/${encodeURIComponent(prop)}/searchAnalytics/query`, { method: "POST", headers: auth, body: JSON.stringify({ dataState: "final", ...cuerpo }) }, 60000);
      if (!r) return { error: "red" };
      if (r.status === 403) return { error: "permiso" };
      if (!r.ok) return { error: `http-${r.status}` };
      return r.json();
    },
    async inspeccionar(prop, url) {
      const r = await pedir(INSPECCION, { method: "POST", headers: auth, body: JSON.stringify({ inspectionUrl: url, siteUrl: prop }) }, 60000);
      if (!r?.ok) return null;
      const i = (await r.json()).inspectionResult?.indexStatusResult;
      return i ? { verdict: i.verdict, coverageState: i.coverageState, robotsTxtState: i.robotsTxtState, indexingState: i.indexingState, pageFetchState: i.pageFetchState, googleCanonical: i.googleCanonical, userCanonical: i.userCanonical } : null;
    },
    async estado(ruta, origen) {
      const r = await pedir(origen + ruta, { redirect: "follow" });
      return r?.status ?? null;
    },
  };
}

async function pedirToken(sa, pedir) {
  const ahora = Math.floor(Date.now() / 1000);
  const b64 = (o) => Buffer.from(JSON.stringify(o)).toString("base64url");
  const aud = sa.token_uri || "https://oauth2.googleapis.com/token";
  const sinFirma = `${b64({ alg: "RS256", typ: "JWT" })}.${b64({ iss: sa.client_email, scope: "https://www.googleapis.com/auth/webmasters.readonly", aud, iat: ahora, exp: ahora + 3600 })}`;
  let firma;
  try { firma = createSign("RSA-SHA256").update(sinFirma).sign(sa.private_key).toString("base64url"); } catch { return null; }
  const r = await pedir(aud, { method: "POST", headers: { "content-type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer", assertion: `${sinFirma}.${firma}` }) });
  if (!r?.ok) return null;
  return (await r.json()).access_token || null;
}

// ─── tests ───────────────────────────────────────────────────
function apiSimulada(s) {
  const filas = (lista) => ({ rows: (lista || []).map((x) => ({ keys: [x.pagina || x.busqueda], clicks: x.clics, impressions: x.impresiones || x.clics * 20, position: x.posicion || 5 })) });
  return {
    elegirPropiedad: async () => s.propiedad,
    async consulta(prop, cuerpo, tipo, cuando, ruta) {
      if (tipo === "totales") { const t = s.totales?.[cuando] || {}; return { rows: [{ clicks: t.clics || 0, impressions: t.impresiones || 0, position: t.posicion || 5 }] }; }
      if (tipo === "paginas") return filas(s.paginas?.[cuando]);
      return filas(s.busquedas?.[ruta]?.[cuando]);
    },
    inspeccionar: async (prop, url, ruta) => s.inspeccion?.[ruta] || { verdict: "PASS" },
    estado: async (ruta) => s.estado?.[ruta] ?? 200,
  };
}

// ─── utilities ───────────────────────────────────────────────
function dia(desplazamiento) {
  const d = new Date();
  d.setUTCDate(d.getUTCDate() + desplazamiento);
  return d.toISOString().slice(0, 10);
}
function rutaDe(url, origen) {
  try {
    const u = new URL(url, origen);
    return u.pathname + (u.search || "");
  } catch { return null; }
}
function redondear(x) { return typeof x === "number" ? Math.round(x * 10) / 10 : null; }
