# revisa

*[Read this in English](README.en.md)*

Una skill para Claude Code que revisa una web, y su código si lo hay, y te dice en lenguaje llano si te puedes fiar de ella. Está pensada para quien no programa.

Revisa cinco cosas (seis con Search Console) y les pone un semáforo:

- **Funciona:** que compile y pasen sus comprobaciones automáticas, que el certificado https no esté a punto de caducar y que no haya enlaces rotos.
- **Seguridad:** claves escritas en el código, librerías con fallos publicados, protecciones del navegador, ficheros privados que se pueden descargar, zonas privadas que se ven sin iniciar sesión y si alguien puede mandar correos haciéndose pasar por tu dominio.
- **Privacidad:** si la web rastrea a quien entra antes de que acepte las cookies.
- **Velocidad:** Lighthouse en móvil y, si quieres, la velocidad que ven tus visitantes reales.
- **Accesibilidad:** lo que falla para quien navega con teclado o con lector de pantalla.
- **Google** (opcional): si llegan menos visitas desde el buscador y por qué: páginas que Google ha dejado de mostrar o búsquedas en las que han bajado de puesto.

Para cada problema dice qué significa, qué urgencia tiene y cómo se arregla. Si se lo pides, abre un PR con el arreglo, y luego comprueba si el arreglo ha funcionado.

```
Veredicto: 🟡 Está bien; hay 2 cosas para cuando se pueda.

|                  |                                                                  |         |
| 🟢 Funciona      | 2 de 2 comprobaciones en verde; certificado válido 83 días más; 291 enlaces internos bien | igual |
| 🟡 Seguridad     | ninguna clave en el código; zonas privadas cerradas; 1 aviso     | igual   |
| 🟢 Privacidad    | no rastrea antes de aceptar las cookies                          | igual   |
| 🟢 Velocidad     | 88-99 en 5 páginas                                               | igual   |
| 🟡 Accesibilidad | 95 en 5 páginas; 1 fallo                                         | 1 nuevo |
```

## Instalación

Vive en [helmcode/community-skills](https://github.com/helmcode/community-skills). Clona el repo y enlaza la skill en la carpeta de skills de Claude Code:

```bash
git clone https://github.com/helmcode/community-skills
ln -s "$PWD/community-skills/skills/revisa" ~/.claude/skills/revisa
```

En Windows, en vez de `ln -s`: `mklink /J %USERPROFILE%\.claude\skills\revisa community-skills\skills\revisa`.

Necesitas Node 22 o posterior y Chrome o Chromium. Son opcionales `gh` con la sesión iniciada (para leer el CI de GitHub) y `uv` (para revisar librerías de Python).

## Uso

En Claude Code:

```
/revisa example.com
/revisa el PR 12
¿me puedo fiar de este PR?
```

La primera vez que revisa una web, la skill te pregunta lo que necesita y guarda lo que aprende en `~/.revisa/<dominio>.*`: qué páginas medir, cuáles son las zonas privadas, cómo se publica y el historial de revisiones. Así, la siguiente vez te dice qué ha cambiado desde la anterior.

Los scripts también funcionan solos, sin Claude:

```bash
node scripts/revisa.mjs --url https://example.com --repo ./mi-web --propia
node scripts/revisa.mjs --url https://example.com --idioma en      # informe en inglés
node scripts/capturas.mjs https://example.com ./capturas /,/precios  # capturas en móvil y ordenador
```

Las opciones están al principio de cada script.

## Que se revise sola

`loop/` trae dos workflows de GitHub Actions:

- **En cada PR:** cuando la preview está lista, deja un comentario con el semáforo, marca lo que el PR añade respecto a producción y enseña capturas de producción y del PR.
- **Cada semana y después de cada publicación:** revisa la web en producción y, solo si algo cambia, lo cuenta en un issue.

Descargan una versión publicada de revisa, así que no hay que copiar nada en tu repo. No usan IA ni claves. Cómo instalarlos: [`loop/README.md`](loop/README.md).

Y para cerrar el círculo, `scripts/arreglos.mjs` pone a Claude Code a abrir PRs con los arreglos seguros de lo que haya en ese issue, una vez por semana y desde tu ordenador. Nunca los fusiona. Cuando uno se publica, la siguiente revisión de producción dice si ha funcionado, y la siguiente tanda de arreglos lo tiene en cuenta.

## Para ver la velocidad de tus visitantes reales

Crea una [clave gratuita de la API de PageSpeed Insights](https://developers.google.com/speed/docs/insights/v5/get-started) y guárdala en la variable `PSI_API_KEY`, o en un secreto del repo con ese nombre si usas el loop. Con ella, `--campo` añade los datos de Chrome sobre visitas reales de los últimos 28 días.

## Para ver lo que pasa en Google

Crea una cuenta de servicio en Google Cloud, descarga su clave JSON y añade su correo como usuario de tu propiedad en Search Console. Luego pon la ruta del JSON en la config de la web (`"searchConsole": { "credenciales": "<ruta>" }`) o en la variable `GSC_CREDENTIALS` (el contenido del JSON en un secreto del repo, si usas el loop). Con eso el informe añade una fila «Google» con las visitas desde el buscador de las últimas cuatro semanas frente a las cuatro anteriores y, para las páginas que más pierden, el motivo.

## Qué hace y qué no hace

- Sin `--propia` solo hace comprobaciones pasivas: Lighthouse, cabeceras, enlaces, DNS y páginas públicas. Las pruebas activas (buscar ficheros expuestos y pedir zonas privadas sin sesión) solo se hacen en webs tuyas.
- Lee el código con `git` sin tocar tu checkout. No instala nada para revisar las librerías: le basta el lockfile.
- No fusiona PRs ni publica nada salvo que se lo pidas.
- La comprobación de privacidad mira lo que pasa al abrir la portada sin tocar nada. No es una auditoría legal.

## Comprobar la skill

```bash
node evals/ejecutar.mjs                  # las webs de prueba (el script)
node evals/ejecutar.mjs --sin-navegador  # sin las que necesitan Chrome
node evals/criterio.mjs                  # el criterio de Claude (necesita la CLI de claude)
```

`ejecutar.mjs` levanta ocho webs con problemas puestos a propósito y comprueba que el script encuentra todo lo que debe y nada más. Algunas están llenas de trampas que no deben saltar: claves de ejemplo, `.env.example`, claves públicas por diseño. Si añades una comprobación, añade también su web de prueba.

`criterio.mjs` comprueba la parte de Claude: con informes del script y un poco de contexto, pide el informe final y lo corrige contra los criterios de la skill (no poner en rojo lo que no corre prisa, dejarte a ti los colores de marca, no rellenar cuando todo está en verde, responder en tu idioma…). Si cambias `SKILL.md`, ejecútalo.

## Idiomas

Los textos del informe están en `scripts/idiomas/` (`es.mjs` y `en.mjs`). Para añadir otro idioma, copia uno, tradúcelo y usa `--idioma <código>`.

## Licencia

MIT. Ver [LICENSE](../../LICENSE).
