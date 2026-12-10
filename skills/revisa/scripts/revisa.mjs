#!/usr/bin/env node
// revisa.mjs: the fixed checks of /revisa, with no dependencies beyond Node 22+.
// It writes a JSON result and a plain-language report with a traffic light.
// The model (or a person) then interprets what needs judgement.
//
// Usage:
//   node revisa.mjs --url https://example.com [--repo <path>] [options]
//
// Options:
//   --url <url>            web to review (required)
//   --repo <path>          the web's git repo (optional)
//   --ref <ref>            repo commit or branch to read (default HEAD)
//   --diff <base-ref>      review only what changed since <base-ref> (a PR)
//   --config <file>        JSON config (default: <repo>/.revisa.json, then ~/.revisa/<host>.json)
//   --pages /a,/b          pages to measure (default: config, or home + sitemap)
//   --propia               it is the person's own web: allows active probes (exposed files, private areas)
//   --lighthouse <mode>    local | psi | off (default local)
//   --campo                add real-visitor data (CrUX through PageSpeed Insights)
//   --history <file>       .jsonl history: compare with the previous run and append this one
//   --alcance <text>       run label in the history (web, main, pr-12...)
//   --out <dir>            where to write resultado.json and informe.md (default .)
//   --comparar-con <a>     compare with the last run of another scope (a PR against "web")
//   --no-guardar           read the history but do not append to it
//   --preview              the URL is a preview: skip what depends on the hosting (https, HSTS)
//   --ci                   do not read ~/.revisa; the config comes only from the repo or --config
//   --idioma <es|en>       language of the report (default: config "idiomaInforme", or es)
//   --simular <file>       tests only: JSON with fake DNS answers, certificate days, Search Console data and merged PRs
//   --buscador off         skip Search Console (it runs whenever there are credentials)
//   --arreglos             check whether the merged fix PRs (label "revisa-arreglo") worked; needs gh
//   --publicado            this run measures a fresh production release (a fix still there is a failed fix)
//
// PSI_API_KEY (optional) raises the PageSpeed Insights quota and enables --campo.
// GSC_CREDENTIALS (optional): a service account JSON, or its path, with access to the
// web's Search Console property; adds what Google Search says (see buscador.mjs).
// Chrome (found automatically, or CHROME_PATH) is used for Lighthouse and the privacy check.

import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync, appendFileSync, mkdtempSync } from "node:fs";
import { promises as dns } from "node:dns";
import { connect as tlsConnect } from "node:tls";
import { homedir, tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { visitar } from "./chrome.mjs";
import { credencialesBuscador, revisarBuscador, motivoFueraDeGoogle } from "./buscador.mjs";

// ─── arguments ───────────────────────────────────────────────
const args = parseArgs(process.argv.slice(2));
if (!args.url) {
  console.error("Missing --url. Usage: node revisa.mjs --url https://example.com [--repo <path>]");
  process.exit(2);
}
const base = new URL(args.url);
const origen = base.origin;
const host = base.hostname;
const esLocal = /^(localhost|127\.0\.0\.1|\[::1\])$/.test(host) || host.endsWith(".localhost");
const repo = args.repo ? resolve(args.repo) : null;
const ref = args.ref || "HEAD";
const config = cargarConfig();
const propia = Boolean(args.propia || config.propia);
const modoLH = args.lighthouse || config.lighthouse || "local";
const outDir = resolve(args.out || ".");
mkdirSync(outDir, { recursive: true });
const simular = args.simular ? JSON.parse(readFileSync(args.simular, "utf8")) : null;
const idioma = String(args.idioma || config.idiomaInforme || "es").slice(0, 2).toLowerCase();
const { TEXTOS, AUDITORIAS, F } = await import(new URL(`./idiomas/${existsSync(new URL(`./idiomas/${idioma}.mjs`, import.meta.url)) ? idioma : "es"}.mjs`, import.meta.url));
// What this run could not look at: its absence from the result is not a fix
const noComprobado = new Set();

const hallazgos = []; // { id, area, nivel: "rojo"|"amarillo", titulo, explicacion, arreglo, donde, urgencia }
const notas = []; // what could not be checked, said plainly
const datos = { url: args.url, fecha: new Date().toISOString().slice(0, 10), alcance: args.alcance || "web" };

const add = (h) => hallazgos.push({ urgencia: h.nivel === "rojo" ? "hoy" : "cuando se pueda", ...h });

// ─── main ─────────────────────────────────────────────────────
const portada = await comprobarWeb();
await comprobarCertificado();
await comprobarCorreo();
await comprobarEnlaces(portada);
await comprobarPrivacidad();
await comprobarBuscador();
if (repo) {
  datos.commit = git(["rev-parse", "--short", ref]).trim();
  comprobarSecretos();
  comprobarFicherosSensibles();
  comprobarVariablesPublicas();
  comprobarDependencias();
  comprobarCI();
} else {
  for (const p of ["codigo.", "deps.", "ci."]) noComprobado.add(p);
}
await comprobarRendimiento();

const anterior = leerAnterior();
const resultado = construirResultado();
resultado.arreglos = comprobarArreglos(resultado);
const pendientes = (resultado.arreglos || []).filter((a) => a.estado === "pendiente").length;
if (pendientes) notas.push(F.notaArreglosPendientes(pendientes));
resultado.cambios = compararCon(anterior, resultado);
writeFileSync(join(outDir, "resultado.json"), JSON.stringify(resultado, null, 2));
writeFileSync(join(outDir, "informe.md"), informe(resultado));
if (args.history && !args["no-guardar"]) appendFileSync(args.history, JSON.stringify(resumenHistorial(resultado)) + "\n");
console.log(informe(resultado));

// ═════════════════════════════════════════════════════════════
// The live web
// ═════════════════════════════════════════════════════════════
async function comprobarWeb() {
  // HTTPS
  if (args.preview) for (const p of ["web.sin-redireccion-https", "web.cabeceras"]) noComprobado.add(p);
  if (!esLocal && !args.preview && base.protocol === "https:") {
    const r = await pedir(`http://${base.host}/`, { redirect: "manual" });
    const loc = r?.headers.get("location") || "";
    if (r && !(r.status >= 300 && r.status < 400 && loc.startsWith("https://"))) {
      add({ id: "web.sin-redireccion-https", area: "seguridad", nivel: "amarillo", ...TEXTOS["web.sin-redireccion-https"], donde: `http://${base.host}/` });
    }
  }

  const home = await pedir(origen + "/");
  if (!home) {
    add({ id: "web.no-responde", area: "funciona", nivel: "rojo", ...TEXTOS["web.no-responde"], donde: origen });
    return null;
  }
  if (home.status >= 500) add({ id: "web.error-servidor", area: "funciona", nivel: "rojo", ...TEXTOS["web.error-servidor"], donde: origen + "/" });
  const h = home.headers;
  const html = /html/i.test(h.get("content-type") || "") ? await home.text().catch(() => "") : "";
  datos.cabeceras = Object.fromEntries([...h.entries()].filter(([k]) => /strict-transport|content-security|x-frame|x-content-type|referrer-policy|permissions-policy/i.test(k)));

  // Browser protections
  const faltan = [];
  if (!esLocal && !args.preview && !h.get("strict-transport-security")) faltan.push(F.cabeceraHsts);
  const csp = h.get("content-security-policy") || "";
  if (!csp) faltan.push(F.cabeceraCsp);
  if (!/frame-ancestors/i.test(csp) && !h.get("x-frame-options")) faltan.push(F.cabeceraMarcos);
  if ((h.get("x-content-type-options") || "").toLowerCase() !== "nosniff") faltan.push(F.cabeceraNosniff);
  if (faltan.length) {
    add({ id: "web.cabeceras", area: "seguridad", nivel: "amarillo", ...TEXTOS["web.cabeceras"], explicacion: TEXTOS["web.cabeceras"].explicacion + F.faltan(faltan), donde: origen + "/" });
  }

  // Cookies
  const cookies = typeof h.getSetCookie === "function" ? h.getSetCookie() : [];
  for (const c of cookies) {
    const nombre = c.split("=")[0];
    const flojas = [];
    if (!esLocal && !/;\s*secure/i.test(c)) flojas.push("Secure");
    if (!/;\s*httponly/i.test(c)) flojas.push("HttpOnly");
    if (!/;\s*samesite/i.test(c)) flojas.push("SameSite");
    if (flojas.length && /sess|auth|token|sid/i.test(nombre)) {
      add({ id: `web.cookie.${nombre}`, area: "seguridad", nivel: "amarillo", ...TEXTOS["web.cookie"], explicacion: F.cookieSinMarcas(nombre, flojas) + TEXTOS["web.cookie"].explicacion, donde: origen + "/" });
    }
  }

  if (!propia) {
    notas.push(F.notaNoPropia);
    for (const p of ["web.expuesto", "web.privada-abierta"]) noComprobado.add(p);
    return html;
  }

  // Exposed files: only flagged when what comes back is the real file
  const firmas = {
    "/.env": (t, ct) => !/html/i.test(ct) && /^\s*[A-Z][A-Z0-9_]*\s*=/m.test(t),
    "/.git/HEAD": (t) => /^ref: refs\//.test(t.trim()),
    "/.git/config": (t) => /\[core\]/.test(t),
    "/.DS_Store": (t) => t.includes("Bud1"),
    "/.dev.vars": (t, ct) => !/html/i.test(ct) && /^\s*[A-Z][A-Z0-9_]*\s*=/m.test(t),
  };
  for (const [ruta, firma] of Object.entries(firmas)) {
    const r = await pedir(origen + ruta);
    if (!r || r.status !== 200) continue;
    const t = await r.text();
    if (firma(t, r.headers.get("content-type") || "")) {
      add({ id: `web.expuesto${ruta}`, area: "seguridad", nivel: "rojo", ...TEXTOS["web.expuesto"], titulo: F.expuestoTitulo(ruta), donde: origen + ruta });
    }
  }

  // Private areas: listed in the config
  const privadas = config.privadas || [];
  const hosts = [origen, ...(config.hostsAlternativos || [])];
  for (const ruta of privadas) {
    for (const o of hosts) {
      const r = await pedir(o + ruta, { redirect: "manual" });
      if (!r) continue;
      const ok = [401, 403, 404, 410].includes(r.status) || (r.status >= 300 && r.status < 400);
      if (!ok) {
        add({ id: `web.privada-abierta:${o}${ruta}`, area: "seguridad", nivel: "rojo", ...TEXTOS["web.privada-abierta"], donde: o + ruta });
      }
    }
  }
  datos.privadasComprobadas = privadas.length * hosts.length;
  return html;
}

// Certificate: days until it expires (it should renew itself about a month before)
async function comprobarCertificado() {
  if (args.preview || base.protocol !== "https:" || esLocal) {
    if (simular?.certificadoDias === undefined) { noComprobado.add("web.certificado"); return; }
  }
  const c = simular?.certificadoDias !== undefined ? { dias: simular.certificadoDias } : await leerCertificado(host);
  if (!c) return;
  if (c.error) {
    if (/CERT|SELF_SIGNED|UNABLE_TO_VERIFY|ERR_TLS/i.test(c.error)) add({ id: "web.certificado-invalido", area: "funciona", nivel: "rojo", ...TEXTOS["web.certificado-invalido"], explicacion: TEXTOS["web.certificado-invalido"].explicacion + ` (${c.error})`, donde: origen });
    return;
  }
  datos.certificadoDias = c.dias;
  if (c.dias < 14) add({ id: "web.certificado", area: "funciona", nivel: c.dias < 5 ? "rojo" : "amarillo", ...TEXTOS["web.certificado"], titulo: F.certificadoTitulo(c.dias), donde: host, urgencia: c.dias < 5 ? "hoy" : "esta semana" });
}

function leerCertificado(h) {
  return new Promise((ok) => {
    const s = tlsConnect({ host: h, port: 443, servername: h, timeout: 10000 }, () => {
      const cert = s.getPeerCertificate();
      s.end();
      ok(cert?.valid_to ? { dias: Math.floor((new Date(cert.valid_to) - Date.now()) / 864e5) } : null);
    });
    s.on("error", (e) => ok(/ENOTFOUND|ECONNREFUSED|ECONNRESET|ETIMEDOUT|EAI_AGAIN/.test(e.code || "") ? null : { error: e.code || e.message }));
    s.on("timeout", () => { s.destroy(); ok(null); });
  });
}

// Email: can someone send mail pretending to be this domain? (SPF and DMARC in the DNS)
async function comprobarCorreo() {
  const dominio = simular?.dominio || dominioRegistrable(host);
  if (!simular?.dns && (esLocal || args.preview || /^\d+\.\d+\.\d+\.\d+$/.test(host))) { noComprobado.add("correo."); return; }
  const txt = async (n) => (simular?.dns ? simular.dns[n] || [] : (await dns.resolveTxt(n).catch(() => [])).map((r) => r.join("")));
  const spf = (await txt(dominio)).find((t) => /^v=spf1\b/i.test(t));
  const dmarc = (await txt(`_dmarc.${dominio}`)).find((t) => /^v=DMARC1\b/i.test(t));
  const faltan = [];
  if (!spf) faltan.push(F.faltaSpf);
  if (!dmarc) faltan.push(F.faltaDmarc);
  else if (/;\s*p\s*=\s*none/i.test(dmarc)) faltan.push(F.dmarcDebil);
  datos.correo = { dominio, spf: Boolean(spf), dmarc: dmarc ? (/;\s*p\s*=\s*(\w+)/i.exec(dmarc)?.[1] || "?") : null };
  if (faltan.length) add({ id: "correo.suplantacion", area: "seguridad", nivel: "amarillo", ...TEXTOS["correo.suplantacion"], explicacion: TEXTOS["correo.suplantacion"].explicacion + F.correoFaltan(dominio, faltan), donde: `DNS ${dominio}`, urgencia: "esta semana" });
}

function dominioRegistrable(h) {
  const p = h.split(".");
  // example.co.uk, example.com.es…: three labels when the second-to-last is a generic one
  const n = p.length >= 3 && /^(co|com|org|net|gov|gob|ac|edu)$/.test(p.at(-2)) && p.at(-1).length === 2 ? 3 : 2;
  return p.slice(-n).join(".");
}

// Broken links: the sitemap and the internal links of the home page and the measured pages
async function comprobarEnlaces(htmlPortada) {
  if (htmlPortada === null) return;
  const max = 400;
  const pendientes = new Map(); // path -> where it was seen
  const anotar = (u, desde) => {
    try {
      const x = new URL(u, origen);
      if (!/^https?:$/.test(x.protocol)) return;
      // In a preview the sitemap points at production: the same path, on the preview
      const ruta = x.pathname + x.search;
      if (x.origin !== origen && !(args.preview && desde === "sitemap")) return;
      if (!pendientes.has(ruta)) pendientes.set(ruta, desde);
    } catch {}
  };
  const enlaces = (html, desde) => {
    for (const m of html.matchAll(/<a\b[^>]*?\bhref\s*=\s*["']([^"'#]+)/gi)) {
      const v = m[1].trim();
      if (/^(mailto|tel|javascript|data):/i.test(v)) continue;
      anotar(new URL(v, origen + desde).href, desde);
    }
  };
  enlaces(htmlPortada || "", "/");
  for (const p of (await elegirPaginas()).filter((p) => p.ruta !== "/")) {
    const r = await pedir(new URL(p.ruta, origen).href);
    if (r?.ok && /html/i.test(r.headers.get("content-type") || "")) enlaces(await r.text(), p.ruta);
  }
  const sm = await pedir(origen + "/sitemap.xml");
  if (sm?.ok) for (const m of (await sm.text()).matchAll(/<loc>\s*([^<\s]+)\s*<\/loc>/g)) anotar(m[1], "sitemap");
  const privadas = config.privadas || [];
  const lista = [...pendientes].filter(([ruta]) => !privadas.some((p) => ruta.startsWith(p)));
  if (lista.length > max) notas.push(F.notaEnlacesLimite(max));
  const rotos = [];
  let i = 0;
  await Promise.all(Array.from({ length: 8 }, async () => {
    while (i < Math.min(lista.length, max)) {
      const [ruta, desde] = lista[i++];
      // HEAD is enough to know if it exists; some servers only answer GET
      let r = await pedir(origen + ruta, { method: "HEAD" }, 15000);
      if (r && [403, 405, 501].includes(r.status)) {
        r = await pedir(origen + ruta, {}, 15000);
        r?.body?.cancel().catch(() => {});
      }
      if (r && (r.status === 404 || r.status === 410 || r.status >= 500)) rotos.push({ ruta, desde, estado: r.status });
    }
  }));
  datos.enlaces = { comprobados: Math.min(lista.length, max), rotos: rotos.length };
  if (rotos.length) {
    rotos.sort((a, b) => a.ruta.localeCompare(b.ruta));
    add({ id: "web.enlaces-rotos", area: "funciona", nivel: "amarillo", ...TEXTOS["web.enlaces-rotos"], titulo: F.enlacesTitulo(rotos.length), donde: rotos.slice(0, 5).map((r) => F.enlaceDonde(r.ruta, r.desde)).join("; ") + (rotos.length > 5 ? "…" : ""), urgencia: "esta semana" });
  }
}

// Privacy: what the home page loads and which cookies it sets before anyone accepts anything
function rastreadores() { return {
  "google-analytics.com": "Google Analytics", "googletagmanager.com": "Google Tag Manager", "doubleclick.net": "Google Ads", "googleadservices.com": "Google Ads", "googlesyndication.com": "Google Ads",
  "connect.facebook.net": "Meta Pixel", "facebook.com/tr": "Meta Pixel", "snap.licdn.com": "LinkedIn Insight", "px.ads.linkedin.com": "LinkedIn Insight",
  "hotjar.com": "Hotjar", "clarity.ms": "Microsoft Clarity", "bat.bing.com": "Microsoft Ads", "analytics.tiktok.com": "TikTok Pixel",
  "static.ads-twitter.com": "X Ads", "analytics.twitter.com": "X Ads", "js.hs-scripts.com": "HubSpot", "js.hs-analytics.net": "HubSpot",
  "cdn.segment.com": "Segment", "mixpanel.com": "Mixpanel", "mxpnl.com": "Mixpanel", "posthog.com": "PostHog", "ct.pinterest.com": "Pinterest Tag", "s.pinimg.com": "Pinterest Tag",
  ...(config.rastreadoresExtra || {}),
}; }
function cookiesRastreo() { return /^(_ga|_gid|_gat|_gcl_|_fbp|_fbc|_hj|_clck|_clsk|MUID|_uetsid|_uetvid|li_sugr|lidc|bcookie|UserMatchHistory|_ttp|hubspotutk|__hs|ph_|mp_|ajs_|_pin_|IDE|test_cookie)/; }
async function comprobarPrivacidad() {
  if (args["sin-navegador"]) { noComprobado.add("privacidad."); return; }
  const v = await visitar(origen + "/", { idioma: config.paginas?.[0]?.idioma || config.idioma });
  if (!v) { notas.push(F.notaSinChrome); noComprobado.add("privacidad."); return; }
  const servicios = new Set();
  for (const u of v.peticiones) {
    let x;
    try { x = new URL(u); } catch { continue; }
    if (x.origin === origen) continue;
    const texto = x.hostname + x.pathname;
    for (const [patron, nombre] of Object.entries(rastreadores())) {
      const casa = patron.includes("/") ? texto.startsWith(patron) || texto.includes("." + patron) : x.hostname === patron || x.hostname.endsWith("." + patron);
      if (casa) servicios.add(nombre);
    }
  }
  const cookies = [...new Set(v.cookies.filter((c) => cookiesRastreo().test(c.name)).map((c) => c.name))];
  const deGoogle = (s) => /^Google/.test(s);
  const otros = [...servicios].filter((s) => !deGoogle(s));
  datos.privacidad = { servicios: [...servicios], cookies };
  if (cookies.length || otros.length) {
    add({ id: "privacidad.antes-de-aceptar", area: "privacidad", nivel: "amarillo", revisar: true, ...TEXTOS["privacidad.antes-de-aceptar"], explicacion: TEXTOS["privacidad.antes-de-aceptar"].explicacion + F.privacidadDetalle([...servicios], cookies), donde: origen + "/", urgencia: "esta semana" });
  } else if (servicios.size) {
    notas.push(F.notaGoogleConsentimiento([...servicios].join(", ")));
  }
}

// Google Search (Search Console): traffic from Google and pages that fall out of it
async function comprobarBuscador() {
  const cred = credencialesBuscador(config);
  if (args.buscador === "off" || (!simular?.buscador && (args.preview || esLocal || !cred))) { noComprobado.add("buscador."); return; }
  const r = await revisarBuscador({ origen, dominio: dominioRegistrable(host), credenciales: cred, propiedad: config.searchConsole?.propiedad, simular: simular?.buscador, pedir });
  if (r.error) { notas.push(F.notaBuscador(r.error)); noComprobado.add("buscador."); return; }
  const b = (datos.buscador = r.datos);
  for (const p of b.caen) {
    p.motivo = motivoFueraDeGoogle(p);
    if (p.motivo) add({ id: `buscador.fuera:${p.ruta}`, area: "buscador", nivel: "amarillo", ...TEXTOS["buscador.fuera"], titulo: F.fueraTitulo(p.ruta), explicacion: F.fueraExplicacion(p), arreglo: F.fueraArreglo(p), donde: p.ruta, urgencia: "esta semana" });
  }
  const perdidos = b.antes.clics - b.clics;
  if (b.antes.clics >= 50 && perdidos >= Math.max(20, b.antes.clics * 0.2)) {
    const detalle = b.caen.filter((p) => !p.motivo).slice(0, 3).map(F.caidaPagina).join(" ");
    add({ id: "buscador.caida", area: "buscador", nivel: "amarillo", revisar: true, ...TEXTOS["buscador.caida"], titulo: F.caidaTitulo(Math.round((perdidos / b.antes.clics) * 100), b.antes.clics, b.clics), explicacion: TEXTOS["buscador.caida"].explicacion + (detalle ? " " + detalle : ""), donde: b.caen.slice(0, 3).map((p) => p.ruta).join(", ") || origen, urgencia: "esta semana" });
  }
}

// Did the fixes work? Merged PRs labelled "revisa-arreglo" say in their description which
// findings they fix (<!-- revisa-arreglo: id1, id2 -->). Once the fix is in the code that is
// measured, the finding must be gone. Each PR is concluded once and saved in the history.
function comprobarArreglos(r) {
  if (!(args.arreglos || simular?.prs) || !repo || args.preview) return undefined;
  const gh = repoGitHub();
  let prs = simular?.prs;
  if (!prs) try {
    if (!gh) throw new Error("sin GitHub");
    prs = JSON.parse(execFileSync("gh", ["pr", "list", "--repo", gh, "--state", "merged", "--label", "revisa-arreglo", "--limit", "50", "--json", "number,title,url,body,mergedAt,mergeCommit"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }));
  } catch { notas.push(F.notaArreglosSinGh); return undefined; }
  const historial = lineasHistorial();
  const hechos = new Set(historial.flatMap((l) => (l.arreglos || []).map((a) => a.pr)));
  const ahora = r.hallazgos.map((h) => h.id);
  const sigue = (id) => ahora.some((h) => h === id || h.startsWith(id + ":"));
  const out = [];
  for (const pr of prs) {
    if (hechos.has(pr.number)) continue;
    const m = (pr.body || "").match(/<!--\s*revisa-arreglo:\s*([^>]*?)\s*-->/);
    if (!m) continue;
    const ids = m[1].split(/[\s,]+/).filter(Boolean);
    const base = { pr: pr.number, titulo: pr.title, url: pr.url, ids };
    const sha = pr.mergeCommit?.oid && spawnSync("git", ["-C", repo, "rev-parse", "--verify", "-q", pr.mergeCommit.oid + "^{commit}"], { encoding: "utf8" }).stdout.trim();
    const enElCodigo = sha && spawnSync("git", ["-C", repo, "merge-base", "--is-ancestor", sha, ref]).status === 0;
    const comprobables = ids.filter((id) => ![...noComprobado].some((p) => id.startsWith(p)));
    if (!enElCodigo || !comprobables.length) { out.push({ ...base, estado: "pendiente" }); continue; }
    const siguen = comprobables.filter(sigue);
    const dias = (Date.now() - Date.parse(pr.mergedAt)) / 864e5;
    const estado = !siguen.length ? "funciono" : args.publicado || dias > 14 ? "no-funciono" : "pendiente";
    // The number behind a speed fix, before (last run before the merge) and now
    const previa = [...historial].reverse().find((l) => l.alcance === datos.alcance && l.fecha <= pr.mergedAt.slice(0, 10) && l.lighthouse);
    const medidas = ids.filter((id) => id.startsWith("lh.lenta:")).map((id) => { const ruta = id.slice(9); return { ruta, antes: previa?.lighthouse?.[ruta]?.perf ?? null, ahora: r.lighthouse?.[ruta]?.perf ?? null }; }).filter((x) => x.antes !== null && x.ahora !== null);
    out.push({ ...base, estado, siguen, ...(medidas.length ? { medidas } : {}) });
  }
  return out;
}
function repoGitHub() {
  if (process.env.GITHUB_REPOSITORY) return process.env.GITHUB_REPOSITORY;
  try {
    const u = execFileSync("git", ["-C", repo, "remote", "get-url", "origin"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
    return u.match(/github\.com[:/]([^/]+\/[^/]+?)(\.git)?$/)?.[1] || null;
  } catch { return null; }
}

// ═════════════════════════════════════════════════════════════
// The code
// ═════════════════════════════════════════════════════════════
function comprobarSecretos() {
  const patron = String.raw`sk-[A-Za-z0-9]{24,}|sk_live_[A-Za-z0-9]{10,}|rk_live_[A-Za-z0-9]{10,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|xox[bpa]-[0-9A-Za-z-]{10,}|BEGIN [A-Z ]*PRIVATE KEY|AIza[0-9A-Za-z_\-]{35}|\bre_[A-Za-z0-9]{8}_[A-Za-z0-9]{16,}|(api[_-]?key|secret|password|auth[_-]?token|access[_-]?token)["']?\s*[:=]\s*["'][A-Za-z0-9_\-\.]{16,}["']`;
  const ignorar = /your[-_]?key|example|placeholder|xxx|<|dummy|changeme|test_|sk_test_/i;
  let lineas;
  if (args.diff) {
    // Only added lines
    const diff = git(["diff", "-U0", `${args.diff}...${ref}`]);
    const re = new RegExp(patron, "i");
    let fichero = "";
    lineas = [];
    let n = 0;
    for (const l of diff.split("\n")) {
      if (l.startsWith("+++ b/")) fichero = l.slice(6);
      else if (l.startsWith("@@")) n = Number(/\+(\d+)/.exec(l)?.[1] || 0) - 1;
      else if (l.startsWith("+") && !l.startsWith("+++")) {
        n++;
        if (re.test(l)) lineas.push(`${fichero}:${n}:${l.slice(1)}`);
      } else if (!l.startsWith("-")) n++;
    }
  } else {
    const r = spawnSync("git", ["-C", repo, "grep", "-nIE", patron, ref, "--", ".", ":!*lock*", ":!*.csv", ":!*.min.js"], { encoding: "utf8", maxBuffer: 64 << 20 });
    lineas = (r.stdout || "").split("\n").filter(Boolean).map((l) => l.replace(new RegExp(`^${escapar(ref)}:`), ""));
  }
  const excluidos = (config.ignorar?.secretos || []).map((p) => new RegExp(p));
  let n = 0;
  for (const l of lineas) {
    if (ignorar.test(l) || excluidos.some((re) => re.test(l))) continue;
    const [fichero, linea] = l.split(":");
    n++;
    if (n <= 10) add({ id: `codigo.secreto:${fichero}:${linea}`, area: "seguridad", nivel: "rojo", ...TEXTOS["codigo.secreto"], donde: `${fichero}:${linea}` });
  }
  datos.secretos = n;
}

function comprobarFicherosSensibles() {
  const ls = git(["ls-tree", "-r", "--name-only", ref]).split("\n");
  const re = /(^|\/)(\.env(\.(?!example$|sample$|template$)[^/]*)?|\.dev\.vars|[^/]*\.(sqlite3?|pem|p12|pfx)|id_rsa|credentials[^/]*\.json|service-account[^/]*\.json)$/i;
  const reDb = /(^|\/)[^/]*\.db$/i;
  for (const f of ls) {
    if (!f) continue;
    if (re.test(f)) add({ id: `codigo.fichero-sensible:${f}`, area: "seguridad", nivel: "rojo", ...TEXTOS["codigo.fichero-sensible"], donde: f });
    else if (reDb.test(f)) add({ id: `codigo.base-de-datos:${f}`, area: "seguridad", nivel: "amarillo", ...TEXTOS["codigo.base-de-datos"], donde: f });
  }
}

function comprobarVariablesPublicas() {
  const patron = String.raw`\b(PUBLIC_|NEXT_PUBLIC_|VITE_|NUXT_PUBLIC_|REACT_APP_|EXPO_PUBLIC_)[A-Z0-9_]*(SECRET|PRIVATE|PASSWORD|_TOKEN|SERVICE_ROLE)[A-Z0-9_]*\b`;
  const r = spawnSync("git", ["-C", repo, "grep", "-nIoE", patron, ref, "--", ".", ":!*lock*"], { encoding: "utf8", maxBuffer: 64 << 20 });
  const vistos = new Map();
  for (const l of (r.stdout || "").split("\n").filter(Boolean)) {
    const partes = l.replace(new RegExp(`^${escapar(ref)}:`), "").split(":");
    const nombre = partes.at(-1);
    if (!vistos.has(nombre)) vistos.set(nombre, `${partes[0]}:${partes[1]}`);
  }
  for (const [nombre, donde] of vistos) {
    add({ id: `codigo.variable-publica:${nombre}`, area: "seguridad", nivel: "rojo", ...TEXTOS["codigo.variable-publica"], titulo: F.variablePublicaTitulo(nombre), donde });
  }
}

function comprobarDependencias() {
  // npm / pnpm: audit reads only the lockfile, with nothing installed
  const tmp = mkdtempSync(join(tmpdir(), "revisa-"));
  const lock = ["package-lock.json", "npm-shrinkwrap.json"].find((f) => existeEnRef(f));
  if (lock) {
    writeFileSync(join(tmp, "package.json"), git(["show", `${ref}:package.json`]));
    writeFileSync(join(tmp, lock), git(["show", `${ref}:${lock}`]));
    const web = auditNpm(tmp, true);
    const todo = auditNpm(tmp, false);
    datos.audit = { web: web?.conteo, todo: todo?.conteo };
    if (web) {
      const textoArreglo = (d) => (d.arreglo ? F.arregloLibreria(d.arreglo.nombre, d.arreglo.version, d.arreglo.mayor) : F.sinArreglo(d.nombre));
      const graves = web.directas.filter((d) => ["critical", "high", "moderate"].includes(d.severidad));
      // Critical ones on their own; the rest in one notice, so the report does not fill up with libraries
      for (const d of graves.filter((d) => d.severidad === "critical")) {
        add({
          id: `deps.${d.nombre}`, area: "seguridad", nivel: "amarillo", revisar: true,
          titulo: F.depsCriticaTitulo(d.nombre, d.version, d.avisos),
          explicacion: TEXTOS["deps"].explicacion,
          arreglo: F.actualizar([textoArreglo(d)]), donde: "package.json", urgencia: "esta semana",
        });
      }
      const resto = graves.filter((d) => d.severidad !== "critical");
      if (resto.length) {
        add({
          id: "deps.actualizar", area: "seguridad", nivel: "amarillo", revisar: resto.some((d) => d.severidad === "high"),
          titulo: F.depsTitulo(resto),
          explicacion: (resto.length === 1 ? TEXTOS["deps"].explicacion : TEXTOS["deps"].plural) + " " + resto.map((d) => F.depsLinea(d, F.severidad[d.severidad] || d.severidad)).join("; ") + ".",
          arreglo: F.actualizar(resto.map(textoArreglo)), donde: "package.json",
        });
      }
      datos.librerias = graves.map((d) => ({ nombre: d.nombre, version: d.version, severidad: d.severidad, avisos: d.avisos }));
      const soloDev = todo ? restar(todo.conteo, web.conteo) : null;
      if (soloDev && (soloDev.critical || soloDev.high)) {
        add({ id: "deps.desarrollo", area: "seguridad", nivel: "amarillo", ...TEXTOS["deps.desarrollo"], explicacion: F.depsDesarrollo(soloDev.critical + soloDev.high) + TEXTOS["deps.desarrollo"].explicacion, donde: "package.json (devDependencies)", urgencia: "cuando se pueda" });
      }
    }
  } else if (existeEnRef("package.json") && /"dependencies"\s*:\s*\{\s*"/.test(git(["show", `${ref}:package.json`]))) {
    notas.push(F.notaSinLock);
  }

  // Python
  const req = ["requirements.txt"].find((f) => existeEnRef(f));
  if (req) {
    const f = join(tmp, "requirements.txt");
    writeFileSync(f, git(["show", `${ref}:${req}`]));
    const r = spawnSync("uvx", ["--quiet", "pip-audit", "-r", f, "--format", "json", "--progress-spinner", "off"], { encoding: "utf8", shell: process.platform === "win32", timeout: 180000 });
    if (r.status === null || r.error || !r.stdout) notas.push(F.notaSinUv);
    else {
      try {
        const j = JSON.parse(r.stdout);
        for (const d of j.dependencies || []) {
          if (d.vulns?.length) add({ id: `deps.py.${d.name}`, area: "seguridad", nivel: "amarillo", titulo: F.depsPyTitulo(d.name, d.version, d.vulns.length), explicacion: TEXTOS["deps"].explicacion, arreglo: F.depsPyArreglo(d.vulns[0].fix_versions?.at(-1)), donde: req, urgencia: "cuando se pueda" });
        }
      } catch {}
    }
  }
}

function auditNpm(dir, soloWeb) {
  const a = ["audit", "--json", "--package-lock-only"];
  if (soloWeb) a.push("--omit=dev");
  const r = spawnSync("npm", a, { cwd: dir, encoding: "utf8", shell: process.platform === "win32", maxBuffer: 64 << 20, timeout: 180000 });
  let j;
  try { j = JSON.parse(r.stdout); } catch { notas.push(F.notaNpmAudit); return null; }
  const v = j.vulnerabilities || {};
  const conteo = j.metadata?.vulnerabilities || {};
  // Group each vulnerability under the direct dependency it comes from
  const directas = new Map();
  const orden = ["info", "low", "moderate", "high", "critical"];
  // Climb the lockfile's dependency tree (npm audit's "effects" field does not
  // always record the full chain) up to the dependencies the web declares.
  let lock = {};
  try { lock = JSON.parse(readFileSync(join(dir, "package-lock.json"), "utf8")); } catch {}
  const raiz = lock.packages?.[""] || {};
  const raices = new Set(Object.keys(soloWeb ? raiz.dependencies || {} : { ...raiz.dependencies, ...raiz.devDependencies }));
  const padres = new Map();
  for (const [clave, p] of Object.entries(lock.packages || {})) {
    if (!clave) continue;
    const nombre = clave.split("node_modules/").at(-1);
    for (const h of Object.keys({ ...p.dependencies, ...p.optionalDependencies, ...p.peerDependencies })) {
      if (!padres.has(h)) padres.set(h, new Set());
      padres.get(h).add(nombre);
    }
  }
  // Each vulnerability is counted once, under the nearest declared dependency.
  // npm audit itself flags it as vulnerable (that is what npm audit fix would touch).
  const vulnerables = new Set([...raices].filter((r) => v[r]));
  const subir = (nombre) => {
    if (raices.has(nombre)) return [nombre];
    for (const objetivo of [vulnerables, raices]) {
      const vistos = new Set([nombre]);
      let nivel = [nombre];
      while (nivel.length) {
        const siguiente = [];
        for (const n of nivel) for (const p of padres.get(n) || []) {
          if (vistos.has(p)) continue;
          vistos.add(p);
          siguiente.push(p);
        }
        const hit = siguiente.filter((p) => objetivo.has(p)).sort();
        if (hit.length) return [hit[0]];
        nivel = siguiente;
      }
    }
    return [nombre];
  };
  for (const [nombre, x] of Object.entries(v)) {
    const avisos = (x.via || []).filter((y) => typeof y === "object").length;
    for (const d of new Set(subir(nombre))) {
      const cur = directas.get(d) || { nombre: d, severidad: "info", avisos: 0, version: null, arreglo: null };
      if (orden.indexOf(x.severity) > orden.indexOf(cur.severidad)) cur.severidad = x.severity;
      cur.avisos += avisos;
      const fa = v[d]?.fixAvailable;
      if (fa && typeof fa === "object") cur.arreglo = { nombre: fa.name, version: fa.version, mayor: fa.isSemVerMajor };
      else if (fa === true) cur.arreglo = { nombre: d, version: F.ultimaCompatible, mayor: false };
      // The direct dependency's vulnerable range: if it reaches a higher major, part of the fix is a big jump
      const tope = /<=?\s*(\d+)\.\d+\.\d+\s*$/.exec(v[d]?.range || "") || /-\s*(\d+)\.\d+\.\d+\s*$/.exec(v[d]?.range || "");
      if (tope) cur.topeMayor = Number(tope[1]);
      directas.set(d, cur);
    }
  }
  // Installed version, read from the lockfile
  try {
    for (const d of directas.values()) {
      d.version = lock.packages?.[`node_modules/${d.nombre}`]?.version || null;
      const mayor = Number((d.version || "0").split(".")[0]);
      if (d.arreglo && !d.arreglo.mayor && d.topeMayor > mayor) {
        d.arreglo = { ...d.arreglo, parcial: true, version: F.arregloParcial(d.topeMayor), mayor: true };
      }
    }
  } catch {}
  return { conteo, directas: [...directas.values()].sort((a, b) => orden.indexOf(b.severidad) - orden.indexOf(a.severidad)) };
}

function comprobarCI() {
  const remoto = spawnSync("git", ["-C", repo, "remote", "get-url", "origin"], { encoding: "utf8" }).stdout?.trim() || "";
  const m = /github\.com[:/]([^/]+\/[^/]+?)(?:\.git)?\/?$/.exec(remoto);
  if (!m) return;
  const sha = git(["rev-parse", ref]).trim();
  const r = spawnSync("gh", ["run", "list", "-R", m[1], "--commit", sha, "--json", "name,status,conclusion,url", "--limit", "20"], { encoding: "utf8", shell: process.platform === "win32" });
  if (r.status !== 0) { notas.push(F.notaSinGh); noComprobado.add("ci."); return; }
  // Without the review's own workflow, which can be running right now
  const runs = JSON.parse(r.stdout || "[]").filter((x) => !/^revisa\b/i.test(x.name));
  datos.ci = runs.map((x) => ({ nombre: x.name, estado: x.conclusion || x.status }));
  if (!runs.length) {
    const flujos = spawnSync("git", ["-C", repo, "ls-tree", "--name-only", `${ref}:.github/workflows`], { encoding: "utf8" }).stdout?.trim();
    if (!flujos) add({ id: "ci.no-hay", area: "funciona", nivel: "amarillo", ...TEXTOS["ci.no-hay"], donde: m[1] });
    return;
  }
  for (const x of runs) {
    if (x.conclusion === "failure") add({ id: `ci.fallo:${x.name}`, area: "funciona", nivel: "rojo", ...TEXTOS["ci.fallo"], titulo: F.ciFalloTitulo(x.name), donde: x.url });
  }
}

// ═════════════════════════════════════════════════════════════
// Speed and accessibility
// ═════════════════════════════════════════════════════════════
async function comprobarRendimiento() {
  if (modoLH === "off") { notas.push(F.notaLhOff); noComprobado.add("lh."); noComprobado.add("campo."); return; }
  const paginas = await elegirPaginas();
  const informes = [];
  for (const p of paginas) {
    const url = new URL(p.ruta, origen).href;
    let lhr = modoLH === "psi" ? await psi(url) : lighthouseLocal(url, p.idioma);
    if (lhr && lhr.categories?.performance?.score < 0.5 && modoLH === "local") {
      const otra = lighthouseLocal(url, p.idioma); // la nota varía: repetir y quedarse con la mejor
      if (otra && otra.categories.performance.score > lhr.categories.performance.score) lhr = otra;
    }
    if (!lhr) { notas.push(F.notaNoMedida(p.ruta)); continue; }
    informes.push({ ruta: p.ruta, lhr });
    writeFileSync(join(outDir, `lighthouse${p.ruta.replace(/[^a-z0-9]+/gi, "_")}.json`), JSON.stringify(lhr));
  }
  datos.lighthouse = {};
  const fallosPorPagina = [];
  for (const { ruta, lhr } of informes) {
    const c = lhr.categories;
    const n = (k) => (c[k] ? Math.round(c[k].score * 100) : null);
    const final = new URL(lhr.finalDisplayedUrl || lhr.finalUrl).pathname;
    datos.lighthouse[ruta] = { perf: n("performance"), a11y: n("accessibility"), bp: n("best-practices"), seo: n("seo"), lcp: lhr.audits["largest-contentful-paint"]?.displayValue, final: final !== new URL(ruta, origen).pathname ? final : undefined };
    if (datos.lighthouse[ruta].final) notas.push(F.notaRedirige(ruta, final));
    const fallos = new Map();
    for (const k of ["accessibility", "best-practices", "seo"]) {
      for (const r of c[k]?.auditRefs || []) {
        const a = lhr.audits[r.id];
        if (!a || a.score !== 0 || !(r.weight > 0)) continue;
        const elementos = (a.details?.items || []).slice(0, 3).map((i) => i.node?.snippet || i.node?.selector || i.url).filter(Boolean);
        fallos.set(r.id, { id: r.id, categoria: k, titulo: a.title, elementos });
      }
    }
    fallosPorPagina.push({ ruta, fallos });
  }
  // Failures shared by every page = shared components: counted once
  const todas = fallosPorPagina.length;
  const ids = new Map();
  for (const { ruta, fallos } of fallosPorPagina) for (const [id, f] of fallos) {
    const cur = ids.get(id) || { ...f, rutas: [] };
    cur.rutas.push(ruta);
    ids.set(id, cur);
  }
  for (const f of ids.values()) {
    const t = AUDITORIAS[f.id] ? { titulo: AUDITORIAS[f.id][0], explicacion: AUDITORIAS[f.id][1], arreglo: AUDITORIAS[f.id][2] } : { titulo: f.titulo.replace(/`/g, ""), ...F.auditoriaDesconocida };
    const comun = todas > 1 && f.rutas.length === todas;
    add({
      id: `lh.${f.id}`,
      area: f.categoria === "accessibility" ? "accesibilidad" : "calidad",
      nivel: "amarillo",
      titulo: t.titulo,
      explicacion: t.explicacion,
      arreglo: t.arreglo,
      donde: (comun ? F.piezaComun : f.rutas.join(", ")) + (f.elementos.length ? `: ${f.elementos[0].slice(0, 140)}` : ""),
      urgencia: "cuando se pueda",
    });
  }
  for (const [ruta, s] of Object.entries(datos.lighthouse)) {
    if (s.perf !== null && s.perf < 50) add({ id: `lh.lenta:${ruta}`, area: "velocidad", nivel: "rojo", ...TEXTOS["lh.lenta"], titulo: F.lentaMuy(ruta, s.perf), explicacion: TEXTOS["lh.lenta"].explicacion + F.tarda(s.lcp), donde: ruta, urgencia: "esta semana" });
    else if (s.perf !== null && s.perf < 80) add({ id: `lh.lenta:${ruta}`, area: "velocidad", nivel: "amarillo", ...TEXTOS["lh.lenta"], titulo: F.lentaAlgo(ruta, s.perf), explicacion: TEXTOS["lh.lenta"].explicacion + F.tarda(s.lcp), donde: ruta });
    if (s.a11y !== null && s.a11y < 75) add({ id: `lh.accesibilidad-baja:${ruta}`, area: "accesibilidad", nivel: "rojo", ...TEXTOS["lh.accesibilidad-baja"], titulo: F.accesibilidadBaja(ruta, s.a11y), donde: ruta, urgencia: "esta semana" });
  }

  // Real-visitor data
  if (args.campo && !esLocal && !process.env.PSI_API_KEY) {
    notas.push(F.notaCampoSinClave);
    noComprobado.add("campo.");
  } else if (args.campo && !esLocal) {
    const j = await psiBruto(origen + "/");
    const le = j?.originLoadingExperience || j?.loadingExperience;
    if (le?.metrics) {
      const m = le.metrics;
      datos.campo = {
        lcp_ms: m.LARGEST_CONTENTFUL_PAINT_MS?.percentile,
        inp_ms: m.INTERACTION_TO_NEXT_PAINT?.percentile,
        cls: m.CUMULATIVE_LAYOUT_SHIFT_SCORE?.percentile / 100,
        veredicto: le.overall_category,
      };
      if (le.overall_category === "SLOW") add({ id: "campo.lenta", area: "velocidad", nivel: "rojo", ...TEXTOS["campo.lenta"], donde: origen, urgencia: "esta semana" });
      else if (le.overall_category === "AVERAGE") add({ id: "campo.lenta", area: "velocidad", nivel: "amarillo", ...TEXTOS["campo.lenta"], donde: origen });
    } else if (j) {
      notas.push(F.notaCampoSinDatos);
    }
  }
}

async function elegirPaginas() {
  if (args.pages) return args.pages.split(",").map((r) => ({ ruta: r.trim(), idioma: config.idioma }));
  if (config.paginas?.length) return config.paginas.map((p) => (typeof p === "string" ? { ruta: p, idioma: config.idioma } : p));
  const rutas = new Set(["/"]);
  const sm = await pedir(origen + "/sitemap.xml");
  if (sm?.ok) {
    const locs = [...(await sm.text()).matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
    // One per "template": first URL for each first-level path segment
    const vistos = new Set();
    for (const l of locs) {
      try {
        const u = new URL(l);
        if (u.origin !== origen) continue;
        const seg = u.pathname.split("/").filter(Boolean)[0] || "";
        if (vistos.has(seg)) continue;
        vistos.add(seg);
        rutas.add(u.pathname);
      } catch {}
      if (rutas.size >= 5) break;
    }
  }
  return [...rutas].map((r) => ({ ruta: r, idioma: config.idioma }));
}

function lighthouseLocal(url, idioma) {
  const f = join(mkdtempSync(join(tmpdir(), "revisa-lh-")), "lh.json");
  const flags = `--headless=new --no-sandbox${idioma ? ` --lang=${idioma}` : ""}`;
  const r = spawnSync("npx", ["-y", "lighthouse@12", url, "--only-categories=performance,accessibility,best-practices,seo", "--output=json", `--output-path=${f}`, "--quiet", `--chrome-flags="${flags}"`], { encoding: "utf8", shell: true, timeout: 240000 });
  if (!existsSync(f)) { if (r.stderr) notas.push(F.notaLighthouse(r.stderr.split("\n").find((l) => /error/i.test(l)))); return null; }
  return JSON.parse(readFileSync(f, "utf8"));
}

async function psiBruto(url) {
  const q = new URLSearchParams({ url, strategy: "mobile" });
  for (const c of ["PERFORMANCE", "ACCESSIBILITY", "BEST_PRACTICES", "SEO"]) q.append("category", c);
  if (process.env.PSI_API_KEY) q.set("key", process.env.PSI_API_KEY);
  const r = await pedir(`https://www.googleapis.com/pagespeedonline/v5/runPagespeed?${q}`, {}, 120000);
  if (!r?.ok) { notas.push(F.notaPsi(r?.status)); return null; }
  return r.json();
}
async function psi(url) { return (await psiBruto(url))?.lighthouseResult || null; }

// ═════════════════════════════════════════════════════════════
// Result, comparison and report
// ═════════════════════════════════════════════════════════════
function construirResultado() {
  // Known notices that do not apply: always (config ignorar.hallazgos) or only in
  // previews (noindex is right there; ignorar.preview for each web's own ones).
  const fuera = [...(config.ignorar?.hallazgos || []), ...(args.preview ? ["lh.is-crawlable", ...(config.ignorar?.preview || [])] : [])];
  for (let i = hallazgos.length - 1; i >= 0; i--) if (fuera.some((p) => hallazgos[i].id.startsWith(p))) hallazgos.splice(i, 1);
  // A preview runs in another environment (no production cache, other servers): its
  // speed is not comparable to production's. In a PR, speed is only reported if it is
  // serious (red); the fine measurement is done by the production pass after publishing.
  if (args.preview) {
    for (let i = hallazgos.length - 1; i >= 0; i--) if (hallazgos[i].id.startsWith("lh.lenta:") && hallazgos[i].nivel === "amarillo") hallazgos.splice(i, 1);
  }
  if (!args.campo) noComprobado.add("campo.");
  const areas = { funciona: "verde", seguridad: "verde", privacidad: "verde", velocidad: "verde", accesibilidad: "verde", ...(datos.buscador ? { buscador: "verde" } : {}) };
  const peor = (a, b) => (["verde", "amarillo", "rojo"].indexOf(b) > ["verde", "amarillo", "rojo"].indexOf(a) ? b : a);
  for (const h of hallazgos) areas[areaDe(h)] = peor(areas[areaDe(h)], h.nivel);
  if (modoLH === "off") { areas.velocidad = "sin-medir"; areas.accesibilidad = hallazgos.some((h) => areaDe(h) === "accesibilidad") ? areas.accesibilidad : "sin-medir"; }
  if (noComprobado.has("privacidad.") && !hallazgos.some((h) => areaDe(h) === "privacidad")) areas.privacidad = "sin-medir";
  const veredicto = Object.values(areas).reduce((a, b) => (["verde", "amarillo", "rojo"].includes(b) ? peor(a, b) : a), "verde");
  const orden = { rojo: 0, amarillo: 1 };
  const urg = { hoy: 0, "esta semana": 1, "cuando se pueda": 2 };
  hallazgos.sort((a, b) => orden[a.nivel] - orden[b.nivel] || urg[a.urgencia] - urg[b.urgencia]);
  return { ...datos, idioma, veredicto, areas, hallazgos, notas, noComprobado: [...noComprobado] };
}

// The report's area for a finding, or for the id of one that is no longer there
function areaDe(h) {
  const id = typeof h === "string" ? h : h.id;
  if (typeof h === "object" && h.area && h.area !== "calidad") return h.area;
  if (/^(web\.(no-responde|error-servidor|certificado|enlaces)|ci\.)/.test(id)) return "funciona";
  if (/^(lh\.lenta|campo\.)/.test(id)) return "velocidad";
  if (id.startsWith("lh.")) return "accesibilidad";
  if (id.startsWith("privacidad.")) return "privacidad";
  if (id.startsWith("buscador.")) return "buscador";
  return "seguridad";
}

function lineasHistorial() {
  if (!args.history || !existsSync(args.history)) return [];
  return readFileSync(args.history, "utf8").split("\n").filter(Boolean).map((l) => { try { return JSON.parse(l); } catch { return null; } }).filter(Boolean);
}
function leerAnterior() {
  const alcance = args["comparar-con"] || datos.alcance;
  return lineasHistorial().reverse().find((l) => l.alcance === alcance && Array.isArray(l.ids)) || null;
}

function compararCon(anterior, r) {
  if (!anterior) return { primera: true };
  const antes = new Set(anterior.ids);
  const ahora = new Set(r.hallazgos.map((h) => h.id));
  const nuevos = r.hallazgos.filter((h) => !antes.has(h.id)).map((h) => h.id);
  // What this run did not look at (a preview skips the hosting checks, no Chrome…) is not a fix
  const noMedido = (id) => [...noComprobado].some((p) => id.startsWith(p));
  const arreglados = [...antes].filter((id) => !ahora.has(id) && !noMedido(id));
  const igual = [...ahora].filter((id) => antes.has(id));
  const notas = {};
  for (const [ruta, s] of Object.entries(r.lighthouse || {})) {
    const a = anterior.lighthouse?.[ruta];
    if (!a) continue;
    if (s.perf !== null && a.perf !== null && Math.abs(s.perf - a.perf) >= 10) notas[ruta] = `perf ${a.perf} → ${s.perf}`;
    if (s.a11y !== null && a.a11y !== null && s.a11y !== a.a11y) notas[ruta] = [notas[ruta], `a11y ${a.a11y} → ${s.a11y}`].filter(Boolean).join(", ");
  }
  const concluidos = (r.arreglos || []).some((a) => a.estado !== "pendiente");
  return { desde: anterior.fecha, nuevos, arreglados, igual: igual.length, notas, hayCambios: nuevos.length > 0 || arreglados.length > 0 || concluidos || r.veredicto !== anterior.veredicto };
}

function resumenHistorial(r) {
  return { fecha: r.fecha, alcance: r.alcance, commit: r.commit, veredicto: r.veredicto, areas: r.areas, lighthouse: r.lighthouse, campo: r.campo, ids: r.hallazgos.map((h) => h.id), problemas: r.hallazgos.map((h) => h.titulo),
    ...(r.buscador ? { buscador: { clics: r.buscador.clics, impresiones: r.buscador.impresiones, posicion: r.buscador.posicion } } : {}),
    ...(r.arreglos?.some((a) => a.estado !== "pendiente") ? { arreglos: r.arreglos.filter((a) => a.estado !== "pendiente").map(({ pr, estado, ids, siguen, medidas }) => ({ pr, estado, ids, siguen, medidas })) } : {}) };
}

function informe(r) {
  const color = { verde: "🟢", amarillo: "🟡", rojo: "🔴", "sin-medir": "⚪" };
  const rojos = r.hallazgos.filter((h) => h.nivel === "rojo");
  const esPR = /^pr/i.test(r.alcance);
  const nuevos = r.cambios && !r.cambios.primera ? r.cambios.nuevos.length : null;
  const frase = esPR
    ? r.veredicto === "verde" ? F.pr.verde
      : r.veredicto === "amarillo" ? (nuevos === 0 ? F.pr.sinNuevos : nuevos ? F.pr.conNuevos(nuevos) : F.pr.avisos)
      : F.pr.rojo(rojos[0].titulo)
    : r.veredicto === "verde" ? F.web.verde
      : r.veredicto === "amarillo" ? F.web.amarillo(r.hallazgos.length)
      : F.web.rojo(rojos.length, rojos[0].titulo);
  const resumenArea = (area) => {
    const hs = r.hallazgos.filter((h) => areaDe(h) === area);
    if (area === "funciona") {
      if (hs.length) return hs.map((h) => h.titulo).join("; ");
      const p = [];
      if (!repo) p.push(F.sinCodigo);
      else {
        const ok = (r.ci || []).filter((x) => x.estado === "success").length;
        const enCurso = (r.ci || []).filter((x) => ["in_progress", "queued", "pending", "waiting", "requested"].includes(x.estado)).length;
        p.push(!r.ci?.length ? F.ciSinRuns : [F.ciVerdes(ok, r.ci.length), enCurso && F.ciEnCurso(enCurso)].filter(Boolean).join(", "));
      }
      if (r.certificadoDias !== undefined) p.push(F.certificadoResumen(r.certificadoDias));
      if (r.enlaces?.comprobados) p.push(F.enlacesResumen(r.enlaces.comprobados));
      return p.join("; ");
    }
    if (area === "seguridad") {
      const p = [];
      if (r.secretos !== undefined) p.push(F.clavesEnCodigo(r.secretos));
      if (r.privadasComprobadas) p.push(hs.some((h) => h.id.startsWith("web.privada")) ? F.privadasAbiertas : F.privadasCerradas);
      if (r.correo && !hs.some((h) => h.id.startsWith("correo."))) p.push(F.correoBien);
      const otros = hs.filter((h) => !h.id.startsWith("codigo.secreto") && !h.id.startsWith("web.privada")).length;
      if (otros) p.push(F.avisos(otros));
      return p.join("; ") || F.nadaQueSenalar;
    }
    if (area === "buscador") {
      return F.buscadorResumen(r.buscador) + (hs.length ? `; ${F.avisos(hs.length)}` : "");
    }
    if (area === "privacidad") {
      if (hs.length) return hs.map((h) => h.titulo).join("; ");
      return r.privacidad ? F.privacidadBien : F.sinMedir;
    }
    const lh = Object.values(r.lighthouse || {});
    if (!lh.length) return F.sinMedir;
    const k = area === "velocidad" ? "perf" : "a11y";
    const vals = lh.map((s) => s[k]).filter((x) => x !== null);
    const rango = vals.length ? F.rango(Math.min(...vals) === Math.max(...vals) ? vals[0] : `${Math.min(...vals)}-${Math.max(...vals)}`, vals.length) : F.sinMedir;
    if (area === "velocidad" && r.campo) return `${rango}; ${F.campo(r.campo.veredicto)}`;
    return rango + (hs.length && area === "accesibilidad" ? `; ${F.fallos(hs.length)}` : "");
  };
  const cambio = (area) => {
    if (!r.cambios || r.cambios.primera) return "";
    const ids = (lista) => lista.filter((id) => areaDe(r.hallazgos.find((x) => x.id === id) || id) === area);
    const n = ids(r.cambios.nuevos).length, a = ids(r.cambios.arreglados).length;
    return [n && F.nuevos(n), a && F.arreglados(a)].filter(Boolean).join(", ") || F.igual;
  };
  let md = `**${F.veredicto}: ${color[r.veredicto]} ${frase}**\n\n| | | |\n| --- | --- | --- |\n`;
  for (const a of Object.keys(F.areas)) if (r.areas[a]) md += `| ${color[r.areas[a]]} ${F.areas[a]} | ${resumenArea(a)} | ${cambio(a)} |\n`;
  if (r.cambios && !r.cambios.primera && r.cambios.arreglados.length) md += `\n**${F.arregla(esPR, r.cambios.desde, r.cambios.arreglados.length)}**\n`;
  const concluidos = (r.arreglos || []).filter((a) => a.estado !== "pendiente");
  if (concluidos.length) {
    md += `\n### ${F.arreglosComprobados}\n\n`;
    for (const a of concluidos) {
      const titulos = (a.siguen || []).map((id) => r.hallazgos.find((h) => h.id === id || h.id.startsWith(id + ":"))?.titulo).filter(Boolean);
      md += `- ${a.estado === "funciono" ? "✅" : "❌"} [#${a.pr}](${a.url}) ${a.titulo}: ${a.estado === "funciono" ? F.arregloFunciono(a.medidas) : F.arregloNoFunciono(titulos)}\n`;
    }
  }

  if (r.hallazgos.length) {
    md += `\n### ${F.queArreglar}\n`;
    r.hallazgos.forEach((h, i) => {
      const nuevo = r.cambios && !r.cambios.primera && r.cambios.nuevos.includes(h.id) ? ` *(${F.nuevo})*` : "";
      md += `\n**${i + 1}. ${h.titulo}.**${nuevo} ${h.explicacion} ${F.urgenciaEtiqueta}: ${F.urgencia[h.urgencia] || h.urgencia}. ${h.arreglo}${h.donde ? ` ${F.donde}: \`${h.donde}\`.` : ""}\n`;
    });
  }
  if (r.notas.length) md += `\n${r.notas.map((n) => `_${n}_`).join("\n")}\n`;
  return md;
}

// ═════════════════════════════════════════════════════════════
// Utilities
// ═════════════════════════════════════════════════════════════
function parseArgs(a) {
  const o = {};
  for (let i = 0; i < a.length; i++) {
    if (!a[i].startsWith("--")) continue;
    const k = a[i].slice(2);
    if (i + 1 < a.length && !a[i + 1].startsWith("--")) o[k] = a[++i];
    else o[k] = true;
  }
  return o;
}
function cargarConfig() {
  const rutas = [args.config, repo && join(repo, ".revisa.json"), !args.ci && join(homedir(), ".revisa", `${host}.json`)].filter(Boolean);
  for (const r of rutas) if (existsSync(r)) return JSON.parse(readFileSync(r, "utf8"));
  return {};
}
async function pedir(url, opts = {}, ms = 20000) {
  try {
    return await fetch(url, { ...opts, headers: { "user-agent": "revisa" , ...(opts.headers || {}) }, signal: AbortSignal.timeout(ms) });
  } catch { return null; }
}
function git(a) { return execFileSync("git", ["-C", repo, ...a], { encoding: "utf8", maxBuffer: 256 << 20 }); }
function existeEnRef(f) { return spawnSync("git", ["-C", repo, "cat-file", "-e", `${ref}:${f}`]).status === 0; }
function escapar(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); }
function restar(a, b) { const o = {}; for (const k of Object.keys(a)) o[k] = (a[k] || 0) - (b?.[k] || 0); return o; }
