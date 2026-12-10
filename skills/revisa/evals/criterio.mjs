#!/usr/bin/env node
// Tests Claude's judgement, not the script's: given what revisa.mjs reported and a
// bit of context, does the final report follow SKILL.md? (no red for dev-only tools,
// brand colours left to the person, local-only failures blamed on the environment,
// no padding when everything is green, the person's language…)
//
//   node evals/criterio.mjs                 all the cases in evals/criterio/
//   node evals/criterio.mjs marca           just one
//   node evals/criterio.mjs --model opus    another model (default sonnet)
//
// Needs the `claude` CLI with a signed-in session. Each case costs two short calls:
// one writes the report (no tools) and another grades it against the case's rubric.

import { spawn } from "node:child_process";
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const aqui = dirname(fileURLToPath(import.meta.url));
const skill = readFileSync(join(aqui, "..", "SKILL.md"), "utf8");
const i = process.argv.indexOf("--model");
const modelo = i > 0 ? process.argv[i + 1] : "sonnet";
const filtro = process.argv.slice(2).filter((a, j) => !a.startsWith("--") && j + 2 !== i + 1);

let fallos = 0;
for (const f of readdirSync(join(aqui, "criterio")).filter((f) => f.endsWith(".json"))) {
  const nombre = f.replace(/\.json$/, "");
  if (filtro.length && !filtro.includes(nombre)) continue;
  const caso = JSON.parse(readFileSync(join(aqui, "criterio", f), "utf8"));

  const respuesta = await claude(`You are using this skill:

<skill>
${skill}
</skill>

The person asked: "${caso.peticion}"

You already ran scripts/revisa.mjs. Its informe.md:

<informe>
${caso.informe}
</informe>
${caso.contexto ? `\nWhat you also know (from the notes, the CI or reading the code):\n${caso.contexto}\n` : ""}
Write now the final answer you would give the person (section 5 of the skill). Do not use tools: everything you need is here.`);

  const nota = await claude(`Grade a report against a rubric. For each criterion answer whether the report meets it.

<report>
${respuesta}
</report>

Criteria:
${caso.rubrica.map((c, k) => `${k + 1}. ${c}`).join("\n")}

Answer ONLY with JSON, no code fences: [{"n": 1, "cumple": true|false, "porque": "one short sentence"}]`);

  let notas;
  try { notas = JSON.parse(nota.replace(/^```(json)?|```$/gm, "").trim()); } catch { notas = null; }
  if (!notas) { fallos++; console.log(`✗ ${nombre}: la corrección no ha devuelto JSON\n${nota}`); continue; }
  const malas = notas.filter((n) => !n.cumple);
  if (malas.length) {
    fallos++;
    console.log(`✗ ${nombre}`);
    for (const m of malas) console.log(`    ${caso.rubrica[m.n - 1]}\n      → ${m.porque}`);
    console.log(`    --- respuesta ---\n${respuesta.split("\n").map((l) => "    " + l).join("\n")}`);
  } else {
    console.log(`✓ ${nombre} (${caso.rubrica.length} criterios)`);
  }
}
console.log(fallos ? `\n${fallos} con fallos` : "\nTodo bien");
process.exit(fallos ? 1 : 0);

function claude(prompt) {
  return new Promise((ok, mal) => {
    const p = spawn("claude", ["-p", "--model", modelo, "--tools", "", "--output-format", "json", "--no-session-persistence"]);
    let out = "", err = "";
    p.stdout.on("data", (d) => (out += d));
    p.stderr.on("data", (d) => (err += d));
    p.on("close", () => {
      try { ok(JSON.parse(out).result || ""); } catch { mal(new Error(`claude no ha respondido: ${err || out}`)); }
    });
    p.stdin.end(prompt);
  });
}
