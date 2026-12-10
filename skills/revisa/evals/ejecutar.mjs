#!/usr/bin/env node
// Runs revisa.mjs against the test webs in evals/sitios/ and checks that it
// finds what it should (debe) and nothing it shouldn't (noDebe).
//
//   node evals/ejecutar.mjs            all of them
//   node evals/ejecutar.mjs sucio      just one
//   node evals/ejecutar.mjs --sin-navegador    skip everything that needs Chrome
//
// Each web: sitio/ (what gets served), servidor.json (headers, forced statuses,
// cookies, spa), repo/ (the code: it is committed into a temp git repo),
// config.json (the .revisa.json), simular.json (optional: fake DNS answers,
// certificate days, Search Console data and merged fix PRs, for what a local server cannot offer) and esperado.json
// ("lighthouse" / "navegador": true if it needs Chrome).
// Names starting with "dot-" become "." and __SK_LIVE__ becomes sk_live_
// (so this repo does not hold a .git folder or something that looks like a real key).

import { createServer } from "node:http";
import { cpSync, existsSync, mkdtempSync, readdirSync, readFileSync, renameSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, extname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { execFileSync, spawn } from "node:child_process";

const aqui = dirname(fileURLToPath(import.meta.url));
const sitios = join(aqui, "sitios");
const revisa = join(aqui, "..", "scripts", "revisa.mjs");
const sinLH = process.argv.includes("--sin-navegador") || process.argv.includes("--sin-lighthouse");
const filtro = process.argv.slice(2).filter((a) => !a.startsWith("--"));

const tipos = { ".html": "text/html; charset=utf-8", ".svg": "image/svg+xml", ".js": "text/javascript", ".css": "text/css", ".gif": "image/gif" };
let fallos = 0;

for (const nombre of readdirSync(sitios)) {
  if (filtro.length && !filtro.includes(nombre)) continue;
  const dir = join(sitios, nombre);
  const esperado = JSON.parse(readFileSync(join(dir, "esperado.json"), "utf8"));
  if ((esperado.lighthouse || esperado.navegador) && sinLH) { console.log(`- ${nombre}: saltada (--sin-navegador)`); continue; }

  const srv = JSON.parse(readFileSync(join(dir, "servidor.json"), "utf8"));
  const server = await servir(join(dir, "sitio"), srv);
  const url = `http://127.0.0.1:${server.address().port}`;

  const argv = [revisa, "--url", url, "--config", join(dir, "config.json"), "--ci", "--lighthouse", esperado.lighthouse ? "local" : "off", "--out", mkdtempSync(join(tmpdir(), "revisa-eval-out-"))];
  if (existsSync(join(dir, "repo"))) argv.push("--repo", repoTemporal(join(dir, "repo")));
  if (existsSync(join(dir, "simular.json"))) argv.push("--simular", join(dir, "simular.json"));
  if (sinLH) argv.push("--sin-navegador");
  // Async: the test server lives in this same process and must be able to answer
  const r = await new Promise((ok) => {
    const p = spawn(process.execPath, argv);
    let stderr = "";
    p.stderr.on("data", (d) => (stderr += d));
    p.stdout.on("data", () => {});
    p.on("close", () => ok({ stderr }));
  });
  server.close();
  const out = argv[argv.indexOf("--out") + 1];
  if (!existsSync(join(out, "resultado.json"))) { fallos++; console.log(`✗ ${nombre}: revisa.mjs no ha terminado\n${r.stderr}`); continue; }
  const res = JSON.parse(readFileSync(join(out, "resultado.json"), "utf8"));
  const ids = res.hallazgos.map((h) => h.id);

  const faltan = esperado.debe.filter((p) => !ids.some((id) => id.startsWith(p)));
  const sobran = ids.filter((id) => esperado.noDebe.some((p) => id.startsWith(p)));
  // Fix PRs (simulated): the verdict expected for each one
  const arreglos = Object.entries(esperado.arreglos || {}).map(([pr, e]) => [pr, e, (res.arreglos || []).find((a) => String(a.pr) === pr)?.estado]).filter(([, e, real]) => e !== real);
  if (faltan.length || sobran.length || arreglos.length) {
    fallos++;
    console.log(`✗ ${nombre}  (hallazgos: ${ids.join(", ") || "ninguno"}; resultado en ${out})`);
    for (const f of faltan) console.log(`    no ha encontrado: ${f}`);
    for (const s of sobran) console.log(`    falsa alarma:     ${s}`);
    for (const [pr, e, real] of arreglos) console.log(`    arreglo #${pr}: esperaba ${e}, ha dado ${real ?? "nada"}`);
  } else {
    console.log(`✓ ${nombre} (${esperado.debe.length} esperados, ${ids.length} hallazgos, veredicto ${res.veredicto})`);
  }
}
console.log(fallos ? `\n${fallos} con fallos` : "\nTodo bien");
process.exit(fallos ? 1 : 0);

function servir(raiz, srv) {
  const s = createServer((req, res) => {
    const ruta = decodeURIComponent(new URL(req.url, "http://x").pathname);
    const cabeceras = { ...(srv.cabeceras || {}) };
    if (srv.cookies) cabeceras["set-cookie"] = srv.cookies;
    if (srv.estados?.[ruta]) { res.writeHead(srv.estados[ruta], cabeceras); return res.end("no"); }
    let f = join(raiz, ruta.replace(/(^|\/)\./g, "$1dot-"));
    if (existsSync(f) && statSync(f).isDirectory()) f = join(f, "index.html");
    if (!existsSync(f)) {
      if (srv.spa) f = join(raiz, "index.html");
      else { res.writeHead(404, { ...cabeceras, "content-type": "text/html" }); return res.end("<h1>No existe</h1>"); }
    }
    res.writeHead(200, { ...cabeceras, "content-type": tipos[extname(f)] || "text/plain" });
    res.end(readFileSync(f));
  });
  return new Promise((ok) => s.listen(0, "127.0.0.1", () => ok(s)));
}

function repoTemporal(origen) {
  const d = mkdtempSync(join(tmpdir(), "revisa-eval-repo-"));
  cpSync(origen, d, { recursive: true });
  const renombrar = (p) => {
    for (const n of readdirSync(p)) {
      const ruta = join(p, n);
      if (statSync(ruta).isDirectory()) renombrar(ruta);
      else writeFileSync(ruta, readFileSync(ruta, "utf8").replaceAll("__SK_LIVE__", "sk_live_"));
      if (n.startsWith("dot-")) renameSync(ruta, join(p, "." + n.slice(4)));
    }
  };
  renombrar(d);
  const g = (...a) => execFileSync("git", ["-C", d, ...a], { stdio: "ignore" });
  g("init", "-q", "-b", "main");
  g("add", "-A", "-f");
  g("-c", "user.name=revisa", "-c", "user.email=revisa@example.invalid", "commit", "-q", "-m", "prueba");
  return d;
}
