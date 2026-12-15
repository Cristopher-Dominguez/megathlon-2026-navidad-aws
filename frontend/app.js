const API_BASE_URL =
  "https://mmdgyjhubyrbhhpp47w2omcqnm0ezsay.lambda-url.us-east-1.on.aws";

let todosLosRegistros = [];
let registrosFiltrados = [];
let paginaActual = 1;
let modoEdicion = false;
const POR_PAGINA = 15;

(function crearNieve() {
  const cont = document.getElementById("snowContainer");
  const simbolos = ["*", "+", "."];
  for (let i = 0; i < 26; i++) {
    const span = document.createElement("span");
    span.className = "snowflake";
    span.textContent = simbolos[i % simbolos.length];
    span.style.left = Math.random() * 100 + "vw";
    span.style.fontSize = 10 + Math.random() * 12 + "px";
    span.style.animationDuration = 7 + Math.random() * 10 + "s";
    span.style.animationDelay = -Math.random() * 10 + "s";
    cont.appendChild(span);
  }
})();

function mostrarToast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.style.display = "block";
  setTimeout(() => {
    t.style.display = "none";
  }, 4500);
}

async function cargarDatos() {
  if (API_BASE_URL.includes("PEGA_AQUI")) {
    mostrarToast("Configura API_BASE_URL en app.js con tu URL de Lambda.");
    return;
  }
  try {
    const res = await fetch(`${API_BASE_URL}/registros`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Error consultando Lambda");

    todosLosRegistros = data.registros || [];
    actualizarKPIs(data);
    actualizarPanelForense(data);
    poblarFiltroPaises(todosLosRegistros);
    aplicarFiltros();
  } catch (err) {
    mostrarToast("Error de conexión: " + err.message);
  }
}

function actualizarKPIs(data) {
  const badge = document.getElementById("integrityBadge");
  const title = document.getElementById("integrityTitle");
  const hashEl = document.getElementById("integrityHash");

  if (data.integridad_ok) {
    badge.className = "integrity-badge integrity-ok";
    title.textContent = data.escudo_activo
      ? "INTEGRIDAD VERIFICADA (100%) · ESCUDO ACTIVO"
      : "INTEGRIDAD VERIFICADA (100%)";
  } else {
    badge.className = "integrity-badge integrity-alert";
    title.textContent = "ALERTA: INTEGRIDAD COMPROMETIDA";
  }
  hashEl.textContent = `SHA-256: ${data.hash_actual.slice(0, 24)}...`;

  document.getElementById("kpiTotal").textContent =
    data.total_actual.toLocaleString();
  const totalEsperado = data.total_esperado || 1000;
  document.getElementById("kpiTotalSub").textContent =
    `Esperadas: ${totalEsperado.toLocaleString()} registros`;

  const est = data.estadisticas_estado || {};
  const listos =
    (est["Listo para envio"] || 0) +
    (est["Enviado"] || 0) +
    (est["Entregado"] || 0);
  const pendientes = (est["En preparacion"] || 0) + (est["Pendiente"] || 0);

  document.getElementById("kpiListos").textContent = listos.toLocaleString();
  document.getElementById("kpiPendientes").textContent =
    pendientes.toLocaleString();

  const totalComp =
    (data.modificados_count || 0) + (data.eliminados_count || 0);
  document.getElementById("kpiSaboteados").textContent = totalComp;
  document.getElementById("kpiSaboteadosDetalle").textContent =
    `${data.modificados_count || 0} alterados · ${data.eliminados_count || 0} eliminados`;
}

function actualizarPanelForense(data) {
  const diffBox = document.getElementById("diffList");
  const auditBox = document.getElementById("auditList");
  const totalEsperado = (data.total_esperado || 1000).toLocaleString();

  if (data.integridad_ok) {
    diffBox.innerHTML = `<div class="log-item ok">Sin anomalías: los ${totalEsperado} registros coinciden exactamente con la firma SHA-256 esperada.</div>`;
  } else {
    let html = "";
    (data.modificados || []).forEach((m) => {
      html += `<div class="log-item danger"><b>${m.id_solicitud}</b> (${m.nombre}): Regalo <s>${m.regalo_original}</s> → <b>${m.regalo_actual}</b></div>`;
    });
    (data.eliminados || []).forEach((e) => {
      html += `<div class="log-item danger"><b>${e.id_solicitud}</b> (${e.nombre} ${e.apellido}): Registro eliminado (${e.regalo})</div>`;
    });
    diffBox.innerHTML =
      html || `<div class="log-item danger">Hash distinto al esperado.</div>`;
  }

  const logs = data.auditoria || [];
  if (logs.length === 0) {
    auditBox.innerHTML = `<div class="log-item">Sin alertas registradas aún en AuditoriaGrinch.</div>`;
  } else {
    auditBox.innerHTML = logs
      .map((l) => {
        const cls = l.tipo_evento === "BLOQUEADO" ? "ok" : "danger";
        return `<div class="log-item ${cls}"><b>[${l.timestamp}]</b> ${l.detalle}</div>`;
      })
      .join("");
  }
}

function poblarFiltroPaises(registros) {
  const sel = document.getElementById("paisFilter");
  const actual = sel.value;
  const paises = [...new Set(registros.map((r) => r.pais))].sort();
  sel.innerHTML =
    `<option value="">Todos los países (${paises.length})</option>` +
    paises.map((p) => `<option value="${p}">${p}</option>`).join("");
  sel.value = actual;
}

function aplicarFiltros() {
  const q = document.getElementById("searchInput").value.toLowerCase().trim();
  const pais = document.getElementById("paisFilter").value;
  const estado = document.getElementById("estadoFilter").value;

  registrosFiltrados = todosLosRegistros.filter((r) => {
    const matchTexto =
      !q ||
      r.id_solicitud.toLowerCase().includes(q) ||
      `${r.nombre} ${r.apellido}`.toLowerCase().includes(q) ||
      r.ciudad.toLowerCase().includes(q) ||
      r.regalo.toLowerCase().includes(q);
    const matchPais = !pais || r.pais === pais;
    const matchEstado = !estado || r.estado_entrega === estado;
    return matchTexto && matchPais && matchEstado;
  });

  registrosFiltrados.sort((a, b) => {
    const aSab =
      a.estado_entrega === "Saboteado" || a.regalo === "Carbón" ? 0 : 1;
    const bSab =
      b.estado_entrega === "Saboteado" || b.regalo === "Carbón" ? 0 : 1;
    if (aSab !== bSab) return aSab - bSab;
    return a.id_solicitud.localeCompare(b.id_solicitud);
  });

  paginaActual = 1;
  renderTabla();
}

function getPillClass(estado) {
  if (estado === "Entregado") return "pill-entregado";
  if (estado === "Enviado") return "pill-enviado";
  if (estado === "Listo para envio") return "pill-listo";
  if (estado === "En preparacion") return "pill-prep";
  if (estado === "Saboteado") return "pill-saboteado";
  return "pill-pendiente";
}

function renderTabla() {
  const tbody = document.getElementById("tablaBody");
  const total = registrosFiltrados.length;
  const totalPaginas = Math.max(1, Math.ceil(total / POR_PAGINA));
  if (paginaActual > totalPaginas) paginaActual = totalPaginas;

  const inicio = (paginaActual - 1) * POR_PAGINA;
  const slice = registrosFiltrados.slice(inicio, inicio + POR_PAGINA);

  if (slice.length === 0) {
    tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; padding:20px;">No hay solicitudes que coincidan con el filtro.</td></tr>`;
  } else {
    tbody.innerHTML = slice
      .map((r) => {
        const saboteado =
          r.estado_entrega === "Saboteado" || r.regalo === "Carbón";
        return `
        <tr class="${saboteado ? "row-sabotaged" : ""}">
          <td><b>${r.id_solicitud}</b></td>
          <td>${r.nombre} ${r.apellido}</td>
          <td>${r.edad} años</td>
          <td>${r.pais} · ${r.ciudad}</td>
          <td>${r.regalo}</td>
          <td>${r.cantidad}</td>
          <td>${r.fecha_solicitud}</td>
          <td><span class="pill ${getPillClass(r.estado_entrega)}">${r.estado_entrega}</span></td>
          <td>
            <button class="btn-secondary" style="padding:5px 10px; font-size:0.8rem;" onclick="abrirModalEditar('${r.id_solicitud}')">Editar</button>
          </td>
        </tr>
      `;
      })
      .join("");
  }

  document.getElementById("pageInfo").textContent =
    `Mostrando ${slice.length} de ${total} registros (Página ${paginaActual} de ${totalPaginas})`;
}

function cambiarPagina(delta) {
  const totalPaginas = Math.max(
    1,
    Math.ceil(registrosFiltrados.length / POR_PAGINA),
  );
  paginaActual = Math.min(totalPaginas, Math.max(1, paginaActual + delta));
  renderTabla();
}

async function simularGrinch() {
  const btn = document.getElementById("btnSimular");
  btn.disabled = true;
  btn.textContent = "Ejecutando ataque...";
  try {
    const res = await fetch(`${API_BASE_URL}/simular-grinch`, {
      method: "POST",
    });
    const data = await res.json();
    if (!res.ok && res.status !== 403) {
      throw new Error(data.error || "Error ejecutando simulación");
    }
    mostrarToast(data.mensaje);
    await cargarDatos();
    setTimeout(cargarDatos, 2500);
  } catch (err) {
    mostrarToast("Error: " + err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Simular Ataque del Grinch";
  }
}

async function restaurarOperacion() {
  const btn = document.getElementById("btnRestaurar");
  btn.disabled = true;
  btn.textContent = "Restaurando desde S3...";
  try {
    const res = await fetch(`${API_BASE_URL}/recuperar`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Error restaurando datos");
    mostrarToast(`${data.mensaje} (${data.tiempo_ms} ms)`);
    await cargarDatos();
  } catch (err) {
    mostrarToast("Error: " + err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Restaurar Operación Navideña";
  }
}

async function reiniciarDemo() {
  const btn = document.getElementById("btnResetDemo");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Reiniciando...";
  }
  try {
    const res = await fetch(`${API_BASE_URL}/reset-demo`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Error reiniciando escenario");
    mostrarToast(data.mensaje);
    await cargarDatos();
  } catch (err) {
    mostrarToast("Error: " + err.message);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Reiniciar Escenario (Demo)";
    }
  }
}

function obtenerSiguienteIdDisponible() {
  const maxNum = todosLosRegistros.reduce((max, r) => {
    const match = String(r.id_solicitud || "").match(/^NAV-(\d+)$/i);
    return match ? Math.max(max, parseInt(match[1], 10)) : max;
  }, 1000);
  return `NAV-${String(maxNum + 1).padStart(4, "0")}`;
}

function abrirModalNuevo() {
  modoEdicion = false;
  document.getElementById("modalTitle").textContent =
    "Nueva Solicitud Navideña";
  document.getElementById("btnEliminarModal").style.display = "none";
  document.getElementById("f_id").disabled = false;
  document.getElementById("f_id").value = obtenerSiguienteIdDisponible();
  document.getElementById("f_fecha").value = new Date()
    .toISOString()
    .slice(0, 10);
  document.getElementById("f_nombre").value = "";
  document.getElementById("f_apellido").value = "";
  document.getElementById("f_edad").value = 7;
  document.getElementById("f_cantidad").value = 1;
  document.getElementById("f_pais").value = "Ecuador";
  document.getElementById("f_ciudad").value = "Guayaquil";
  document.getElementById("f_regalo").value = "Bicicleta";
  document.getElementById("f_estado").value = "Pendiente";
  document.getElementById("modalBackdrop").style.display = "flex";
}

function abrirModalEditar(id) {
  const reg = todosLosRegistros.find((item) => item.id_solicitud === id);
  if (!reg) return;
  modoEdicion = true;
  document.getElementById("modalTitle").textContent =
    `Editar ${reg.id_solicitud}`;
  document.getElementById("btnEliminarModal").style.display = "inline-flex";
  document.getElementById("f_id").value = reg.id_solicitud;
  document.getElementById("f_id").disabled = true;
  document.getElementById("f_fecha").value = reg.fecha_solicitud;
  document.getElementById("f_nombre").value = reg.nombre;
  document.getElementById("f_apellido").value = reg.apellido;
  document.getElementById("f_edad").value = reg.edad;
  document.getElementById("f_cantidad").value = reg.cantidad;
  document.getElementById("f_pais").value = reg.pais;
  document.getElementById("f_ciudad").value = reg.ciudad;
  document.getElementById("f_regalo").value = reg.regalo;
  document.getElementById("f_estado").value =
    reg.estado_entrega === "Saboteado" ? "Pendiente" : reg.estado_entrega;
  document.getElementById("modalBackdrop").style.display = "flex";
}

function cerrarModal() {
  document.getElementById("modalBackdrop").style.display = "none";
}

async function guardarRegistro() {
  const payload = {
    es_nueva: !modoEdicion,
    id_solicitud: document.getElementById("f_id").value.trim(),
    fecha_solicitud: document.getElementById("f_fecha").value,
    nombre: document.getElementById("f_nombre").value.trim(),
    apellido: document.getElementById("f_apellido").value.trim(),
    edad: Number(document.getElementById("f_edad").value),
    cantidad: Number(document.getElementById("f_cantidad").value),
    pais: document.getElementById("f_pais").value.trim(),
    ciudad: document.getElementById("f_ciudad").value.trim(),
    regalo: document.getElementById("f_regalo").value.trim(),
    estado_entrega: document.getElementById("f_estado").value,
  };

  if (
    !payload.id_solicitud ||
    !payload.nombre ||
    !payload.apellido ||
    !payload.regalo
  ) {
    mostrarToast("Completa ID, nombre, apellido y regalo antes de guardar.");
    return;
  }

  const btnGuardar = document.getElementById("btnGuardarModal");
  btnGuardar.disabled = true;
  try {
    const res = await fetch(`${API_BASE_URL}/registros`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Error guardando");
    cerrarModal();
    mostrarToast(data.mensaje);
    await cargarDatos();
  } catch (err) {
    mostrarToast("Error: " + err.message);
  } finally {
    btnGuardar.disabled = false;
  }
}

async function eliminarRegistroActual() {
  const id = document.getElementById("f_id").value.trim();
  if (!id) return;

  const confirmado = window.confirm(
    `¿Seguro que deseas eliminar la solicitud ${id} de la tabla?`,
  );
  if (!confirmado) return;

  const btnEliminar = document.getElementById("btnEliminarModal");
  btnEliminar.disabled = true;
  btnEliminar.textContent = "Eliminando...";

  try {
    const res = await fetch(`${API_BASE_URL}/registros`, {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id_solicitud: id }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Error eliminando el registro");
    cerrarModal();
    mostrarToast(data.mensaje);
    await cargarDatos();
    setTimeout(cargarDatos, 2000);
  } catch (err) {
    mostrarToast("Error: " + err.message);
  } finally {
    btnEliminar.disabled = false;
    btnEliminar.textContent = "Eliminar Solicitud";
  }
}

cargarDatos();
