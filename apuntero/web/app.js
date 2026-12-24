const $ = (id) => document.getElementById(id);
const numero = (n) => n.toLocaleString("es-AR");
const PARTES_VISIBLES = 3;
const MAXIMO = 60; // Resultados que devuelve el servidor como mucho.
let actual = null; // Página abierta: { fragmento, pagina }
let pedido = 0;
let huboCarpetas = null;

function crear(etiqueta, propiedades = {}, ...hijos) {
  const nodo = Object.assign(document.createElement(etiqueta), propiedades);
  nodo.append(...hijos);
  return nodo;
}

async function api(ruta, opciones = {}) {
  const respuesta = await fetch(`/api/${ruta}`, {
    ...opciones,
    headers: { "x-apuntero": "1", "content-type": "application/json" },
    body: opciones.body && JSON.stringify(opciones.body),
  });
  const datos = await respuesta.json();
  if (!respuesta.ok) throw new Error(typeof datos.detail === "string" ? datos.detail : "Algo falló. Probá de nuevo.");
  return datos;
}

const tramos = (lista) => lista.map((t) => (t.marca ? crear("mark", {}, t.texto) : t.texto));

/* ---------- Búsqueda ---------- */

function filtros() {
  return { q: $("consulta").value.trim(), materia: $("materia").value, examenes: $("examenes").checked };
}

async function buscar() {
  const f = filtros();
  const turno = ++pedido;
  const direccion = new URLSearchParams();
  if (f.q) direccion.set("q", f.q);
  if (f.materia) direccion.set("materia", f.materia);
  if (f.examenes) direccion.set("examenes", "1");
  history.replaceState(null, "", direccion.size ? `?${direccion}` : "/");
  if (!f.q) return mostrarInicio();
  try {
    const archivos = await api(`buscar?${new URLSearchParams({ ...f })}`);
    if (turno === pedido) mostrarResultados(archivos, f);
  } catch (error) {
    if (turno === pedido) mensaje("No se pudo buscar", error.message);
  }
}

function mostrarResultados(archivos, f) {
  if (!archivos.length) {
    cerrarVisor();
    const filtrado = f.materia || f.examenes;
    return mensaje(
      `Nada sobre “${f.q}”`,
      filtrado ? "Con estos filtros no aparece. Probá en todas las materias y sin “Solo exámenes”."
        : "Probá con menos palabras o con otro nombre del tema.",
    );
  }
  const paginas = archivos.reduce((n, a) => n + a.partes.length, 0);
  const cuenta = crear("p", { className: "cuenta" },
    `${paginas === 1 ? "Un lugar" : paginas < MAXIMO ? `${paginas} lugares` : `Los ${paginas} mejores lugares`} en ${archivos.length === 1 ? "un archivo" : `${archivos.length} archivos`}`);
  $("lista").replaceChildren(cuenta, ...archivos.map(tarjeta));
  $("lista").scrollTop = 0;
  if (matchMedia("(min-width: 901px)").matches) abrirParte(archivos[0].partes[0].id);
  else cerrarVisor();
}

function tarjeta(archivo) {
  const datos = crear("div", { className: "datos" }, crear("span", {}, archivo.materia));
  if (archivo.examen) datos.append(crear("span", { className: "es-examen" }, "Examen"));
  if (archivo.copias > 1) datos.append(crear("span", {}, `${archivo.copias} copias iguales`));
  const nodo = crear("article", { className: "archivo" },
    crear("div", { className: "archivo-cabeza" }, crear("h2", { title: archivo.ruta }, archivo.nombre), datos),
    ...archivo.partes.slice(0, PARTES_VISIBLES).map(parte));
  const resto = archivo.partes.slice(PARTES_VISIBLES);
  if (resto.length) {
    const boton = crear("button", { type: "button", className: "secundario mas" },
      resto.length === 1 ? "Ver un lugar más" : `Ver ${resto.length} lugares más`);
    boton.onclick = () => boton.replaceWith(...resto.map(parte));
    nodo.append(boton);
  }
  return nodo;
}

function parte(p) {
  const boton = crear("button", { type: "button", className: "parte" }, crear("strong", {}, p.etiqueta));
  if (p.coincidencia === "significado") boton.append(crear("small", {}, "Tema parecido, sin tus palabras"));
  if (p.coincidencia === "algunas") boton.append(crear("small", {}, "Tiene algunas de tus palabras"));
  boton.append(crear("span", {}, ...tramos(p.extracto)));
  boton.dataset.id = p.id;
  boton.onclick = () => abrirParte(p.id, true);
  return boton;
}

function mensaje(titulo, texto, ...acciones) {
  $("lista").replaceChildren(crear("div", { className: "vacio" }, crear("h2", {}, titulo), crear("p", {}, texto), ...acciones));
}

function mostrarInicio() {
  cerrarVisor();
  if (huboCarpetas === false) {
    const boton = crear("button", { type: "button" }, "Agregar carpeta");
    boton.onclick = () => { abrirDialogo(); agregarCarpeta(); };
    return mensaje("Elegí dónde están tus apuntes", "Apuntero lee los PDF, Word, PowerPoint y textos de esa carpeta. Todo queda en esta computadora.", boton);
  }
  mensaje("Encontrá la página exacta", "Escribí un tema y aparece en qué archivo y en qué página está. Con “Solo exámenes” ves qué se tomó sobre ese tema en parciales y finales.");
}

/* ---------- Visor ---------- */

async function abrirParte(id, enfocar = false) {
  try {
    const f = await api(`fragmento/${id}?${new URLSearchParams({ q: filtros().q })}`);
    actual = { fragmento: f, pagina: f.numero };
    document.querySelectorAll(".parte").forEach((b) => b.setAttribute("aria-current", b.dataset.id === String(id)));
    $("principal").classList.add("con-visor");
    $("visor").hidden = false;
    $("visor-nombre").textContent = f.nombre;
    $("visor-nombre").title = f.ruta;
    if (f.pdf) mostrarPagina();
    else {
      $("visor-lugar").textContent = f.etiqueta;
      $("hoja").replaceChildren(crear("div", { className: "texto" }, ...tramos(f.tramos)));
      $("hoja").querySelector("mark")?.scrollIntoView({ block: "center" });
      $("anterior").disabled = !f.anterior;
      $("siguiente").disabled = !f.siguiente;
    }
    if (enfocar && innerWidth <= 900) $("visor").scrollIntoView();
  } catch (error) {
    $("principal").classList.add("con-visor");
    $("visor").hidden = false;
    $("hoja").replaceChildren(crear("div", { className: "texto" }, error.message));
  }
}

async function mostrarPagina() {
  const { fragmento: f, pagina } = actual;
  $("visor-lugar").textContent = `Página ${pagina} de ${f.total}`;
  $("anterior").disabled = pagina <= 1;
  $("siguiente").disabled = pagina >= f.total;
  const imagen = crear("img", { src: `/api/pagina/${f.id}/${pagina}`, alt: `Página ${pagina} de ${f.nombre}` });
  const hoja = crear("div", { className: "pagina" }, imagen);
  $("hoja").replaceChildren(hoja);
  $("hoja").scrollTop = 0;
  const [cajas] = await Promise.all([
    api(`marcas/${f.id}/${pagina}?${new URLSearchParams({ q: filtros().q })}`).catch(() => []),
    imagen.decode().catch(() => {}),
  ]);
  if (!hoja.isConnected) return;
  const por = (n) => `${n * 100}%`;
  hoja.append(...cajas.map((c) => {
    const marca = crear("i");
    Object.assign(marca.style, { left: por(c.x), top: por(c.y), width: por(c.ancho), height: por(c.alto) });
    return marca;
  }));
  const primera = cajas.length ? Math.min(...cajas.map((c) => c.y)) * hoja.offsetHeight : 0;
  if (primera > $("hoja").clientHeight * 0.7) $("hoja").scrollTop = primera - $("hoja").clientHeight / 3;
}

function mover(paso) {
  if (!actual) return;
  const f = actual.fragmento;
  if (!f.pdf) {
    const destino = paso < 0 ? f.anterior : f.siguiente;
    if (destino) abrirParte(destino);
  } else if (actual.pagina + paso >= 1 && actual.pagina + paso <= f.total) {
    actual.pagina += paso;
    mostrarPagina();
  }
}

function cerrarVisor() {
  actual = null;
  $("visor").hidden = true;
  $("principal").classList.remove("con-visor");
}

const abrirEnSistema = (que) =>
  api("abrir", { method: "POST", body: { fragmento: actual.fragmento.id, que } }).catch((e) => ($("visor-lugar").textContent = e.message));

$("anterior").onclick = () => mover(-1);
$("siguiente").onclick = () => mover(1);
$("ver-carpeta").onclick = () => abrirEnSistema("carpeta");
$("abrir").onclick = () => {
  // El navegador abre el PDF justo en la página; Windows lo abriría en la primera.
  if (actual.fragmento.pdf) open(`/api/pdf/${actual.fragmento.id}#page=${actual.pagina}`, "_blank");
  else abrirEnSistema("archivo");
};

/* ---------- Carpetas y estado del índice ---------- */

const ETAPAS = {
  buscando: () => "Buscando archivos nuevos",
  leyendo: (t) => `Leyendo archivos: ${numero(t.hechos)} de ${numero(t.total)}. Ya podés buscar en los que están listos.`,
  preparando: () => "Preparando la búsqueda por significado. La primera vez descarga un modelo de 130 MB.",
  entendiendo: (t) => `Ya podés buscar por palabras. Preparando la búsqueda por significado: ${Math.floor((t.hechos / Math.max(t.total, 1)) * 100)} %`,
};

async function refrescar() {
  let espera = 15000;
  try {
    const e = await api("estado");
    const cambio = huboCarpetas !== e.carpetas.length > 0;
    huboCarpetas = e.carpetas.length > 0;
    const texto = ETAPAS[e.trabajo.etapa]?.(e.trabajo) ?? e.trabajo.aviso;
    const visible = huboCarpetas && texto && e.trabajo.etapa !== "buscando";
    $("trabajo").hidden = !visible;
    if (visible && $("trabajo").textContent !== texto) $("trabajo").textContent = texto;
    if (e.trabajo.etapa !== "listo") espera = 1000;

    const elegida = $("materia").value || new URLSearchParams(location.search).get("materia") || "";
    $("materia").replaceChildren(new Option("Todas las materias", ""),
      ...e.materias.map((m) => new Option(`${m.materia} (${m.archivos})`, m.materia)));
    $("materia").value = e.materias.some((m) => m.materia === elegida) ? elegida : "";

    $("carpetas").replaceChildren(...e.carpetas.map((ruta) => {
      const quitar = crear("button", { type: "button", className: "secundario" }, "Quitar");
      quitar.setAttribute("aria-label", `Quitar ${ruta} del índice`);
      quitar.onclick = () => api("carpetas", { method: "DELETE", body: { ruta } }).then(refrescar);
      return crear("li", {}, crear("span", {}, ruta), quitar);
    }));
    $("resumen").textContent = !huboCarpetas ? "" :
      `${numero(e.archivos)} archivos y ${numero(e.paginas)} páginas o secciones.` +
      (e.sin_texto ? ` En ${numero(e.sin_texto)} no hay texto para leer: suelen ser escaneos o imágenes.` : "") +
      (e.con_error ? ` ${numero(e.con_error)} archivos están dañados o protegidos.` : "");
    if (cambio && !$("consulta").value) mostrarInicio();
  } catch {
    $("trabajo").hidden = false;
    $("trabajo").textContent = "Apuntero está cerrado. Volvé a abrirlo para seguir buscando.";
    espera = 3000;
  }
  clearTimeout(refrescar.reloj);
  refrescar.reloj = setTimeout(refrescar, espera);
}

function abrirDialogo() {
  $("dialogo-error").hidden = true;
  if (!$("dialogo").open) $("dialogo").showModal();
}

async function agregarCarpeta() {
  $("agregar").disabled = true;
  $("dialogo-error").hidden = true;
  try {
    const { ruta } = await api("elegir-carpeta", { method: "POST" });
    if (ruta) await api("carpetas", { method: "POST", body: { ruta } });
  } catch (error) {
    $("dialogo-error").textContent = error.message;
    $("dialogo-error").hidden = false;
  }
  $("agregar").disabled = false;
  refrescar();
}

$("abrir-carpetas").onclick = abrirDialogo;
$("agregar").onclick = agregarCarpeta;
$("actualizar").onclick = () => api("actualizar", { method: "POST" }).then(refrescar);
$("cerrar").onclick = () => $("dialogo").close();

/* ---------- Teclado y arranque ---------- */

let reloj;
$("consulta").oninput = () => { clearTimeout(reloj); reloj = setTimeout(buscar, 250); };
$("formulario").onsubmit = (e) => { e.preventDefault(); clearTimeout(reloj); buscar(); };
$("materia").onchange = $("examenes").onchange = buscar;

addEventListener("keydown", (e) => {
  if ($("dialogo").open || e.ctrlKey || e.metaKey || e.altKey) return;
  const escribiendo = ["INPUT", "SELECT"].includes(e.target.tagName);
  if (e.key === "/" && !escribiendo) { e.preventDefault(); $("consulta").select(); }
  if (!escribiendo && e.key === "ArrowLeft") mover(-1);
  if (!escribiendo && e.key === "ArrowRight") mover(1);
});

const inicial = new URLSearchParams(location.search);
$("consulta").value = inicial.get("q") ?? "";
$("examenes").checked = inicial.has("examenes");
refrescar().then(buscar);
