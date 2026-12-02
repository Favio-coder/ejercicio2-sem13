/* ==========================================================================
   Biblioteca Central UNCP – cliente SPA de la API REST (vanilla JS)
   Autenticación por Token: Authorization: Token <key>
   ========================================================================== */
const API = "/api";
const $ = (sel, ctx = document) => ctx.querySelector(sel);
const $$ = (sel, ctx = document) => [...ctx.querySelectorAll(sel)];

const estado = {
  token: localStorage.getItem("bib_token"),
  usuario: JSON.parse(localStorage.getItem("bib_usuario") || "null"),
  filtros: { page: 1, search: "", categoria: "", disponible: false, anio: "", ordering: "título" },
  tabGestion: "activo",
};

const CATEGORIAS = {
  ingenieria: "Ingeniería de Software", computacion: "Computación", matematica: "Matemática",
  fisica: "Física", literatura: "Literatura", historia: "Historia", economia: "Economía", filosofia: "Filosofía",
};

/* ---------------------------- utilidades ---------------------------- */
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const iniciales = (n) => (n || "?").split(" ").filter(Boolean).slice(0, 2).map((p) => p[0]).join("").toUpperCase();
const fecha = (f) => (f ? new Date(f + "T12:00:00").toLocaleDateString("es-PE", { day: "2-digit", month: "short", year: "numeric" }) : "—");
const esPersonal = () => ["admin", "bibliotecario"].includes(estado.usuario?.tipo);
const esExtendido = () => ["docente", "investigador", "admin"].includes(estado.usuario?.tipo);

function toast(msg, error = false) {
  const t = document.createElement("div");
  t.className = "toast" + (error ? " toast--error" : "");
  t.textContent = msg;
  const cont = $("#toasts");
  ($("dialog[open]") || document.body).appendChild(cont); // visible también sobre modales
  cont.appendChild(t);
  setTimeout(() => t.remove(), 4200);
}

async function api(ruta, { method = "GET", body } = {}) {
  const headers = { Accept: "application/json" };
  if (body) headers["Content-Type"] = "application/json";
  if (estado.token) headers.Authorization = `Token ${estado.token}`;
  const r = await fetch(ruta.startsWith("http") ? ruta : API + ruta, { method, headers, body: body ? JSON.stringify(body) : undefined });
  if (r.status === 204) return null;
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && estado.token) { cerrarSesionLocal(); }
  if (!r.ok) {
    const msg = data.detail || Object.entries(data).map(([k, v]) => `${k}: ${[].concat(v).join(" ")}`).join(" · ") || `Error ${r.status}`;
    const err = new Error(msg); err.status = r.status; throw err;
  }
  return data;
}

function portada(libro, clase = "") {
  if (libro.portada_url) {
    return `<img class="${clase}" src="${esc(libro.portada_url)}" alt="Portada de ${esc(libro.titulo)}" loading="lazy"
      onerror="this.replaceWith(Object.assign(document.createElement('div'),{className:'portada-fallback ${clase}',innerHTML:this.alt.replace('Portada de ','')}))">`;
  }
  return `<div class="portada-fallback ${clase}">${esc(libro.titulo)}</div>`;
}

function badgeDisponible(l) {
  return l.disponible ? `<span class="badge badge--ok">Disponible · ${l.stock}</span>` : `<span class="badge badge--no">Agotado</span>`;
}

function badgeEstado(p) {
  const cls = { activo: "badge--ok", vencido: "badge--no", devuelto: "badge--neutro" }[p.estado];
  return `<span class="badge ${cls}">${esc(p.estado_display)}</span>`;
}

/* ---------------------------- catálogo ---------------------------- */
async function cargarEstadisticas() {
  try {
    const s = await api("/libros/estadisticas/");
    $$("[data-stat]").forEach((el) => (el.textContent = s[el.dataset.stat].toLocaleString("es-PE")));
    const chips = [`<button class="chip activo" data-cat="">Todas <b>${s.total_libros}</b></button>`]
      .concat(s.categorias.map((c) => `<button class="chip" data-cat="${c.categoria}">${esc(CATEGORIAS[c.categoria] || c.nombre)} <b>${c.total}</b></button>`));
    $("#chips-categorias").innerHTML = chips.join("");
  } catch (e) { toast(e.message, true); }
}

async function cargarLibros() {
  const f = estado.filtros;
  const p = new URLSearchParams({ page: f.page, ordering: f.ordering });
  if (f.search) p.set("search", f.search);
  if (f.categoria) p.set("categoria", f.categoria);
  if (f.disponible) p.set("disponible", "true");
  if (f.anio) p.set("año__gte", f.anio);

  $("#grid-libros").innerHTML = Array(10).fill('<div class="skeleton"></div>').join("");
  try {
    const data = await api(`/libros/?${p}`);
    pintarLibros(data);
    if (!$("#hero-portadas").children.length && data.results.length) pintarHero(data.results);
  } catch (e) {
    $("#grid-libros").innerHTML = `<div class="vacio"><h3>No se pudo cargar el catálogo</h3><p>${esc(e.message)}</p></div>`;
    $("#info-resultados").textContent = e.status === 429 ? "Límite de peticiones alcanzado (HTTP 429)." : "Error";
  }
}

function pintarHero(libros) {
  $("#hero-portadas").innerHTML = libros.filter((l) => l.portada_url).slice(0, 5)
    .map((l) => `<img src="${esc(l.portada_url)}" alt="">`).join("");
}

function pintarLibros(data) {
  const f = estado.filtros;
  const desde = data.count ? (f.page - 1) * 20 + 1 : 0;
  const hasta = Math.min(f.page * 20, data.count);
  $("#info-resultados").innerHTML = `Mostrando <strong>${desde}–${hasta}</strong> de <strong>${data.count}</strong> libros`
    + (f.search ? ` para “${esc(f.search)}”` : "");

  if (!data.results.length) {
    $("#grid-libros").innerHTML = `<div class="vacio"><h3>Sin resultados</h3><p>Prueba con otro término o categoría.</p></div>`;
  } else {
    $("#grid-libros").innerHTML = data.results.map((l) => `
      <article class="libro" data-url="${esc(l.url)}" tabindex="0">
        <div class="libro__portada">${portada(l)}<div class="libro__estado">${badgeDisponible(l)}</div></div>
        <div class="libro__cuerpo">
          <span class="libro__cat">${esc(CATEGORIAS[l.categoria])}</span>
          <h3 class="libro__titulo">${esc(l.titulo)}</h3>
          <p class="libro__autor">${esc(l.autor.nombre)}</p>
          <div class="libro__meta"><span>${l.año}</span><span>${esc(l.ubicacion)}</span></div>
        </div>
      </article>`).join("");
  }

  const total = Math.ceil(data.count / 20);
  if (total <= 1) { $("#paginacion").innerHTML = ""; return; }
  let html = `<button data-page="${f.page - 1}" ${data.previous ? "" : "disabled"}>‹</button>`;
  for (let i = 1; i <= total; i++) html += `<button data-page="${i}" class="${i === f.page ? "activo" : ""}">${i}</button>`;
  html += `<button data-page="${f.page + 1}" ${data.next ? "" : "disabled"}>›</button>`;
  $("#paginacion").innerHTML = html;
}

async function abrirLibro(url) {
  const modal = $("#modal-libro");
  $("#detalle-libro").innerHTML = `<div style="padding:4rem;text-align:center" class="muted">Cargando…</div>`;
  modal.showModal();
  try {
    const l = await api(url);
    const links = Object.entries(l._links).map(([k, v]) => `<a href="${esc(v)}" target="_blank">${k}</a>`).join("");
    let acciones = "";
    if (esPersonal()) {
      acciones += `<input type="number" min="1" id="prestar-usuario" placeholder="ID usuario">
        <button class="btn btn--verde" id="btn-prestar" ${l.disponible ? "" : "disabled"}>Registrar préstamo</button>`;
    }
    if (esExtendido()) acciones += `<button class="btn btn--oro" id="btn-reservar">Reservar libro</button>`;
    if (!estado.usuario) acciones += `<button class="btn btn--linea" id="btn-login-detalle">Inicia sesión para reservar o prestar</button>`;

    $("#detalle-libro").innerHTML = `
      <div class="detalle">
        <button class="modal__cerrar" aria-label="Cerrar" onclick="this.closest('dialog').close()">×</button>
        <div class="detalle__portada">${portada(l)}</div>
        <div class="detalle__info">
          <span class="libro__cat">${esc(l.categoria_display)}</span>
          <h2>${esc(l.titulo)}</h2>
          <div>${badgeDisponible(l)} <span class="badge badge--neutro">${l.prestamos_activos} en préstamo</span></div>
          <p class="muted" style="margin:0">${esc(l.sinopsis)}</p>
          <div class="ficha">
            <div><span>ISBN</span><strong>${esc(l.isbn)}</strong></div>
            <div><span>Editorial</span><strong>${esc(l.editorial)}</strong></div>
            <div><span>Año</span><strong>${l.año}</strong></div>
            <div><span>Ubicación</span><strong>${esc(l.ubicacion)}</strong></div>
            <div><span>Ejemplares</span><strong>${l.stock}</strong></div>
            <div><span>Código</span><strong>#${l.id}</strong></div>
          </div>
          <div class="autor-card">
            <div class="avatar">${iniciales(l.autor.nombre)}</div>
            <div><strong>${esc(l.autor.nombre)}</strong> <span class="rol">${esc(l.autor.nacionalidad)}</span>
              <p>${esc(l.autor.biografia)}</p></div>
          </div>
          <div class="hateoas"><span>HATEOAS:</span>${links}</div>
          <div class="acciones">${acciones}</div>
        </div>
      </div>`;

    $("#btn-prestar")?.addEventListener("click", async () => {
      const usuario_id = Number($("#prestar-usuario").value);
      if (!usuario_id) return toast("Ingresa el ID del usuario lector", true);
      try {
        const p = await api("/prestamos/", { method: "POST", body: { usuario_id, libro_id: l.id } });
        toast(`Préstamo #${p.id} registrado para ${p.usuario.nombre} · devolver el ${fecha(p.fecha_devolucion)}`);
        modal.close(); cargarLibros(); cargarEstadisticas();
      } catch (e) { toast(e.message, true); }
    });
    $("#btn-reservar")?.addEventListener("click", async () => {
      try { await api(`/libros/${l.id}/reservar/`, { method: "POST" }); toast("Reserva registrada. Te avisaremos cuando esté disponible."); }
      catch (e) { toast(e.message, true); }
    });
    $("#btn-login-detalle")?.addEventListener("click", () => { modal.close(); $("#modal-login").showModal(); });
  } catch (e) { $("#detalle-libro").innerHTML = `<div style="padding:3rem" class="error">${esc(e.message)}</div>`; }
}

/* ---------------------------- sesión ---------------------------- */
function pintarUsuario() {
  const u = estado.usuario;
  $("#nav-mis").classList.toggle("oculto", !u);
  $("#nav-gestion").classList.toggle("oculto", !esPersonal());
  if (!u) {
    $("#zona-usuario").innerHTML = `<button class="btn btn--oro" id="btn-login">Iniciar sesión</button>`;
    $("#btn-login").onclick = () => $("#modal-login").showModal();
    return;
  }
  $("#zona-usuario").innerHTML = `
    <div class="usuario-chip">
      <div class="avatar">${iniciales(u.nombre)}</div>
      <div class="usuario-chip__txt"><strong>${esc(u.nombre)}</strong><span class="rol">${esc(u.tipo_display)}</span></div>
      <button class="btn btn--linea btn--peq" id="btn-logout">Salir</button>
    </div>`;
  $("#btn-logout").onclick = async () => {
    try { await api("/auth/logout/", { method: "POST" }); } catch (_) { /* token ya inválido */ }
    cerrarSesionLocal(); toast("Sesión cerrada");
  };
}

function cerrarSesionLocal() {
  estado.token = null; estado.usuario = null;
  localStorage.removeItem("bib_token"); localStorage.removeItem("bib_usuario");
  pintarUsuario(); mostrarVista("catalogo");
}

$("#form-login").addEventListener("submit", async (ev) => {
  if (ev.submitter?.value === "cancel") return;
  ev.preventDefault();
  const fd = new FormData(ev.target);
  try {
    const r = await api("/auth/token/", { method: "POST", body: Object.fromEntries(fd) });
    estado.token = r.token; estado.usuario = r.usuario;
    localStorage.setItem("bib_token", r.token); localStorage.setItem("bib_usuario", JSON.stringify(r.usuario));
    $("#modal-login").close(); ev.target.reset(); $("#login-error").textContent = "";
    pintarUsuario(); toast(`¡Bienvenido(a), ${r.usuario.nombre}!`);
    mostrarVista(esPersonal() ? "gestion" : "mis-prestamos");
  } catch (e) { $("#login-error").textContent = e.message; }
});

$$("[data-demo]").forEach((b) => b.addEventListener("click", () => {
  const f = $("#form-login");
  f.username.value = b.dataset.demo;
  f.password.value = b.dataset.demo === "admin" ? "Admin2026!" : "Biblio2026!";
}));

/* ---------------------------- mis préstamos ---------------------------- */
async function cargarMisPrestamos() {
  try {
    const [perfil, prestamos] = await Promise.all([api("/usuarios/perfil/"), api("/prestamos/?limit=50")]);
    const pct = Math.min(perfil.prestamos_activos / 5 * 100, 100);
    $("#perfil").innerHTML = `
      <div class="avatar">${iniciales(perfil.nombre)}</div>
      <div><h3>${esc(perfil.nombre)}</h3>
        <p>${esc(perfil.tipo_display)} · ${esc(perfil.carrera)} · Código ${esc(perfil.codigo)}</p>
        <p>${esc(perfil.email)} · ${esc(perfil.telefono)}</p></div>
      <div class="cupo"><span>Préstamos activos</span><strong>${perfil.prestamos_activos} / 5</strong>
        <div class="barra-cupo"><i style="width:${pct}%"></i></div></div>`;

    if (!prestamos.results.length) {
      $("#lista-mis-prestamos").innerHTML = `<p class="muted">Aún no tienes préstamos registrados.</p>`;
      return;
    }
    $("#lista-mis-prestamos").innerHTML = prestamos.results.map((p) => {
      const dias = p.estado === "activo" ? `<span class="badge badge--warn">${p.dias_restantes} días restantes</span>`
        : p.estado === "vencido" ? `<span class="badge badge--no">${Math.abs(p.dias_restantes)} días de retraso</span>` : "";
      const multa = Number(p.multa) > 0 ? `<span class="multa">Multa S/ ${p.multa}</span>` : "";
      return `
        <article class="prestamo prestamo--${p.estado}">
          ${portada(p.libro, "mini")}
          <div>
            <h4>${esc(p.libro.titulo)}</h4>
            <p>${esc(p.libro.autor)}</p>
            <p>Prestado: ${fecha(p.fecha_prestamo)} · Devolver: <strong>${fecha(p.fecha_devolucion)}</strong></p>
            ${p.fecha_entrega ? `<p>Entregado: ${fecha(p.fecha_entrega)}</p>` : ""}
            <div class="prestamo__pie">${badgeEstado(p)} ${dias} ${multa}</div>
          </div>
        </article>`;
    }).join("");
  } catch (e) { toast(e.message, true); }
}

/* ---------------------------- gestión ---------------------------- */
async function cargarGestion() {
  const tab = estado.tabGestion;
  const ruta = tab === "vencidos" ? "/prestamos/vencidos/?limit=50" : `/prestamos/?estado=${tab}&limit=50`;
  const tbody = $("#tabla-prestamos");
  tbody.innerHTML = `<tr><td colspan="8" class="muted">Cargando…</td></tr>`;
  try {
    const data = await api(ruta);
    if (!data.results.length) { tbody.innerHTML = `<tr><td colspan="8" class="muted">No hay préstamos en este estado.</td></tr>`; return; }
    tbody.innerHTML = data.results.map((p) => `
      <tr>
        <td><div class="celda-libro">${portada(p.libro)}<span>${esc(p.libro.titulo)}</span></div></td>
        <td>${esc(p.usuario.nombre)}<br><small class="muted">${esc(p.usuario.tipo_display)} · ID ${p.usuario.id}</small></td>
        <td>${fecha(p.fecha_prestamo)}</td>
        <td>${fecha(p.fecha_devolucion)}</td>
        <td>${badgeEstado(p)}</td>
        <td>${p.estado === "devuelto" ? "—" : p.dias_restantes}</td>
        <td>${Number(p.multa) > 0 ? `<span class="multa">S/ ${p.multa}</span>` : "S/ 0.00"}</td>
        <td>${p.estado !== "devuelto" ? `<button class="btn btn--verde btn--peq" data-devolver="${p.id}">Devolver</button>` : ""}</td>
      </tr>`).join("");
  } catch (e) { tbody.innerHTML = `<tr><td colspan="8" class="error">${esc(e.message)}</td></tr>`; }
}

$("#tabla-prestamos").addEventListener("click", async (ev) => {
  const id = ev.target.dataset.devolver;
  if (!id) return;
  try {
    const p = await api(`/prestamos/${id}/devolver/`, { method: "POST" });
    toast(`Devuelto: ${p.libro.titulo}` + (Number(p.multa) > 0 ? ` · multa S/ ${p.multa}` : ""));
    cargarGestion();
  } catch (e) { toast(e.message, true); }
});

$("#tabs-gestion").addEventListener("click", (ev) => {
  const t = ev.target.closest(".tab");
  if (!t) return;
  $$(".tab").forEach((x) => x.classList.toggle("activo", x === t));
  estado.tabGestion = t.dataset.tab;
  cargarGestion();
});

/* ---------------------------- navegación ---------------------------- */
function mostrarVista(nombre) {
  if ((nombre === "mis-prestamos" && !estado.usuario) || (nombre === "gestion" && !esPersonal())) nombre = "catalogo";
  $$(".vista").forEach((v) => v.classList.toggle("oculto", v.id !== `vista-${nombre}`));
  $$(".nav__link[data-vista]").forEach((a) => a.classList.toggle("activo", a.dataset.vista === nombre));
  if (location.hash !== `#${nombre}`) history.replaceState(null, "", `#${nombre}`);
  if (nombre === "mis-prestamos") cargarMisPrestamos();
  if (nombre === "gestion") cargarGestion();
  window.scrollTo({ top: 0 });
}

$$(".nav__link[data-vista]").forEach((a) => a.addEventListener("click", (ev) => { ev.preventDefault(); mostrarVista(a.dataset.vista); }));

/* ---------------------------- eventos del catálogo ---------------------------- */
$("#chips-categorias").addEventListener("click", (ev) => {
  const c = ev.target.closest(".chip");
  if (!c) return;
  $$(".chip").forEach((x) => x.classList.toggle("activo", x === c));
  Object.assign(estado.filtros, { categoria: c.dataset.cat, page: 1 });
  cargarLibros();
});
$("#form-busqueda").addEventListener("submit", (ev) => {
  ev.preventDefault();
  Object.assign(estado.filtros, { search: $("#busqueda").value.trim(), page: 1 });
  cargarLibros();
  $("#catalogo-libros").scrollIntoView();
});
$("#f-disponible").addEventListener("change", (e) => { Object.assign(estado.filtros, { disponible: e.target.checked, page: 1 }); cargarLibros(); });
$("#f-anio").addEventListener("change", (e) => { Object.assign(estado.filtros, { anio: e.target.value, page: 1 }); cargarLibros(); });
$("#f-orden").addEventListener("change", (e) => { Object.assign(estado.filtros, { ordering: e.target.value, page: 1 }); cargarLibros(); });
$("#paginacion").addEventListener("click", (ev) => {
  const b = ev.target.closest("button[data-page]");
  if (!b || b.disabled) return;
  estado.filtros.page = Number(b.dataset.page);
  cargarLibros();
  $("#catalogo-libros").scrollIntoView();
});
$("#grid-libros").addEventListener("click", (ev) => { const c = ev.target.closest(".libro"); if (c) abrirLibro(c.dataset.url); });
$("#grid-libros").addEventListener("keydown", (ev) => { if (ev.key === "Enter" && ev.target.classList.contains("libro")) abrirLibro(ev.target.dataset.url); });
$("#modal-libro").addEventListener("click", (ev) => { if (ev.target.id === "modal-libro") ev.target.close(); });

/* ---------------------------- inicio ---------------------------- */
pintarUsuario();
cargarEstadisticas();
cargarLibros();
mostrarVista((location.hash || "#catalogo").slice(1));
