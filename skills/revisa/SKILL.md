---
name: revisa
description: Revisar una web (y, si hay, su código) y decir en lenguaje llano, con un semáforo, si se puede fiar de ella - que funcione, seguridad, privacidad, velocidad y accesibilidad - con una propuesta de arreglo para cada problema. Pensada para quien no programa. Úsala cuando pidan "revisa", "/revisa", "revisa mi web", "¿me puedo fiar de este PR?", "¿esto está bien?" o "revisa example.com", aunque no digan "skill".
---

# /revisa

Esta skill existe para que alguien que no programa pueda fiarse de su web sin leer el código. Lo que importa es que el veredicto sea **cierto y entendible**. Un aviso que no se entiende, o que luego resulta no importar, cuesta más confianza que uno que se calla. Ante la duda, verifica antes de marcar algo como problema.

Escribe el informe en el idioma de la persona (y pásale al script `--idioma en` si no es español: hoy hay `es` y `en`).

Las comprobaciones fijas las hace `scripts/revisa.mjs` (Node 22+, sin dependencias; usa el Chrome que haya instalado). Tú pones lo que pide criterio: elegir qué revisar, verificar lo dudoso, leer el código de un PR y explicar.

## 1. Qué revisar

Necesitas una **URL** y, si existe, el **código** (un repo local o en GitHub). Saca de la petición lo que haya y pregunta solo lo que falte, en una frase.

| Petición | Web que se mide | Código |
| --- | --- | --- |
| "revisa example.com" | esa web publicada | el repo de esa web, si lo encuentras |
| "revisa el PR 12" / un enlace a un PR | la preview del PR, si el repo publica una (búscala en los comentarios y checks del PR) | el PR (`--ref` la rama del PR, `--diff` la rama principal) |
| "revisa este repo" | la web en producción, si sabes cuál es | la rama principal |

**Encontrar el repo de una web:** busca en las carpetas de proyectos de la persona checkouts cuyo `git remote` o cuya configuración (`CNAME`, `package.json` → `homepage`, `astro.config.*` / `next.config.*` → `site`, `wrangler.*` → `routes`, `netlify.toml`, `vercel.json`) mencionen el dominio. Si hay varios checkouts del mismo repo, usa el principal en modo lectura y no toques los demás: pueden ser de otras tareas. Si no aparece, pregunta. Si no hay código, la revisión es solo de la web publicada.

**¿Es su web?** Si no está claro que sea suya (o de alguien que le ha dado permiso), no pases `--propia`: el script se queda en comprobaciones pasivas.

## 2. Lo que la skill sabe de cada web

Vive fuera del repo, en `~/.revisa/`:

- `<dominio>.json`: **la configuración del script**. Si no existe, créala la primera vez:
  ```json
  {
    "propia": true,
    "repo": "<ruta del checkout principal>",
    "paginas": [{ "ruta": "/", "idioma": "es-ES" }, { "ruta": "/blog/", "idioma": "es-ES" }],
    "privadas": ["/clientes/", "/clientes/acme/propuesta.pdf"],
    "hostsAlternativos": ["https://<proyecto>.pages.dev"],
    "ignorar": {
      "secretos": ["sk-your-key-here"],
      "hallazgos": ["lh.link-text"],
      "preview": ["lh.errors-in-console"]
    }
  }
  ```
  - `paginas`: la portada y hasta cuatro más que representen las plantillas distintas (un artículo, precios o contacto, un listado), sacadas de `/sitemap.xml` o del menú. Con su `idioma`: muchas webs redirigen según el idioma del navegador, y sin él se mide la versión en el idioma de este ordenador. Si la web tiene varios idiomas, incluye una página de cada uno.
  - `privadas`: si la web tiene partes que no deberían ver todos (propuestas, área de clientes, panel, enlaces con clave), son lo más importante de la revisión. Localízalas en el código (middlewares, reglas de acceso, `noindex` en cabeceras) y pon rutas reales, también ficheros que cuelguen de ellas (PDF). El script las pide sin iniciar sesión, también en `hostsAlternativos` (la dirección del hosting, que a veces se salta la protección).
  - `ignorar`: falsos positivos ya comprobados. `secretos`, expresiones que descartan líneas de la búsqueda de claves; `hallazgos`, identificadores de aviso (o su principio) que no aplican a esta web; `preview`, los que solo salen en las previews (un widget que no admite el dominio de la preview, por ejemplo). Apunta en las notas por qué se ignora cada uno.
- `<dominio>.md`: **notas** que el script no usa y tú sí: cómo se publica (qué hace que algo llegue a producción: un merge, un fichero `VERSION`, un tag) para no tocarlo nunca sin permiso, dónde está el CI, cómo sale la URL de preview de un PR, avisos del entorno ("estos tests fallan en Windows por CRLF y en CI pasan"), checkouts que no tocar.
- `<dominio>.jsonl`: **historial**, lo escribe el script.

Léelos antes de empezar y amplíalos cuando una pasada enseñe algo nuevo.

## 3. Ejecutar el script

```bash
node <carpeta-de-esta-skill>/scripts/revisa.mjs --url https://example.com \
  --repo <checkout> --ref origin/main \
  --history ~/.revisa/example.com.jsonl --alcance web \
  --campo --out <carpeta-temporal>
```

- Lee la config de `~/.revisa/<dominio>.json` (o del `.revisa.json` del repo).
- Lee el código con `git` sobre la referencia que le digas, sin tocar el checkout. No hace falta instalar nada.
- Para un PR: `--url <preview> --preview --ref <rama-del-pr> --diff origin/main --alcance pr-12 --history <historial> --comparar-con web --no-guardar`. Las claves solo se buscan en las líneas añadidas, y el informe marca como *nuevo* lo que el PR añade respecto a la última revisión de producción. En modo `--preview` no se mide lo que depende del hosting (https, HSTS), se ignora el `noindex` de las previews y la velocidad solo se señala si es grave: una preview no corre en el mismo entorno que producción.
- `--campo` añade la velocidad que ven los visitantes reales (datos de Chrome). Necesita una clave gratuita de PageSpeed Insights en `PSI_API_KEY`; sin ella el script lo dice y sigue.
- **Google.** Si hay credenciales de Search Console (`"searchConsole": { "credenciales": "<ruta del JSON de una cuenta de servicio>" }` en la config, o `GSC_CREDENTIALS`), añade el área Google: visitas desde el buscador en 28 días frente a los 28 anteriores y, para las páginas que más pierden, el motivo (Google ya no la muestra y por qué, o las búsquedas en las que ha bajado de puesto). Si la persona usa Search Console y no está configurado, ofrécelo en una frase.
- `--arreglos` (con `gh`) comprueba los PRs de arreglos ya fusionados: los que llevan la etiqueta `revisa-arreglo` y el marcador `<!-- revisa-arreglo: ids -->`. Si el arreglo está en el código medido y el problema ya no aparece, funcionó; si sigue después de publicarse, no. Lo guarda en el historial.
- Además de lo de siempre, comprueba: cuántos días le quedan al **certificado** https; **enlaces rotos** (los de la portada y las páginas medidas, y el sitemap); si el **correo** del dominio está protegido contra suplantación (SPF y DMARC en el DNS; DKIM no se puede comprobar desde fuera sin saber el selector), y la **privacidad**: abre la portada en Chrome sin tocar nada y mira si carga servicios de seguimiento o pone sus cookies antes de aceptar el aviso.
- Tarda 1-2 minutos con Lighthouse (`--lighthouse off` para saltarlo, `psi` para medir con Google en vez de con el Chrome local).
- Deja `resultado.json` (todos los datos), `informe.md` (el informe con su semáforo) y el JSON de Lighthouse de cada página.

**Capturas.** `node scripts/capturas.mjs <url> <carpeta> [/ruta,/otra] [--idioma es-ES]` guarda cómo se ve cada página en un móvil y en un ordenador. Úsalo para mirar tú un cambio visual (abre los PNG) antes de darlo por bueno: producción y preview, una al lado de la otra.

## 4. Lo que tienes que mirar tú

El script no tiene criterio. Antes de dar el informe:

1. **Lo que falla en local.** Si un test o el build fallan en este ordenador pero el CI pasa sobre el mismo commit, es del entorno (saltos de línea CRLF en Windows, versiones), no del código. Apúntalo en las notas.
2. **Librerías** (hallazgos `deps.*` con `revisar: true`). El script agrupa los avisos por la pieza que la web declara y dice si el arreglo es un salto de versión grande. Tú mira si los fallos graves aplican de verdad a cómo se usa aquí: busca en el código la función afectada. Si aplica y llega a la web, súbelo a rojo. Si no, explica en una frase por qué no corre prisa.
3. **El código de un PR.** Lee el diff buscando lo que puede hacer daño:
   - HTML sin escapar con datos que no son nuestros (`innerHTML`, `dangerouslySetInnerHTML`, `v-html`, `set:html`, `{@html}`, `|safe`);
   - endpoints o funciones de servidor nuevos: que validen la entrada, que los formularios tengan protección contra bots y límite de envíos, que los errores no devuelvan datos internos;
   - redirecciones que tomen el destino de la URL; `fetch` a URLs construidas con datos del visitante;
   - autenticación o permisos que se puedan saltar; datos personales que acaben en logs.

   Cada hallazgo, con `fichero:línea` y cómo se aprovecharía. Si no sabes explicar cómo se aprovecharía, no es rojo.
4. **Colores de marca.** Si un fallo de contraste viene de un color que se usa en toda la web, dilo: arreglarlo cambia el aspecto de toda la web, y esa decisión es de la persona.
5. **Privacidad** (`privacidad.antes-de-aceptar`). Comprueba que es verdad antes de afirmarlo: que la cookie o el servicio no sean imprescindibles para que la web funcione (una pasarela de pago, un chat que la persona ha pedido). Explica el riesgo en una frase, sin asesoramiento legal ni descargos.
6. **Correo** (`correo.suplantacion`). Si el dominio no envía correo, el arreglo es el corto (`v=spf1 -all` y DMARC `p=reject`). Si lo envía (un proveedor de newsletters, Google Workspace), el SPF tiene que incluir a esos proveedores y DMARC conviene subirlo poco a poco (`p=quarantine` antes de `p=reject`): dilo, porque un DMARC estricto mal hecho manda sus propios correos a spam.
7. **Google** (`buscador.caida`). Una caída de visitas no siempre es un fallo: puede ser la temporada, una página que tuvo un pico o la competencia. Mira las páginas que más pierden (`resultado.json` → `buscador.caen`, con sus búsquedas) y di cuál es la explicación más probable. Solo propón cambiar contenido si una página concreta ha bajado de puesto para su búsqueda principal.
8. **Lo que no aparece en el informe pero sabes por las notas** (algo pendiente de otra pasada, un aviso conocido): menciónalo en una línea.

## 5. El informe

Parte del `informe.md` del script, corregido con lo de la sección 4. En lenguaje llano, sin jerga; si hace falta un término, explícalo en media frase la primera vez. No añadas secciones, ni avisos legales, ni "recomendaciones generales". La forma:

```
**Veredicto: 🟢/🟡/🔴 + una frase.**

| | | |
| --- | --- | --- |
| 🟢 Funciona | … | cambio desde la última vez |
| 🟡 Seguridad | … | |
| 🟢 Privacidad | … | |
| 🟢 Velocidad | … | |
| 🟡 Accesibilidad | … | |
| 🟢 Google | … | |

### Lo que hay que arreglar
**1. Qué pasa.** Qué significa para la web o quien la visita. Urgencia: hoy / esta semana / cuando se pueda. Arreglo, en una frase. Dónde.
```

La fila Google solo sale con Search Console. El semáforo: **rojo** solo si hay un daño concreto que puedas explicar (no compila o falla el CI, un secreto expuesto, una zona privada abierta, un fallo de seguridad aprovechable, rendimiento por debajo de 50, accesibilidad por debajo de 75); **amarillo** si conviene arreglarlo pero no corre prisa; **verde** si no hay nada. Si todo está en verde, el informe es el veredicto y la tabla, y nada más: ni «no hay nada que arreglar», ni consejos para el futuro, ni recordatorios.

## 6. Arreglos

Al final, ofrece abrir un PR con los arreglos, en una frase, y espera el sí. Con el sí:

- Una rama `revisa/<tema>` desde la rama principal, en una copia de trabajo propia (`git worktree add`), nunca en el checkout de la persona. Para borrarla, sal antes de la carpeta (en Windows no se puede borrar la carpeta en la que está el shell).
- Un PR por tema, con la explicación en lenguaje llano arriba del todo y, al final de la descripción, la etiqueta `revisa-arreglo` y el marcador con los identificadores de lo que arregla (`<!-- revisa-arreglo: id-1, id-2 -->`, los `id` de `resultado.json`): así la siguiente pasada en producción comprueba si funcionó.
- No fusiones, no hagas push a la rama principal y no toques lo que publica en producción (lo dicen las notas), salvo que la persona lo pida expresamente.
- Cuando el CI y la preview estén listos, vuelve a pasar el script sobre la preview (`--alcance pr-N`) y di si el problema ha desaparecido.
- Si el arreglo cambia algo visible (colores, textos, maquetación), haz capturas de producción y de la preview con `scripts/capturas.mjs` y míralas antes de darlo por bueno.

## 7. El loop: que se revise sola

`loop/` trae un workflow de GitHub Actions que ejecuta el script sin intervención:

- **en cada PR**, sobre la preview: deja el semáforo como comentario del PR, con capturas de producción y de la preview en móvil y ordenador;
- **cada semana y después de cada publicación**, sobre la web en producción: guarda el historial en la rama `revisa-historial` y, solo si algo ha cambiado (un problema nuevo o uno arreglado), lo cuenta en un issue.

Para instalarlo en un repo, sigue `loop/README.md`. Los workflows descargan una versión publicada de esta skill (`REVISA_VERSION: revisa-v1.1.0`, un tag de helmcode/community-skills), así que actualizar es cambiar ese número. Solo usan el script: no gastan tokens ni necesitan claves de IA.

**Arreglos automáticos.** `scripts/arreglos.mjs --dominio <dominio>` pone a Claude Code a leer el issue `revisa`, elegir los arreglos seguros y abrir un PR por tema, sin fusionar (instrucciones en `loop/arreglos.md`). Corre en el ordenador de la persona, con su `gh` y su `claude`, en un clon temporal; `--prueba` hace todo menos subir nada. Para programarlo una vez por semana, `loop/README.md`. Cuando la persona pida "que lo arregle solo", ofrécelo, y prueba antes con `--prueba`.

**¿Funcionó?** La pasada de producción (`--arreglos`) dice de cada arreglo publicado si el problema ha desaparecido, y la siguiente tanda de arreglos lo lee para no repetir lo que no funcionó.

## Comprobar la skill

- `node evals/ejecutar.mjs` levanta ocho webs de prueba con problemas puestos a propósito (y otras con trampas que no deben saltar) y comprueba que el script encuentra todo lo que debe y nada más. Ejecútalo después de cada cambio en `scripts/`.
- `node evals/criterio.mjs` comprueba tu parte: con informes del script y un poco de contexto, pide a Claude el informe final y lo corrige contra una lista de criterios de esta skill (no poner en rojo lo que no corre prisa, dejar a la persona los colores de marca, no achacar al código lo que falla solo en local, no rellenar cuando todo está en verde, responder en su idioma). Ejecútalo después de cada cambio en este fichero.
