// Headless Chrome through the DevTools protocol, with no dependencies (Node 22+ has
// WebSocket built in). Two uses:
//   visitar(url)   what a page loads and which cookies it sets before anyone touches anything
//   capturar(...)  screenshots on a phone and on a computer

import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

export function buscarChrome() {
  if (process.env.CHROME_PATH && existsSync(process.env.CHROME_PATH)) return process.env.CHROME_PATH;
  const candidatos = {
    win32: [
      join(process.env.PROGRAMFILES || "C:\\Program Files", "Google\\Chrome\\Application\\chrome.exe"),
      join(process.env["PROGRAMFILES(X86)"] || "C:\\Program Files (x86)", "Google\\Chrome\\Application\\chrome.exe"),
      join(process.env.LOCALAPPDATA || "", "Google\\Chrome\\Application\\chrome.exe"),
      join(process.env.PROGRAMFILES || "C:\\Program Files", "Chromium\\Application\\chrome.exe"),
    ],
    darwin: ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium"],
    linux: ["/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser", "/snap/bin/chromium"],
  }[process.platform] || [];
  return candidatos.find((c) => c && existsSync(c)) || null;
}

/** Opens Chrome, runs fn({ enviar, cargar, peticiones }) on a blank tab and closes it. null if there is no Chrome. */
async function conChrome(fn, { idioma } = {}) {
  const exe = buscarChrome();
  if (!exe || typeof WebSocket === "undefined") return null;
  const perfil = mkdtempSync(join(tmpdir(), "revisa-chrome-"));
  const puerto = 9300 + Math.floor(Math.random() * 600);
  const flags = [`--remote-debugging-port=${puerto}`, "--headless=new", "--no-sandbox", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--hide-scrollbars", `--user-data-dir=${perfil}`];
  if (idioma) flags.push(`--lang=${idioma}`);
  const proc = spawn(exe, [...flags, "about:blank"], { stdio: "ignore" });
  let ws;
  try {
    const page = await esperar(async () => {
      const r = await fetch(`http://127.0.0.1:${puerto}/json/list`);
      return (await r.json()).find((t) => t.type === "page");
    }, 15000);
    if (!page) return null;
    ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((ok, mal) => { ws.onopen = ok; ws.onerror = mal; });
    let id = 0;
    const pendientes = new Map();
    const peticiones = new Set();
    let alCargar = () => {};
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.id && pendientes.has(m.id)) { pendientes.get(m.id)(m.result || {}); pendientes.delete(m.id); }
      else if (m.method === "Network.requestWillBeSent") peticiones.add(m.params.request.url);
      else if (m.method === "Page.loadEventFired") alCargar();
    };
    const enviar = (method, params = {}) => new Promise((ok) => { const i = ++id; pendientes.set(i, ok); ws.send(JSON.stringify({ id: i, method, params })); });
    await enviar("Network.enable");
    await enviar("Page.enable");
    const cargar = async (url, esperaMs) => {
      const cargada = new Promise((ok) => (alCargar = ok));
      await enviar("Page.navigate", { url });
      await Promise.race([cargada, dormir(20000)]);
      await dormir(esperaMs); // scripts that load more scripts, fonts, animations
    };
    return await fn({ enviar, cargar, peticiones });
  } catch {
    return null;
  } finally {
    try { ws?.close(); } catch {}
    proc.kill();
    await dormir(500);
    try { rmSync(perfil, { recursive: true, force: true }); } catch {}
  }
}

/** Loads url without interacting: { peticiones: [url], cookies: [{ name, domain }] }, or null. */
export function visitar(url, { idioma, esperaMs = 4000 } = {}) {
  return conChrome(async ({ enviar, cargar, peticiones }) => {
    await cargar(url, esperaMs);
    const { cookies = [] } = await enviar("Network.getAllCookies");
    if (!peticiones.size) return null; // the page did not load: nothing to conclude
    return { peticiones: [...peticiones], cookies: cookies.map((c) => ({ name: c.name, domain: c.domain })) };
  }, { idioma });
}

const DISPOSITIVOS = {
  movil: { width: 390, height: 844, deviceScaleFactor: 2, mobile: true, ua: "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1" },
  escritorio: { width: 1366, height: 900, deviceScaleFactor: 1, mobile: false },
};

/** Saves one PNG per [url, file, device] in `trabajos`. Returns the files it made. */
export async function capturar(trabajos, { idioma, esperaMs = 3000 } = {}) {
  const hechas = await conChrome(async ({ enviar, cargar }) => {
    const out = [];
    // Computer first: once the phone's user agent is set, it stays for the session
    const orden = [...trabajos].sort((a, b) => (a[2] === "movil") - (b[2] === "movil"));
    for (const [url, fichero, dispositivo] of orden) {
      const d = DISPOSITIVOS[dispositivo];
      await enviar("Emulation.setDeviceMetricsOverride", { width: d.width, height: d.height, deviceScaleFactor: d.deviceScaleFactor, mobile: d.mobile });
      await enviar("Emulation.setTouchEmulationEnabled", { enabled: d.mobile });
      if (d.ua) await enviar("Network.setUserAgentOverride", { userAgent: d.ua });
      await cargar(url, esperaMs);
      const { data } = await enviar("Page.captureScreenshot", { format: "png" });
      if (data) { writeFileSync(fichero, Buffer.from(data, "base64")); out.push(fichero); }
    }
    return out;
  }, { idioma });
  return hechas || [];
}

const dormir = (ms) => new Promise((ok) => setTimeout(ok, ms));
async function esperar(fn, ms) {
  const fin = Date.now() + ms;
  while (Date.now() < fin) {
    try { const r = await fn(); if (r) return r; } catch {}
    await dormir(250);
  }
  return null;
}
