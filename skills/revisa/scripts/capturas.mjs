#!/usr/bin/env node
// Screenshots of a web, on a phone and on a computer, with headless Chrome.
//
//   node capturas.mjs https://example.com <carpeta> [/ruta,/otra] [--idioma es-ES]
//
// Leaves <carpeta>/<ruta>-movil.png and <ruta>-escritorio.png for each path
// and prints the files it made. Used by the PR loop (production next to the
// preview) and by Claude to look at a change before giving it the OK.

import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { capturar as capturarConChrome } from "./chrome.mjs";

export function nombreCaptura(ruta, tamano) {
  return `${ruta.replace(/[^a-z0-9]+/gi, "_").replace(/^_+|_+$/g, "") || "portada"}-${tamano}.png`;
}

export function capturar(url, carpeta, { rutas = ["/"], idioma } = {}) {
  mkdirSync(carpeta, { recursive: true });
  const trabajos = rutas.flatMap((ruta) => ["movil", "escritorio"].map((d) => [new URL(ruta, url).href, resolve(carpeta, nombreCaptura(ruta, d)), d]));
  return capturarConChrome(trabajos, { idioma });
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const i = process.argv.indexOf("--idioma");
  const [url, carpeta, rutas] = process.argv.slice(2).filter((a, j) => !a.startsWith("--") && j + 2 !== i + 1);
  if (!url || !carpeta) {
    console.error("Uso: node capturas.mjs <url> <carpeta> [/ruta,/otra] [--idioma es-ES]");
    process.exit(2);
  }
  const hechas = await capturar(url, carpeta, { rutas: rutas ? rutas.split(",") : ["/"], idioma: i > 0 ? process.argv[i + 1] : undefined });
  if (!hechas.length) { console.error("No se ha podido hacer ninguna captura (¿está Chrome instalado?)."); process.exit(1); }
  console.log(hechas.join("\n"));
}
