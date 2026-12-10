#!/usr/bin/env node
// arreglos.mjs: once a week (or when you run it), Claude Code reads the open "revisa"
// issue of a repo and opens PRs with the safe fixes. It never merges: the person decides.
// The production pass then says whether each merged fix worked (revisa.mjs --arreglos).
//
// It runs on your own computer with your own `gh` and `claude` sessions, in a fresh clone
// it deletes afterwards: it does not touch your checkouts and needs no extra keys.
//
// Usage:
//   node arreglos.mjs --dominio example.com [--repo owner/name] [--max 3] [--modelo opus] [--prueba]
//
//   --dominio   reads ~/.revisa/<dominio>.json ("arreglos": { "repo", "max", "modelo" }) and
//               the notes in ~/.revisa/<dominio>.md, which go into the prompt
//   --repo      the GitHub repo (default: config arreglos.repo, or the remote of config.repo)
//   --prueba    a dry run: it reads and decides, but does not push, open PRs or comment
//
// Log: ~/.revisa/<dominio>-arreglos.log

import { spawn, spawnSync, execFileSync } from "node:child_process";
import { appendFileSync, existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";

const args = {};
for (let i = 2; i < process.argv.length; i++) {
  const k = process.argv[i];
  if (!k.startsWith("--")) continue;
  args[k.slice(2)] = process.argv[i + 1] && !process.argv[i + 1].startsWith("--") ? process.argv[++i] : true;
}
if (!args.dominio) { console.error("Falta --dominio. Uso: node arreglos.mjs --dominio example.com [--prueba]"); process.exit(2); }

const carpeta = join(homedir(), ".revisa");
const leer = (f) => (existsSync(f) ? readFileSync(f, "utf8") : null);
const config = JSON.parse(leer(join(carpeta, `${args.dominio}.json`)) || "{}");
const notas = leer(join(carpeta, `${args.dominio}.md`));
const registro = join(carpeta, `${args.dominio}-arreglos.log`);
const log = (t) => { appendFileSync(registro, t.endsWith("\n") ? t : t + "\n"); process.stdout.write(t.endsWith("\n") ? t : t + "\n"); };

const repo = args.repo || config.arreglos?.repo || remoteDe(config.repo);
if (!repo) { console.error("No sé qué repo de GitHub es: pásalo con --repo owner/name o ponlo en la config (arreglos.repo)."); process.exit(2); }
const max = Number(args.max || config.arreglos?.max || 3);
const modelo = args.modelo || config.arreglos?.modelo;
const prueba = Boolean(args.prueba);

log(`\n═══ ${new Date().toISOString()} · ${repo}${prueba ? " · PRUEBA" : ""}`);

// A fresh clone of its own (partial: full history, files on demand)
const dir = mkdtempSync(join(tmpdir(), "revisa-arreglos-"));
const clon = spawnSync("gh", ["repo", "clone", repo, dir, "--", "--filter=blob:none", "-q"], { encoding: "utf8" });
if (clon.status !== 0) { log(`No he podido clonar ${repo}: ${clon.stderr.trim()}`); process.exit(1); }
const rama = execFileSync("git", ["-C", dir, "rev-parse", "--abbrev-ref", "HEAD"], { encoding: "utf8" }).trim();

const plantilla = readFileSync(new URL("../loop/arreglos.md", import.meta.url), "utf8");
const prompt = plantilla
  .replaceAll("{{repo}}", repo)
  .replaceAll("{{url}}", config.url || `https://${args.dominio}`)
  .replaceAll("{{rama}}", rama)
  .replaceAll("{{max}}", String(max))
  .replace("{{notas}}", notas ? `- **Notas de esta web** (de pasadas anteriores; mandan sobre lo general):\n\n${notas.replace(/^/gm, "  > ")}\n` : "")
  .replace("{{prueba}}", prueba ? "\n**ESTO ES UNA PRUEBA.** No hagas push, no abras PRs, no crees etiquetas y no comentes en el issue. Haz todo lo demás (lee, decide, cambia el código en local y comprueba el build) y termina diciendo qué PRs abrirías, con su título y su marcador.\n" : "");

// What it may run without asking. Anything else is refused (nobody is there to approve it).
const permitidas = [
  "Read", "Edit", "Write", "Glob", "Grep",
  ...["status", "diff", "log", "show", "branch", "switch", "checkout", "add", "commit", "fetch", "rev-parse", "restore", "ls-files", "grep", "stash"].map((c) => `Bash(git ${c}:*)`),
  ...["issue list", "issue view", "pr list", "pr view", "pr diff", "pr checks", "run list", "run view"].map((c) => `Bash(gh ${c}:*)`),
  "Bash(npm ci:*)", "Bash(npm install:*)", "Bash(npm run:*)", "Bash(npm test:*)", "Bash(npm audit:*)", "Bash(npm ls:*)", "Bash(npm outdated:*)",
  "Bash(pnpm install:*)", "Bash(pnpm run:*)", "Bash(pnpm test:*)", "Bash(yarn install:*)", "Bash(yarn run:*)",
  "Bash(node:*)", "Bash(ls:*)", "Bash(cat:*)", "Bash(head:*)", "Bash(tail:*)", "Bash(wc:*)", "Bash(grep:*)", "Bash(find:*)", "Bash(sort:*)", "Bash(diff:*)", "Bash(mkdir:*)",
  ...(prueba ? [] : ["Bash(git push -u origin revisa/:*)", "Bash(git push origin revisa/:*)", "Bash(gh pr create:*)", "Bash(gh pr edit:*)", "Bash(gh label create:*)", "Bash(gh issue comment:*)"]),
];
const prohibidas = ["Bash(gh pr merge:*)", "Bash(gh api:*)", "Bash(gh release:*)", "Bash(gh secret:*)", "Bash(gh repo:*)", "Bash(git push --force:*)", "Bash(git push -f:*)", "Bash(npm publish:*)", "WebFetch", "WebSearch"];

const cli = ["-p", "--permission-mode", "default", "--allowedTools", ...permitidas, "--disallowedTools", ...prohibidas, "--output-format", "text", "--no-session-persistence"];
if (modelo) cli.push("--model", modelo);

const codigo = await new Promise((ok) => {
  const p = spawn("claude", cli, { cwd: dir, stdio: ["pipe", "pipe", "pipe"], shell: false });
  p.stdout.on("data", (d) => log(String(d)));
  p.stderr.on("data", (d) => log(String(d)));
  p.on("close", ok);
  p.on("error", (e) => { log(`No he podido lanzar claude: ${e.message}`); ok(1); });
  p.stdin.end(prompt);
});
log(`─── fin (código ${codigo})`);

process.chdir(tmpdir());
try { rmSync(dir, { recursive: true, force: true, maxRetries: 3 }); } catch {}
process.exit(codigo);

function remoteDe(ruta) {
  if (!ruta || !existsSync(ruta)) return null;
  try {
    const u = execFileSync("git", ["-C", ruta, "remote", "get-url", "origin"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
    return u.match(/github\.com[:/]([^/]+\/[^/]+?)(\.git)?$/)?.[1] || null;
  } catch { return null; }
}
