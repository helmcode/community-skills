// Textos en español. Para cada tipo de problema: qué pasa, qué significa para la web
// o quien la visita, y cómo se arregla. Escrito para quien no programa.
// Cada idioma (es.mjs, en.mjs…) exporta lo mismo: TEXTOS, AUDITORIAS y F.

export const TEXTOS = {
  "web.no-responde": {
    titulo: "La web no responde",
    explicacion: "Al pedir la portada no contesta nada: quien entre ahora no ve la web.",
    arreglo: "Mirar el estado del hosting y el último despliegue.",
  },
  "web.error-servidor": {
    titulo: "La portada da un error del servidor",
    explicacion: "La web contesta con un error en vez de la página: quien entre ahora ve un fallo.",
    arreglo: "Mirar los registros del hosting y deshacer el último cambio si fue él.",
  },
  "web.sin-redireccion-https": {
    titulo: "La web se puede abrir sin conexión segura",
    explicacion: "Quien escribe la dirección sin «https» entra por una conexión que otros pueden leer o alterar por el camino.",
    arreglo: "Activar en el hosting la redirección automática a https (en Cloudflare: «Always Use HTTPS»).",
  },
  "web.cabeceras": {
    titulo: "Faltan protecciones que el navegador aplica si la web se las pide",
    explicacion: "Son instrucciones que la web manda al navegador para que bloquee ataques habituales. No hay un fallo concreto, pero sin ellas un error futuro hace más daño.",
    arreglo: "Añadirlas en la configuración del hosting (en Cloudflare Pages, el fichero `_headers`; HSTS es un interruptor en Cloudflare).",
  },
  "web.cookie": {
    titulo: "Una cookie de sesión va sin proteger",
    explicacion: "Sin esas marcas, la cookie que identifica a quien ha iniciado sesión es más fácil de robar.",
    arreglo: "Añadir las marcas que faltan donde se crea la cookie.",
  },
  "web.expuesto": {
    titulo: "Un fichero privado se puede descargar",
    explicacion: "La web sirve un fichero que no debería ser público y que suele contener contraseñas o el historial del código.",
    arreglo: "Quitarlo de lo que se publica y, si tenía claves, cambiarlas todas: hay que darlas por vistas.",
  },
  "web.privada-abierta": {
    titulo: "Una zona privada se ve sin iniciar sesión",
    explicacion: "Cualquiera con la dirección puede abrir una página que debería estar cerrada.",
    arreglo: "Revisar la regla de acceso de esa ruta (y de la dirección alternativa del hosting, si es esa la que falla).",
  },
  "web.certificado": {
    explicacion: "El certificado es lo que permite abrir la web con conexión segura. Si caduca, el navegador enseña una pantalla de «sitio no seguro» y casi nadie pasa de ahí. Normalmente se renueva solo un mes antes: si queda tan poco, la renovación automática está fallando.",
    arreglo: "Mirar en el hosting por qué no se renueva (en Cloudflare: SSL/TLS → Edge Certificates) y renovarlo.",
  },
  "web.certificado-invalido": {
    titulo: "El navegador no se fía del certificado de la web",
    explicacion: "Quien entra ve una pantalla de «sitio no seguro» en lugar de la web.",
    arreglo: "Revisar el certificado en el hosting: caducado, de otro dominio o incompleto.",
  },
  "web.enlaces-rotos": {
    explicacion: "Quien pulsa uno de esos enlaces llega a una página de error, y Google también los ve.",
    arreglo: "Corregir cada enlace o redirigir la dirección antigua a la nueva.",
  },
  "correo.suplantacion": {
    titulo: "Cualquiera puede mandar correos haciéndose pasar por tu dominio",
    explicacion: "Faltan los registros que le dicen a Gmail, Outlook y compañía qué servidores pueden enviar correo en nombre de tu dominio. Sin ellos es fácil suplantarte, y tus correos de verdad tienen más papeletas de acabar en spam.",
    arreglo: "Añadir en el DNS del dominio los registros que faltan. Si el dominio no envía correo, basta con `v=spf1 -all` y una política DMARC `p=reject`.",
  },
  "privacidad.antes-de-aceptar": {
    titulo: "La web rastrea a quien entra antes de que acepte las cookies",
    explicacion: "Nada más abrir la portada, sin tocar el aviso de cookies, la web ya carga servicios de seguimiento o pone sus cookies. La ley (RGPD y LSSI en España) pide esperar a que la persona acepte, y es de lo que más multas trae a webs pequeñas.",
    arreglo: "Cargar esos servicios solo después de aceptar (la herramienta de cookies suele tener la opción de bloquearlos hasta entonces) o usar el modo de consentimiento de Google.",
  },
  "buscador.fuera": {
    titulo: "Una página pierde las visitas de Google",
    explicacion: "",
    arreglo: "",
  },
  "buscador.caida": {
    titulo: "Llegan menos visitas desde Google",
    explicacion: "Llegan menos visitas desde el buscador de Google que en las cuatro semanas anteriores.",
    arreglo: "Mirar las páginas que más pierden: si han bajado de puesto, poner al día su contenido para esas búsquedas; si es cosa de la temporada, no hace falta nada.",
  },
  "codigo.secreto": {
    titulo: "Hay una clave secreta escrita en el código",
    explicacion: "Cualquiera con acceso al código (o a su historial) puede usarla para entrar en el servicio al que pertenece.",
    arreglo: "Cambiar la clave en ese servicio, borrarla del código y guardarla como secreto del hosting o del CI.",
  },
  "codigo.fichero-sensible": {
    titulo: "Un fichero de claves está guardado en el repo",
    explicacion: "Los ficheros de este tipo guardan contraseñas o certificados; en el repo los ve cualquiera con acceso, y siguen en el historial aunque se borren.",
    arreglo: "Sacarlo del repo, añadirlo a `.gitignore` y cambiar las claves que tuviera.",
  },
  "codigo.base-de-datos": {
    titulo: "Hay una base de datos guardada en el repo",
    explicacion: "Puede ser solo de pruebas, pero si tiene datos reales los ve cualquiera con acceso al código.",
    arreglo: "Si tiene datos reales, sacarla del repo y añadirla a `.gitignore`.",
  },
  "codigo.variable-publica": {
    titulo: "Un secreto acaba en el navegador",
    explicacion: "Las variables con ese prefijo se meten en el código que descarga cualquier visitante, así que el valor deja de ser secreto.",
    arreglo: "Usarla solo en el servidor (sin el prefijo público) y cambiar el valor actual.",
  },
  deps: {
    explicacion: "Es una pieza de otros sobre la que está hecha la web. Que tenga fallos publicados no significa que se puedan aprovechar aquí, pero conviene ponerla al día.",
    plural: "Son piezas de otros sobre las que está hecha la web. Que tengan fallos publicados no significa que se puedan aprovechar aquí, pero conviene ponerlas al día.",
  },
  "deps.desarrollo": {
    titulo: "Hay herramientas de desarrollo con fallos publicados",
    explicacion: "Solo se usan para construir la web en el ordenador o en el CI: no afecta a la web que ven los visitantes.",
    arreglo: "Actualizarlas cuando se pueda (npm audit fix).",
  },
  "ci.no-hay": {
    titulo: "Nadie comprueba automáticamente los cambios",
    explicacion: "No hay pruebas que se ejecuten solas en cada cambio, así que un error puede llegar a la web sin que nadie lo vea.",
    arreglo: "Añadir una comprobación automática (GitHub Actions) que construya la web y pase las pruebas en cada cambio.",
  },
  "ci.fallo": {
    explicacion: "Las pruebas automáticas de este cambio no pasan: algo se ha roto o el cambio no está terminado.",
    arreglo: "Abrir el registro del fallo y arreglarlo antes de publicar.",
  },
  "lh.lenta": {
    explicacion: "En un móvil normal la página tarda en enseñarse, y parte de quien entra se va antes.",
    arreglo: "Ver qué la frena (imágenes grandes, fuentes o scripts que bloquean) y aligerarlo.",
  },
  "lh.accesibilidad-baja": {
    explicacion: "Quien navega con lector de pantalla o con teclado tiene problemas serios para usarla.",
    arreglo: "Arreglar los fallos de accesibilidad de la lista, empezando por los de la pieza común.",
  },
  "campo.lenta": {
    titulo: "Tus visitantes reales ven la web lenta",
    explicacion: "Son datos de Chrome sobre visitas de verdad de los últimos 28 días, no una prueba de laboratorio.",
    arreglo: "Empezar por la página más visitada: imágenes, fuentes y scripts que bloquean.",
  },
};

// Auditorías de Lighthouse traducidas. Las que no están usan el título de Lighthouse.
export const AUDITORIAS = {
  "color-contrast": ["Hay textos con poco contraste", "Algunos textos se leen mal porque su color se parece demasiado al del fondo, sobre todo con el sol en el móvil o con vista cansada.", "Oscurecer o aclarar ese color hasta un contraste de 4,5 a 1. Si es un color de la marca, cambia el aspecto de toda la web: decídelo tú."],
  "aria-hidden-focus": ["Hay enlaces invisibles a los que se llega con el teclado", "Quien navega con el teclado pasa por enlaces que no ve (suele ser un menú cerrado).", "Desactivar esa zona mientras está oculta (atributo `inert`)."],
  "aria-input-field-name": ["Un control no tiene nombre", "Un lector de pantalla lo anuncia sin decir para qué sirve.", "Ponerle una etiqueta (`aria-label`)."],
  "button-name": ["Hay botones sin nombre", "Un lector de pantalla anuncia «botón» sin decir qué hace.", "Ponerle texto o una etiqueta (`aria-label`)."],
  "link-name": ["Hay enlaces sin nombre", "Un lector de pantalla anuncia «enlace» sin decir adónde lleva.", "Ponerle texto o una etiqueta (`aria-label`)."],
  "image-alt": ["Hay imágenes sin descripción", "Quien no ve la imagen no sabe qué hay en ella.", "Añadir un texto alternativo (`alt`); si es decorativa, `alt=\"\"`."],
  label: ["Hay campos de formulario sin etiqueta", "Quien usa lector de pantalla no sabe qué escribir en ellos.", "Asociar cada campo a una etiqueta (`<label>`)."],
  "target-size": ["Hay botones o enlaces demasiado pequeños o juntos", "En el móvil cuesta pulsar el que quieres sin tocar el de al lado.", "Darles más tamaño o más separación (al menos 24 px)."],
  "aria-allowed-role": ["Hay elementos con un papel que no les corresponde", "Detalle técnico: confunde un poco a los lectores de pantalla, pero no impide usar la web.", "Quitar ese `role` o moverlo a un elemento que lo admita."],
  "aria-prohibited-attr": ["Hay una etiqueta de accesibilidad donde no se admite", "Detalle técnico: los lectores de pantalla la ignoran, así que esa descripción no llega a nadie.", "Mover la etiqueta a un elemento que la admita o quitarla."],
  "heading-order": ["Los títulos saltan de nivel", "Quien navega por títulos con un lector de pantalla se pierde en la estructura.", "Usar los niveles de título en orden (h1, h2, h3…)."],
  "html-has-lang": ["La página no dice en qué idioma está", "Los lectores de pantalla la leen con la pronunciación equivocada.", "Añadir `lang` a la etiqueta `<html>`."],
  "document-title": ["Una página no tiene título", "En la pestaña del navegador y en Google no se sabe qué es.", "Añadir `<title>`."],
  "meta-viewport": ["La página impide ampliar en el móvil", "Quien necesita ampliar el texto no puede.", "Quitar `user-scalable=no` / `maximum-scale` de la etiqueta viewport."],
  "link-text": ["Hay enlaces con texto genérico", "«Leer más» o «aquí» no dice adónde lleva el enlace, ni a Google ni a quien usa lector de pantalla.", "Cambiar el texto por uno que diga el destino."],
  "image-aspect-ratio": ["Hay imágenes deformadas", "Se muestran estiradas o aplastadas respecto a su forma real.", "Corregir el ancho y alto declarados."],
  "errors-in-console": ["La página tiene errores internos", "El navegador registra errores al cargarla; puede que algo no funcione.", "Abrir la consola del navegador y arreglar el error."],
  "is-crawlable": ["Google no puede indexar la página", "La página le dice a Google que no la guarde, así que no aparecerá en búsquedas.", "Si debe ser pública, quitar el `noindex`."],
  "meta-description": ["Falta la descripción para buscadores", "Google se inventa el resumen que enseña en los resultados.", "Añadir `<meta name=\"description\">`."],
  "http-status-code": ["La página da error", "Quien la abre ve un fallo en vez de la página.", "Revisar la ruta y el último cambio."],
  "inspector-issues": ["El navegador avisa de problemas en la página", "Suelen ser cookies o recursos mal configurados.", "Abrir el panel «Issues» de las herramientas del navegador."],
};

const plural = (n, uno, varios) => (n === 1 ? uno : varios);
const minus = (s) => s.charAt(0).toLowerCase() + s.slice(1);

// Frases con datos dentro
export const F = {
  auditoriaDesconocida: { explicacion: "Aviso de Lighthouse.", arreglo: "Ver el detalle en el informe de Lighthouse." },
  severidad: { critical: "crítico", high: "grave", moderate: "moderado", low: "leve" },

  // Notas: lo que no se ha podido comprobar
  notaNoPropia: "No consta que la web sea tuya: no se han buscado ficheros expuestos ni probado zonas privadas.",
  notaSinLock: "package.json sin lockfile: no se han podido revisar las librerías.",
  notaSinUv: "No se han podido revisar las librerías de Python (hace falta uv/uvx).",
  notaNpmAudit: "npm audit no ha respondido; librerías sin revisar.",
  notaSinGh: "No se ha podido consultar el CI (hace falta gh con sesión iniciada).",
  notaLhOff: "Velocidad y accesibilidad sin medir (--lighthouse off).",
  notaNoMedida: (ruta) => `No se ha podido medir ${ruta}.`,
  notaRedirige: (ruta, final) => `${ruta} acabó en ${final} (redirige): revisa el idioma con el que se mide.`,
  notaLighthouse: (linea) => `Lighthouse: ${linea || "no ha podido abrir Chrome"}`,
  notaCampoSinClave: "Datos de visitantes reales sin consultar: hace falta una clave gratuita de PageSpeed Insights en PSI_API_KEY.",
  notaCampoSinDatos: "Google no tiene todavía datos de visitantes reales de esta web (le hacen falta más visitas).",
  notaPsi: (estado) => `PageSpeed Insights no ha respondido (${estado ?? "sin conexión"}). Con PSI_API_KEY hay más cuota.`,
  notaSinChrome: "Privacidad sin comprobar: hace falta Chrome y Node 22 o posterior.",
  notaBuscador: (e) => `Search Console sin consultar: ${({ credenciales: "Google no acepta las credenciales de GSC_CREDENTIALS", permiso: "la cuenta de servicio no tiene acceso; añádela como usuario de la propiedad en Search Console", "sin-propiedad": "la cuenta de servicio no ve ninguna propiedad de este dominio", red: "no ha respondido" })[e] || `ha respondido con un error (${e})`}.`,
  notaArreglosSinGh: "Sin comprobar si funcionaron los arreglos ya fusionados: hace falta `gh` con acceso al repo.",
  notaArreglosPendientes: (n) => `${n === 1 ? "Un arreglo fusionado espera" : `${n} arreglos fusionados esperan`} a estar publicado${n === 1 ? "" : "s"} para comprobar si funciona${n === 1 ? "" : "n"}.`,
  notaGoogleConsentimiento: (servicios) => `Carga ${servicios} antes de aceptar, pero sin poner cookies (modo de consentimiento de Google): correcto.`,
  notaEnlacesLimite: (n) => `Se han comprobado los primeros ${n} enlaces internos; hay más.`,

  // Protecciones del navegador
  cabeceraHsts: "HSTS (obliga a usar siempre la conexión segura)",
  cabeceraCsp: "Content-Security-Policy (limita qué código puede ejecutarse en la página)",
  cabeceraMarcos: "protección contra marcos (que otra web no pueda meter la tuya dentro para engañar a quien la visita)",
  cabeceraNosniff: "X-Content-Type-Options: nosniff",
  faltan: (lista) => ` Faltan: ${lista.join("; ")}.`,
  cookieSinMarcas: (nombre, marcas) => `La cookie "${nombre}" no lleva ${marcas.join(", ")}. `,
  expuestoTitulo: (ruta) => `Cualquiera puede descargar ${ruta}`,
  variablePublicaTitulo: (nombre) => `${nombre} acaba en el navegador`,

  // Certificado, enlaces, correo, privacidad
  certificadoTitulo: (dias) => (dias <= 0 ? "El certificado de la web ha caducado" : `El certificado de la web caduca en ${dias} ${plural(dias, "día", "días")}`),
  certificadoResumen: (dias) => `certificado válido ${dias} días más`,
  enlacesTitulo: (n) => `${n} ${plural(n, "enlace lleva", "enlaces llevan")} a una página que no existe`,
  enlaceDonde: (ruta, desde) => (desde === "sitemap" ? `${ruta} (en el sitemap)` : `${ruta} (enlazado desde ${desde})`),
  enlacesResumen: (n) => `${n} enlaces internos bien`,
  faltaSpf: "SPF (qué servidores pueden enviar correo por el dominio)",
  faltaDmarc: "DMARC (qué hacer con los correos que no pasan esa comprobación)",
  dmarcDebil: "DMARC está en modo «solo observar» (`p=none`): avisa, pero deja pasar los correos falsos",
  correoFaltan: (dominio, lista) => ` En ${dominio}: ${lista.join("; ")}.`,
  privacidadDetalle: (servicios, cookies) => " " + [servicios.length && `Carga: ${servicios.join(", ")}.`, cookies.length && `Cookies: ${cookies.join(", ")}.`].filter(Boolean).join(" "),

  // Librerías
  arregloLibreria: (nombre, version, mayor) => `${nombre} a ${version}${mayor ? " (un salto de versión grande, unas horas de trabajo con pruebas)" : " (cambio pequeño)"}`,
  sinArreglo: (nombre) => `${nombre}: sin versión arreglada todavía, vigilar`,
  ultimaCompatible: "la última compatible (npm audit fix)",
  arregloParcial: (mayor) => `la última compatible (npm audit fix) arregla una parte; el resto pide pasar a la versión ${mayor}.x o posterior`,
  depsCriticaTitulo: (nombre, version, avisos) => `${nombre} ${version || ""} y las piezas que arrastra tienen ${avisos} ${plural(avisos, "fallo publicado", "fallos publicados")}, alguno crítico`,
  actualizar: (lista) => `Actualizar ${lista.join("; ")}.`,
  depsTitulo: (resto) => (resto.length === 1 ? `${resto[0].nombre} tiene fallos publicados` : `${resto.length} librerías de la web tienen fallos publicados`),
  depsLinea: (d, sev) => `${d.nombre} ${d.version || ""}: ${d.avisos} (el peor, ${sev})`,
  depsDesarrollo: (n) => `${n} avisos graves en herramientas de desarrollo. `,
  depsPyTitulo: (nombre, version, n) => `${nombre} ${version} tiene ${n} fallos publicados`,
  depsPyArreglo: (version) => `Actualizar a ${version || "una versión arreglada cuando la haya"}.`,

  // CI y Lighthouse
  ciFalloTitulo: (nombre) => `La comprobación automática "${nombre}" falla`,
  piezaComun: "en todas las páginas (pieza común)",
  lentaMuy: (ruta, perf) => `${ruta} es muy lenta en el móvil (${perf}/100)`,
  lentaAlgo: (ruta, perf) => `${ruta} es algo lenta en el móvil (${perf}/100)`,
  tarda: (lcp) => ` Tarda ${lcp} en mostrar lo principal.`,
  accesibilidadBaja: (ruta, a11y) => `${ruta} tiene muchos problemas de accesibilidad (${a11y}/100)`,

  // Informe
  urgencia: { hoy: "hoy", "esta semana": "esta semana", "cuando se pueda": "cuando se pueda" },
  areas: { funciona: "Funciona", seguridad: "Seguridad", privacidad: "Privacidad", velocidad: "Velocidad", accesibilidad: "Accesibilidad", buscador: "Google" },

  // Google (Search Console)
  buscadorResumen: (b) => `${b.clics} clics desde Google en 28 días${b.antes.clics ? ` (${b.clics >= b.antes.clics ? "+" : "−"}${Math.round((Math.abs(b.clics - b.antes.clics) / b.antes.clics) * 100)} %)` : ""}`,
  caidaTitulo: (pct, antes, ahora) => `Las visitas desde Google bajan un ${pct} % (de ${antes} a ${ahora} clics en 28 días)`,
  caidaPagina: (p) => `${p.ruta}: de ${p.antes} a ${p.clics} clics${p.busquedas?.length ? "; " + p.busquedas.map((q) => (q.posicion ? `«${q.busqueda}» baja del puesto ${q.posicionAntes} al ${q.posicion}` : `ya no sale para «${q.busqueda}»`)).join(", ") : ""}.`,
  fueraTitulo: (ruta) => `${ruta} pierde las visitas de Google`,
  fueraExplicacion: (p) => `Ha pasado de ${p.antes} a ${p.clics} clics desde Google en 28 días. ` + ({
    "no-existe": "Ahora da error: la página ya no existe.",
    robots: "El robots.txt le prohíbe a Google entrar.",
    noindex: "La página le pide a Google que no la muestre (noindex).",
    duplicada: `Google la considera una copia de ${p.indice?.googleCanonical} y muestra esa en su lugar.`,
    fuera: `Google la ha sacado de sus resultados («${p.indice?.coverageState}»).`,
  })[p.motivo],
  fueraArreglo: (p) => ({
    "no-existe": "Si se ha movido, redirigir la dirección antigua a la nueva (redirección 301); si se borró a propósito, nada.",
    robots: "Quitar esa ruta de las líneas `Disallow` del robots.txt.",
    noindex: "Quitar la etiqueta `noindex` si no está a propósito.",
    duplicada: "Revisar la etiqueta `canonical` de la página y si su contenido repite el de otra.",
    fuera: "Mirarla en Search Console (Inspección de URLs) y pedir que la vuelva a indexar.",
  })[p.motivo],

  // Arreglos comprobados
  arreglosComprobados: "Arreglos comprobados",
  arregloFunciono: (m) => `funcionó; el problema ya no aparece${m?.length ? ` (${m.map((x) => `${x.ruta}: velocidad ${x.antes} → ${x.ahora}`).join("; ")})` : ""}.`,
  arregloNoFunciono: (t) => `está publicado, pero el problema sigue${t.length ? ` («${t.join("», «")}»)` : ""}. Hay que probar otra forma.`,
  pr: {
    verde: "Puedes fusionarlo.",
    sinNuevos: "Puedes fusionarlo: no añade problemas nuevos.",
    conNuevos: (n) => `Puedes fusionarlo, pero añade ${n === 1 ? "un aviso (marcado como nuevo)" : `${n} avisos (marcados como nuevos)`}.`,
    avisos: "Puedes fusionarlo; hay avisos para cuando se pueda.",
    rojo: (titulo) => `No lo fusiones todavía: ${minus(titulo)}.`,
  },
  web: {
    verde: "Todo en orden.",
    amarillo: (n) => `Está bien; ${n === 1 ? "hay una cosa" : `hay ${n} cosas`} para cuando se pueda.`,
    rojo: (n, titulo) => `Hay que arreglar ${n === 1 ? "una cosa" : `${n} cosas`} cuanto antes: ${minus(titulo)}.`,
  },
  veredicto: "Veredicto",
  sinCodigo: "sin código: solo se ha revisado la web publicada",
  ciSinRuns: "sin comprobaciones automáticas para este commit",
  ciVerdes: (ok, total) => `${ok} de ${total} comprobaciones automáticas en verde`,
  ciEnCurso: (n) => `${n} en curso`,
  clavesEnCodigo: (n) => (n ? `${n} posibles claves en el código` : "ninguna clave en el código"),
  privadasAbiertas: "alguna zona privada abierta",
  privadasCerradas: "zonas privadas cerradas",
  correoBien: "correo protegido contra suplantación",
  avisos: (n) => `${n} ${plural(n, "aviso", "avisos")}`,
  nadaQueSenalar: "nada que señalar",
  sinMedir: "sin medir",
  privacidadBien: "no rastrea antes de aceptar las cookies",
  rango: (rango, n) => `${rango} en ${n} ${plural(n, "página", "páginas")}`,
  campo: (v) => `visitantes reales: ${v === "FAST" ? "rápida" : v === "AVERAGE" ? "normal" : "lenta"}`,
  fallos: (n) => `${n} ${plural(n, "fallo", "fallos")}`,
  nuevos: (n) => `${n} ${plural(n, "nuevo", "nuevos")}`,
  arreglados: (n) => `${n} ${plural(n, "arreglado", "arreglados")}`,
  igual: "igual",
  arregla: (esPR, desde, n) => `${esPR ? "Arregla respecto a producción" : `Arreglado desde el ${desde}`}: ${n} ${plural(n, "problema", "problemas")}.`,
  queArreglar: "Lo que hay que arreglar",
  nuevo: "nuevo",
  urgenciaEtiqueta: "Urgencia",
  donde: "Dónde",
};
