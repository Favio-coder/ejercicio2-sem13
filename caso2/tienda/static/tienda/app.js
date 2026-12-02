/* ==========================================================================
   TecnoMarket Perú – cliente SPA de la API REST (vanilla JS)
   ========================================================================== */
const API = "/api";
const $ = (s, c = document) => c.querySelector(s);
const $$ = (s, c = document) => [...c.querySelectorAll(s)];

const st = {
  token: localStorage.getItem("tm_token"),
  usuario: JSON.parse(localStorage.getItem("tm_usuario") || "null"),
  f: { page: 1, search: "", categoria: "", marca: "", precio_min: "", precio_max: "", disponible: false, oferta: false, ordering: "-fecha_creacion" },
  categorias: [],
  carrito: null,
};

const ESTADOS = ["pendiente", "pagada", "enviada", "entregada"];
const METODOS = { culqi: "Tarjeta (Culqi)", mercadopago: "MercadoPago", niubiz: "Niubiz", yape: "Yape / Plin", contraentrega: "Contra entrega" };
const ICONO_CARRITO = '<svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>';

/* ---------------------------- utilidades ---------------------------- */
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const soles = (n) => "S/ " + Number(n).toLocaleString("es-PE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fecha = (f) => new Date(f.length === 10 ? f + "T12:00:00" : f).toLocaleDateString("es-PE", { day: "2-digit", month: "short", year: "numeric" });
const iniciales = (u) => (((u.first_name || u.username || "?")[0] || "") + ((u.last_name || "")[0] || "")).toUpperCase();
const estrellas = (r) => { const n = Math.round(r || 0); return "★".repeat(n) + "☆".repeat(5 - n); };
const esStaff = () => ["admin", "vendedor"].includes(st.usuario?.rol);

function toast(msg, error = false) {
  const t = document.createElement("div");
  t.className = "toast" + (error ? " toast--error" : "");
  t.textContent = msg;
  const cont = $("#toasts");
  ($("dialog[open]") || document.body).appendChild(cont); // visible también sobre modales
  cont.appendChild(t);
  setTimeout(() => t.remove(), 4000);
}

async function api(ruta, { method = "GET", body } = {}) {
  const headers = { Accept: "application/json" };
  if (body) headers["Content-Type"] = "application/json";
  if (st.token) headers.Authorization = `Token ${st.token}`;
  const r = await fetch(ruta.startsWith("http") ? ruta : API + ruta, { method, headers, body: body ? JSON.stringify(body) : undefined });
  if (r.status === 204) return null;
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && st.token) salirLocal();
  if (!r.ok) {
    const msg = data.detail || Object.values(data).flat().join(" ") || `Error ${r.status}`;
    const e = new Error(msg); e.status = r.status; throw e;
  }
  return data;
}

/* ---------------------------- catálogo ---------------------------- */
async function cargarCategorias() {
  st.categorias = await api("/categorias/");
  $("#categorias").innerHTML = st.categorias.map((c) => `
    <div class="cat" data-cat="${c.slug}"><img src="${esc(c.imagen)}" alt="${esc(c.nombre)}"><strong>${esc(c.nombre)}</strong><small>${c.total_productos} productos</small></div>`).join("");
  const total = st.categorias.reduce((a, c) => a + c.total_productos, 0);
  $("#f-categorias").innerHTML = `<button class="activo" data-cat="">Todas <small>${total}</small></button>` +
    st.categorias.map((c) => `<button data-cat="${c.slug}">${esc(c.nombre)} <small>${c.total_productos}</small></button>`).join("");
}

async function cargarMarcas() {
  const marcas = await api("/productos/marcas/");
  $("#f-marcas").innerHTML = marcas.map((m) => `<button data-marca="${esc(m.marca)}">${esc(m.marca)}</button>`).join("");
}

async function cargarHero() {
  try {
    const d = await api("/productos/?categoria=laptops&ordering=-precio&page_size=1");
    const p = d.results[0];
    if (!p) return;
    $("#hero-destacado").innerHTML = `
      ${p.descuento ? `<div class="tarjeta-oferta">-${p.descuento}% HOY</div>` : ""}
      <img src="${esc(p.imagenes[0]?.url)}" alt="${esc(p.nombre)}">
      <div class="tarjeta-precio" data-url="${esc(p.url)}"><small>${esc(p.marca)} · Destacado</small><strong>${esc(p.nombre)}</strong>
        <span class="precio">${soles(p.precio_con_descuento)}</span> ${p.descuento ? `<span class="precio-antes">${soles(p.precio)}</span>` : ""}</div>`;
  } catch (_) { /* el hero es decorativo */ }
}

async function cargarProductos() {
  const f = st.f;
  const p = new URLSearchParams({ page: f.page, ordering: f.ordering });
  for (const k of ["search", "categoria", "marca", "precio_min", "precio_max"]) if (f[k]) p.set(k, f[k]);
  if (f.disponible) p.set("disponible", "true");
  if (f.oferta) p.set("con_descuento", "true");
  $("#grid").innerHTML = Array(8).fill('<div class="skeleton"></div>').join("");
  try {
    const d = await api(`/productos/?${p}`);
    pintarProductos(d);
  } catch (e) {
    $("#grid").innerHTML = `<div class="vacio"><h3>${e.status === 429 ? "Demasiadas peticiones (HTTP 429)" : "Error al cargar"}</h3><p>${esc(e.message)}</p></div>`;
  }
}

function tarjeta(p) {
  const img = p.imagenes[0]?.url || "";
  const stock = !p.disponible ? `<span class="stock stock--no">Agotado</span>` : p.stock <= 5 ? `<span class="stock stock--bajo">¡Últimas ${p.stock}!</span>` : `<span class="stock">En stock</span>`;
  return `
    <article class="card">
      <div class="card__img" data-url="${esc(p.url)}">
        <img src="${esc(img)}" alt="${esc(p.nombre)}" loading="lazy">
        ${!p.disponible ? '<span class="etiqueta etiqueta--agotado">Agotado</span>' : p.descuento ? `<span class="etiqueta">-${p.descuento}%</span>` : ""}
      </div>
      <div class="card__cuerpo">
        <span class="card__marca">${esc(p.marca)} · ${esc(p.categoria.nombre)}</span>
        <h3 class="card__nombre" data-url="${esc(p.url)}">${esc(p.nombre)}</h3>
        <span class="estrellas">${estrellas(p.rating_promedio)}<small>${p.rating_promedio ?? "–"} (${p.total_resenas})</small></span>
        <div class="precios"><span class="precio">${soles(p.precio_con_descuento)}</span>${p.descuento ? `<span class="precio-antes">${soles(p.precio)}</span>` : ""}</div>
        <div class="card__pie">${stock}
          <button class="btn-agregar" data-agregar="${p.id}" ${p.disponible ? "" : "disabled"} title="Agregar al carrito">${ICONO_CARRITO}</button></div>
      </div>
    </article>`;
}

function pintarProductos(d) {
  const f = st.f;
  const cat = st.categorias.find((c) => c.slug === f.categoria);
  $("#titulo-resultados").textContent = f.search ? `Resultados para “${f.search}”` : cat ? cat.nombre : f.marca ? `Productos ${f.marca}` : "Todos los productos";
  const desde = d.count ? (f.page - 1) * 24 + 1 : 0;
  $("#info-resultados").textContent = `Mostrando ${desde}–${Math.min(f.page * 24, d.count)} de ${d.count} productos`;
  $("#grid").innerHTML = d.results.length ? d.results.map(tarjeta).join("") : `<div class="vacio"><h3>No encontramos productos</h3><p>Prueba quitando algunos filtros.</p></div>`;
  const total = Math.ceil(d.count / 24);
  let h = "";
  if (total > 1) {
    h += `<button data-page="${f.page - 1}" ${d.previous ? "" : "disabled"}>‹</button>`;
    for (let i = 1; i <= total; i++) h += `<button data-page="${i}" class="${i === f.page ? "activo" : ""}">${i}</button>`;
    h += `<button data-page="${f.page + 1}" ${d.next ? "" : "disabled"}>›</button>`;
  }
  $("#paginacion").innerHTML = h;
}

/* ---------------------------- detalle ---------------------------- */
async function abrirProducto(url) {
  const m = $("#modal-producto");
  $("#detalle").innerHTML = `<div style="padding:5rem;text-align:center" class="muted">Cargando…</div>`;
  m.showModal();
  try {
    const [p, res] = await Promise.all([api(url), api(url + "reseñas/")]);
    const specs = Object.entries(p.especificaciones).map(([k, v]) => `<tr><td>${esc(k.replaceAll("_", " "))}</td><td>${esc(v === true ? "Sí" : v)}</td></tr>`).join("");
    const resenas = res.results.map((r) => `
      <div class="resena"><span class="estrellas">${estrellas(r.calificacion)}</span>
        ${r.es_compra_verificada ? '<span class="verificada"> ✔ Compra verificada</span>' : ""}
        <h5>${esc(r.titulo)}</h5><p>${esc(r.comentario)}</p><small>${esc(r.usuario)} · ${fecha(r.fecha_creacion)}</small></div>`).join("") || `<p class="muted">Aún no hay reseñas.</p>`;
    $("#detalle").innerHTML = `
      <div class="detalle">
        <button class="x" onclick="this.closest('dialog').close()">×</button>
        <div class="galeria">
          <div class="galeria__principal"><img id="img-principal" src="${esc(p.imagenes[0]?.url)}" alt="${esc(p.nombre)}"></div>
          <div class="galeria__miniaturas">${p.imagenes.map((i, n) => `<img src="${esc(i.url)}" class="${n ? "" : "activo"}" alt="">`).join("")}</div>
        </div>
        <div class="info">
          <span class="card__marca">${esc(p.marca)} · ${esc(p.categoria.nombre)} · SKU ${esc(p.sku)}</span>
          <h2>${esc(p.nombre)}</h2>
          <span class="estrellas">${estrellas(p.rating_promedio)}<small>${p.rating_promedio ?? "Sin calificación"} · ${p.total_resenas} reseñas</small></span>
          <div class="info__precio"><span class="precio">${soles(p.precio_con_descuento)}</span>
            ${p.descuento ? `<span class="precio-antes">${soles(p.precio)}</span><span class="ahorro">Ahorras ${soles(p.precio - p.precio_con_descuento)}</span>` : ""}
            <span class="${p.disponible ? "stock" : "stock stock--no"}">${p.disponible ? `${p.stock} unidades disponibles` : "Agotado"}</span></div>
          <p class="muted" style="margin:0">${esc(p.descripcion)}</p>
          <div class="comprar">
            <div class="cantidad"><button data-q="-1">−</button><input id="cant" value="1" inputmode="numeric"><button data-q="1">+</button></div>
            <button class="btn btn--primario" id="btn-agregar-det" ${p.disponible ? "" : "disabled"}>Agregar al carrito</button>
          </div>
          <div class="vendedor">🏪 Vendido por <b>${esc(p.tienda)}</b> · <a href="${esc(p.vendedor)}" target="_blank" class="muted">perfil del vendedor ↗</a></div>
          <h4 style="margin:.4rem 0 0">Especificaciones técnicas</h4>
          <table class="specs">${specs}</table>
          <h4 style="margin:.6rem 0 0">Reseñas de clientes</h4>
          ${st.usuario ? `<form class="form-resena" id="form-resena">
            <div class="calif">${[1, 2, 3, 4, 5].map((n) => `<button type="button" data-c="${n}" class="${n <= 5 ? "on" : ""}">★</button>`).join("")}</div>
            <input name="titulo" placeholder="Título de tu reseña" required maxlength="100">
            <textarea name="comentario" rows="2" placeholder="¿Qué te pareció el producto?" required></textarea>
            <button class="btn btn--oscuro btn--peq">Publicar reseña</button></form>` : ""}
          <div>${resenas}</div>
        </div>
      </div>`;
    $$(".galeria__miniaturas img").forEach((im) => im.addEventListener("click", () => {
      $("#img-principal").src = im.src; $$(".galeria__miniaturas img").forEach((x) => x.classList.toggle("activo", x === im));
    }));
    $$("[data-q]").forEach((b) => b.addEventListener("click", () => {
      const v = Math.min(Math.max(1, Number($("#cant").value) + Number(b.dataset.q)), p.stock || 1); $("#cant").value = v;
    }));
    $("#btn-agregar-det").addEventListener("click", () => agregar(p.id, Number($("#cant").value)));
    let calif = 5;
    $$(".calif button").forEach((b) => b.addEventListener("click", () => {
      calif = Number(b.dataset.c); $$(".calif button").forEach((x) => x.classList.toggle("on", Number(x.dataset.c) <= calif));
    }));
    $("#form-resena")?.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const fd = Object.fromEntries(new FormData(ev.target));
      try { await api("/reseñas/", { method: "POST", body: { producto: p.id, calificacion: calif, ...fd } }); toast("¡Gracias por tu reseña!"); abrirProducto(url); }
      catch (e) { toast(e.message, true); }
    });
  } catch (e) { $("#detalle").innerHTML = `<div style="padding:3rem" class="error">${esc(e.message)}</div>`; }
}

/* ---------------------------- carrito ---------------------------- */
async function cargarCarrito() {
  if (!st.usuario) { st.carrito = null; $("#badge-carrito").textContent = "0"; return; }
  try { st.carrito = await api("/carrito/"); pintarCarrito(); } catch (e) { toast(e.message, true); }
}

function pintarCarrito() {
  const c = st.carrito;
  $("#badge-carrito").textContent = c ? c.cantidad_items : 0;
  if (!c || !c.items.length) {
    $("#carrito-cant").textContent = "";
    $("#carrito-items").innerHTML = `<div class="carrito-vacio"><svg viewBox="0 0 24 24"><circle cx="9" cy="20" r="1.5"/><circle cx="18" cy="20" r="1.5"/><path d="M2 3h3l2.6 12.4a2 2 0 0 0 2 1.6h8.8a2 2 0 0 0 2-1.6L22 7H6"/></svg>
      <h4>${st.usuario ? "Tu carrito está vacío" : "Inicia sesión para comprar"}</h4><p>Explora el catálogo y agrega tus productos favoritos.</p></div>`;
    $("#carrito-pie").innerHTML = st.usuario ? "" : `<button class="btn btn--primario btn--bloque" onclick="document.getElementById('modal-login').showModal()">Iniciar sesión</button>`;
    return;
  }
  $("#carrito-cant").textContent = `(${c.cantidad_items})`;
  $("#carrito-items").innerHTML = c.items.map((i) => `
    <div class="item">
      <img src="${esc(i.producto.imagen)}" alt="">
      <div><h5>${esc(i.producto.nombre)}</h5><small class="muted">${soles(i.producto.precio_con_descuento)} c/u</small>
        <div class="cantidad" style="margin-top:.4rem;width:max-content"><button data-upd="${i.producto.id}" data-n="${i.cantidad - 1}">−</button><input value="${i.cantidad}" readonly><button data-upd="${i.producto.id}" data-n="${i.cantidad + 1}">+</button></div></div>
      <div class="item__der"><strong>${soles(i.subtotal)}</strong><button class="quitar" data-quitar="${i.producto.id}">Quitar</button></div>
    </div>`).join("") + `<button class="quitar" id="vaciar" style="margin-top:.8rem">Vaciar carrito</button>`;
  $("#carrito-pie").innerHTML = `
    <div class="cupon"><input id="cupon" placeholder="Cupón (ej. CYBERWOW)" value="${esc(c.cupon || "")}"><button class="btn btn--linea btn--peq" id="aplicar-cupon">Aplicar</button></div>
    <div class="fila"><span>Subtotal</span><span>${soles(c.subtotal)}</span></div>
    ${Number(c.descuento_cupon) > 0 ? `<div class="fila fila--desc"><span>Cupón ${esc(c.cupon)}</span><span>− ${soles(c.descuento_cupon)}</span></div>` : ""}
    <div class="fila muted"><span>IGV incluido (18%)</span><span>${soles(c.impuestos)}</span></div>
    <div class="fila fila--total"><span>Total</span><span>${soles(c.total_con_descuento)}</span></div>
    <form id="form-checkout" style="display:grid;gap:.5rem">
      <input name="direccion_envio" required placeholder="Dirección de envío" value="${esc(st.perfil?.direccion || "")}">
      <div class="metodos">${Object.entries(METODOS).map(([k, v], n) => `<label><input type="radio" name="metodo_pago" value="${k}" ${n ? "" : "checked"}>${v}</label>`).join("")}</div>
      <button class="btn btn--primario btn--bloque">Pagar ${soles(c.total_con_descuento)}</button>
    </form>`;
}

async function agregar(producto_id, cantidad = 1) {
  if (!st.usuario) { $("#modal-login").showModal(); return; }
  try {
    st.carrito = await api("/carrito/agregar/", { method: "POST", body: { producto_id, cantidad } });
    pintarCarrito();
    toast("Producto agregado al carrito");
    $("#btn-carrito").classList.remove("salto"); void $("#btn-carrito").offsetWidth; $("#btn-carrito").classList.add("salto");
  } catch (e) { toast(e.message, true); }
}

function abrirDrawer(abrir = true) {
  $("#drawer").classList.toggle("abierto", abrir);
  $("#velo").classList.toggle("oculto", !abrir);
  if (abrir) cargarCarrito();
}

$("#carrito-items").addEventListener("click", async (ev) => {
  const b = ev.target.closest("button");
  if (!b) return;
  try {
    if (b.dataset.quitar) st.carrito = await api("/carrito/eliminar/", { method: "POST", body: { producto_id: Number(b.dataset.quitar) } });
    else if (b.dataset.upd) {
      const n = Number(b.dataset.n);
      st.carrito = n < 1 ? await api("/carrito/eliminar/", { method: "POST", body: { producto_id: Number(b.dataset.upd) } })
        : await api("/carrito/actualizar/", { method: "POST", body: { producto_id: Number(b.dataset.upd), cantidad: n } });
    } else if (b.id === "vaciar") st.carrito = await api("/carrito/vaciar/", { method: "POST" });
    pintarCarrito();
  } catch (e) { toast(e.message, true); }
});

$("#carrito-pie").addEventListener("click", async (ev) => {
  if (ev.target.id !== "aplicar-cupon") return;
  try { st.carrito = await api("/carrito/cupon/", { method: "POST", body: { codigo: $("#cupon").value.trim() } }); pintarCarrito(); toast("Cupón aplicado"); }
  catch (e) { toast(e.message, true); }
});

$("#carrito-pie").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const datos = Object.fromEntries(new FormData(ev.target));
  try {
    const o = await api("/carrito/checkout/", { method: "POST", body: datos });
    abrirDrawer(false);
    await cargarCarrito();
    $("#exito").innerHTML = `<div class="exito"><div class="exito__icono"><svg viewBox="0 0 24 24"><path d="m5 12 5 5L20 7"/></svg></div>
      <h3>¡Orden #${o.id} registrada!</h3>
      <p class="muted">Total ${soles(o.total)} · ${esc(o.metodo_pago_display)}<br>Entrega estimada entre el <b>${fecha(o.tiempo_estimado_entrega.desde)}</b> y el <b>${fecha(o.tiempo_estimado_entrega.hasta)}</b></p>
      <button class="btn btn--primario" onclick="this.closest('dialog').close(); location.hash='#ordenes'">Ver mis órdenes</button></div>`;
    $("#modal-exito").showModal();
    cargarProductos();
  } catch (e) { toast(e.message, true); }
});

/* ---------------------------- órdenes ---------------------------- */
async function cargarOrdenes() {
  try {
    const [perfil, d] = await Promise.all([api("/usuarios/perfil/"), api("/ordenes/mis-ordenes/")]);
    st.perfil = perfil;
    st.usuario = { ...st.usuario, puntos: perfil.puntos };  // refresca los puntos en la cabecera
    localStorage.setItem("tm_usuario", JSON.stringify(st.usuario));
    pintarCuenta();
    $("#perfil").innerHTML = `<div class="cuenta__avatar">${iniciales(perfil)}</div>
      <div><h3>${esc(perfil.first_name)} ${esc(perfil.last_name)}</h3><p>${esc(perfil.email)} · ${esc(perfil.direccion || perfil.nombre_tienda || "")}</p></div>
      <div class="puntos"><strong>${perfil.puntos.toLocaleString("es-PE")}</strong><span>puntos TecnoMarket</span></div>`;
    $("#lista-ordenes").innerHTML = d.results.length ? d.results.map((o) => {
      const idx = ESTADOS.indexOf(o.estado);
      const linea = o.estado === "cancelada" ? "" : `<div class="linea-tiempo">${ESTADOS.map((e, n) => `<div class="paso ${n <= idx ? "ok" : ""}"><i>${n <= idx ? "✓" : n + 1}</i>${e[0].toUpperCase() + e.slice(1)}</div>`).join("")}</div>`;
      return `<article class="orden">
        <div class="orden__cab"><h4>Orden #${o.id} <span class="muted" style="font-weight:500;font-size:.85rem">· ${fecha(o.fecha_creacion)}</span></h4><span class="estado estado--${o.estado}">${esc(o.estado_display)}</span></div>
        <div class="orden__items">${o.items.map((i) => `<div><img src="${esc(i.imagen)}" alt="">${i.cantidad}× ${esc(i.nombre_producto)}</div>`).join("")}</div>
        ${linea}
        <div class="orden__pie"><span>${esc(o.metodo_pago_display)} · ${o.numero_seguimiento ? `Seguimiento <b>${esc(o.numero_seguimiento)}</b>` : `Entrega estimada ${fecha(o.tiempo_estimado_entrega.desde)} – ${fecha(o.tiempo_estimado_entrega.hasta)}`}</span>
          <span>${o.estado === "pendiente" ? `<button class="btn btn--linea btn--peq" data-cancelar="${o.id}">Cancelar orden</button> ` : ""}<strong>${soles(o.total)}</strong></span></div>
      </article>`;
    }).join("") : `<p class="muted">Todavía no tienes órdenes.</p>`;
  } catch (e) { toast(e.message, true); }
}

$("#lista-ordenes").addEventListener("click", async (ev) => {
  const id = ev.target.dataset.cancelar;
  if (!id) return;
  try { await api(`/ordenes/${id}/cancelar/`, { method: "POST" }); toast(`Orden #${id} cancelada, stock devuelto`); cargarOrdenes(); }
  catch (e) { toast(e.message, true); }
});

/* ---------------------------- panel admin / vendedor ---------------------------- */
async function cargarPanel() {
  try {
    const d = await api("/ordenes/?limit=50");
    if (st.usuario.rol === "admin") {
      const r = await api("/ordenes/resumen/");
      const est = Object.fromEntries(r.por_estado.map((x) => [x.estado, x.cantidad]));
      $("#kpis").innerHTML = `<div class="kpi kpi--dark"><small>Ventas totales</small><strong>${soles(r.ventas_totales)}</strong></div>
        <div class="kpi"><small>Órdenes</small><strong>${r.ordenes}</strong></div>
        <div class="kpi"><small>Ticket promedio</small><strong>${soles(r.ticket_promedio)}</strong></div>
        <div class="kpi"><small>Por despachar</small><strong>${(est.pagada || 0) + (est.pendiente || 0)}</strong></div>`;
    } else {
      $("#kpis").innerHTML = `<div class="kpi kpi--dark"><small>Tienda</small><strong>${esc(st.usuario.nombre_tienda)}</strong></div>
        <div class="kpi"><small>Órdenes con mis productos</small><strong>${d.count}</strong></div>`;
    }
    $("#tabla-ordenes").innerHTML = d.results.map((o) => {
      const opciones = [o.estado, ...({ pendiente: ["pagada", "cancelada"], pagada: ["enviada", "cancelada"], enviada: ["entregada"] }[o.estado] || [])];
      return `<tr><td><b>#${o.id}</b><br><small class="muted">${fecha(o.fecha_creacion)}</small></td><td>${esc(o.usuario)}</td>
        <td><div class="miniaturas">${o.items.map((i) => `<img src="${esc(i.imagen)}" title="${esc(i.nombre_producto)}">`).join("")}</div></td>
        <td>${esc(o.metodo_pago_display)}</td><td><b>${soles(o.total)}</b></td><td>${esc(o.numero_seguimiento || "—")}</td>
        <td>${opciones.length > 1 ? `<select data-orden="${o.id}">${opciones.map((e) => `<option value="${e}">${e}</option>`).join("")}</select>` : `<span class="estado estado--${o.estado}">${esc(o.estado_display)}</span>`}</td></tr>`;
    }).join("");
  } catch (e) { toast(e.message, true); }
}

$("#tabla-ordenes").addEventListener("change", async (ev) => {
  const id = ev.target.dataset.orden;
  if (!id) return;
  try { const o = await api(`/ordenes/${id}/`, { method: "PATCH", body: { estado: ev.target.value } }); toast(`Orden #${id} → ${o.estado_display}${o.numero_seguimiento ? " · " + o.numero_seguimiento : ""}`); cargarPanel(); }
  catch (e) { toast(e.message, true); cargarPanel(); }
});

/* ---------------------------- sesión ---------------------------- */
function pintarCuenta() {
  const u = st.usuario;
  $("#nav-ordenes").classList.toggle("oculto", !u);
  $("#nav-panel").classList.toggle("oculto", !esStaff());
  $("#zona-cuenta").innerHTML = u
    ? `<div class="cuenta"><div class="cuenta__avatar">${iniciales(u)}</div><div class="cuenta__txt"><strong>${esc(u.first_name || u.username)}</strong><small>${esc(u.rol_display)} · ${u.puntos} pts</small></div>
       <button class="btn btn--linea btn--peq" id="salir">Salir</button></div>`
    : `<button class="btn btn--oscuro btn--peq" id="entrar">Iniciar sesión</button>`;
  $("#entrar")?.addEventListener("click", () => $("#modal-login").showModal());
  $("#salir")?.addEventListener("click", async () => { try { await api("/auth/logout/", { method: "POST" }); } catch (_) { } salirLocal(); toast("Sesión cerrada"); });
}

function salirLocal() {
  st.token = null; st.usuario = null; st.carrito = null;
  localStorage.removeItem("tm_token"); localStorage.removeItem("tm_usuario");
  pintarCuenta(); pintarCarrito(); mostrar("tienda");
}

$("#form-login").addEventListener("submit", async (ev) => {
  if (ev.submitter?.value === "cancel") return;
  ev.preventDefault();
  try {
    const r = await api("/auth/token/", { method: "POST", body: Object.fromEntries(new FormData(ev.target)) });
    st.token = r.token; st.usuario = r.usuario; st.perfil = r.usuario;
    localStorage.setItem("tm_token", r.token); localStorage.setItem("tm_usuario", JSON.stringify(r.usuario));
    $("#modal-login").close(); ev.target.reset(); $("#login-error").textContent = "";
    pintarCuenta(); cargarCarrito(); toast(`¡Hola, ${r.usuario.first_name || r.usuario.username}!`);
    if (esStaff()) mostrar("panel");
  } catch (e) { $("#login-error").textContent = e.message; }
});
$$("[data-demo]").forEach((b) => b.addEventListener("click", () => {
  const f = $("#form-login"); f.username.value = b.dataset.demo; f.password.value = b.dataset.demo === "admin" ? "Admin2026!" : "Tecno2026!";
}));

/* ---------------------------- navegación y eventos ---------------------------- */
function mostrar(v) {
  if ((v === "ordenes" && !st.usuario) || (v === "panel" && !esStaff())) v = "tienda";
  if (!["tienda", "ordenes", "panel"].includes(v)) v = "tienda";
  $$(".vista").forEach((x) => x.classList.toggle("oculto", x.id !== `vista-${v}`));
  $$(".accion").forEach((a) => a.classList.toggle("activo", a.dataset.vista === v));
  if (v === "ordenes") cargarOrdenes();
  if (v === "panel") cargarPanel();
  if (location.hash !== "#" + v && !(v === "tienda" && location.hash === "#catalogo")) history.replaceState(null, "", "#" + v);
  window.scrollTo({ top: 0 });
}
window.addEventListener("hashchange", () => mostrar(location.hash.slice(1) === "catalogo" ? "tienda" : location.hash.slice(1)));
$$("[data-vista]").forEach((a) => a.addEventListener("click", (ev) => { ev.preventDefault(); mostrar(a.dataset.vista); }));

function filtrar(cambios) { Object.assign(st.f, cambios, { page: 1 }); cargarProductos(); }

$("#categorias").addEventListener("click", (ev) => {
  const c = ev.target.closest(".cat"); if (!c) return;
  const nueva = st.f.categoria === c.dataset.cat ? "" : c.dataset.cat;
  $$(".cat").forEach((x) => x.classList.toggle("activo", x.dataset.cat === nueva && !!nueva));
  $$("#f-categorias button").forEach((x) => x.classList.toggle("activo", x.dataset.cat === nueva));
  filtrar({ categoria: nueva }); $("#catalogo").scrollIntoView({ behavior: "smooth" });
});
$("#f-categorias").addEventListener("click", (ev) => {
  const b = ev.target.closest("button"); if (!b) return;
  $$("#f-categorias button").forEach((x) => x.classList.toggle("activo", x === b));
  $$(".cat").forEach((x) => x.classList.toggle("activo", x.dataset.cat === b.dataset.cat && !!b.dataset.cat));
  filtrar({ categoria: b.dataset.cat });
});
$("#f-marcas").addEventListener("click", (ev) => {
  const b = ev.target.closest("button"); if (!b) return;
  const nueva = st.f.marca === b.dataset.marca ? "" : b.dataset.marca;
  $$("#f-marcas button").forEach((x) => x.classList.toggle("activo", x.dataset.marca === nueva));
  filtrar({ marca: nueva });
});
$$(".rapidos button").forEach((b) => b.addEventListener("click", () => {
  const [min, max] = b.dataset.rango.split("-"); $("#f-min").value = min; $("#f-max").value = max; filtrar({ precio_min: min, precio_max: max });
}));
["#f-min", "#f-max"].forEach((s) => $(s).addEventListener("change", () => filtrar({ precio_min: $("#f-min").value, precio_max: $("#f-max").value })));
$("#f-disponible").addEventListener("change", (e) => filtrar({ disponible: e.target.checked }));
$("#f-oferta").addEventListener("change", (e) => filtrar({ oferta: e.target.checked }));
$("#f-orden").addEventListener("change", (e) => filtrar({ ordering: e.target.value }));
$("#limpiar").addEventListener("click", () => {
  $$(".filtros input").forEach((i) => (i.type === "checkbox" ? (i.checked = false) : (i.value = "")));
  $$("#f-marcas button, .cat").forEach((x) => x.classList.remove("activo"));
  $$("#f-categorias button").forEach((x, n) => x.classList.toggle("activo", n === 0));
  $("#buscar").value = "";
  filtrar({ search: "", categoria: "", marca: "", precio_min: "", precio_max: "", disponible: false, oferta: false });
});
$("#form-buscar").addEventListener("submit", (ev) => { ev.preventDefault(); mostrar("tienda"); filtrar({ search: $("#buscar").value.trim() }); $("#catalogo").scrollIntoView({ behavior: "smooth" }); });
$("#paginacion").addEventListener("click", (ev) => {
  const b = ev.target.closest("button[data-page]"); if (!b || b.disabled) return;
  st.f.page = Number(b.dataset.page); cargarProductos(); $("#catalogo").scrollIntoView({ behavior: "smooth" });
});
document.addEventListener("click", (ev) => {
  const add = ev.target.closest("[data-agregar]");
  if (add) { agregar(Number(add.dataset.agregar)); return; }
  const det = ev.target.closest(".card__img, .card__nombre, .tarjeta-precio");
  if (det) abrirProducto(det.dataset.url);
});
$("#btn-carrito").addEventListener("click", () => abrirDrawer(true));
$("#cerrar-drawer").addEventListener("click", () => abrirDrawer(false));
$("#velo").addEventListener("click", () => abrirDrawer(false));
$("#modal-producto").addEventListener("click", (ev) => { if (ev.target.id === "modal-producto") ev.target.close(); });

/* ---------------------------- inicio ---------------------------- */
(async function iniciar() {
  pintarCuenta();
  await cargarCategorias().catch((e) => toast(e.message, true));
  cargarMarcas().catch(() => { });
  cargarHero();
  cargarProductos();
  cargarCarrito();
  mostrar((location.hash || "#tienda").slice(1) === "catalogo" ? "tienda" : (location.hash || "#tienda").slice(1));
})();
