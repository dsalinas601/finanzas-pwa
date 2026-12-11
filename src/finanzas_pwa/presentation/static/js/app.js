/* Aplicación PWA móvil vanilla JS para finanzas_pwa (sin CDNs ni toolchain Node). */
(function () {
  "use strict";

  const PALETA_GRAFICOS = [
    "#0f766e",
    "#0284c7",
    "#d97706",
    "#7c3aed",
    "#db2777",
    "#059669",
    "#ea580c",
    "#4f46e5",
    "#0891b2",
    "#64748b",
  ];

  const formatoNumeroCo = new Intl.NumberFormat("es-CO", {
    maximumFractionDigits: 0,
  });

  const estado = {
    usuario: null,
    catalogos: null,
    etiquetas: [],
    plantillas: [],
    gastos: [],
    presupuestos: [],
    filtroEstadoPresupuestos: "vigentes",
    tabActiva: "registrar",
    rangoRapido: "mes_actual",
    busquedaMovimientos: "",
    filtroCompartido: {
      desde: "",
      hasta: "",
      categoria: "",
      etiqueta: "",
      beneficiario: "",
      pagado_por: "",
      metodo_pago: "",
      es_hormiga: "",
      es_fijo: "",
    },
    formGasto: {
      categoria: "",
      beneficiario: "",
      pagado_por: "Compartido",
      metodo_pago: "Efectivo",
      etiquetas: new Set(),
    },
    charts: {
      categorias: null,
      etiquetas: null,
      ritmo: null,
      mensual: null,
      fijoVariable: null,
      diaSemana: null,
    },
    confirmarAccion: null,
  };

  function $(id) {
    return document.getElementById(id);
  }

  function formatearCop(valor) {
    const numero = Number.isFinite(Number(valor)) ? Math.round(Number(valor)) : 0;
    return `$ ${formatoNumeroCo.format(numero)}`;
  }

  function fechaLocalHoyIso() {
    const ahora = new Date();
    const anio = ahora.getFullYear();
    const mes = String(ahora.getMonth() + 1).padStart(2, "0");
    const dia = String(ahora.getDate()).padStart(2, "0");
    return `${anio}-${mes}-${dia}`;
  }

  function formatearFechaIsoLocal(fecha) {
    const anio = fecha.getFullYear();
    const mes = String(fecha.getMonth() + 1).padStart(2, "0");
    const dia = String(fecha.getDate()).padStart(2, "0");
    return `${anio}-${mes}-${dia}`;
  }

  function calcularRangoFechasRapido(rango, fechaReferencia = new Date()) {
    const anio = fechaReferencia.getFullYear();
    const mes = fechaReferencia.getMonth() + 1;
    if (rango === "mes_actual") {
      const ultimoDia = new Date(anio, mes, 0).getDate();
      return {
        desde: `${anio}-${String(mes).padStart(2, "0")}-01`,
        hasta: `${anio}-${String(mes).padStart(2, "0")}-${String(ultimoDia).padStart(2, "0")}`,
      };
    }
    if (rango === "mes_anterior") {
      const prevAnio = mes === 1 ? anio - 1 : anio;
      const prevMes = mes === 1 ? 12 : mes - 1;
      const ultimoDia = new Date(prevAnio, prevMes, 0).getDate();
      return {
        desde: `${prevAnio}-${String(prevMes).padStart(2, "0")}-01`,
        hasta: `${prevAnio}-${String(prevMes).padStart(2, "0")}-${String(ultimoDia).padStart(2, "0")}`,
      };
    }
    if (rango === "ultimos_30_dias") {
      const inicio = new Date(anio, fechaReferencia.getMonth(), fechaReferencia.getDate() - 29);
      return {
        desde: formatearFechaIsoLocal(inicio),
        hasta: formatearFechaIsoLocal(fechaReferencia),
      };
    }
    return {
      desde: estado.filtroCompartido.desde || "",
      hasta: estado.filtroCompartido.hasta || "",
    };
  }

  function formatearFechaLegible(fechaIso) {
    const partes = String(fechaIso || "").split("-");
    if (partes.length !== 3) return String(fechaIso || "");
    const anio = Number.parseInt(partes[0], 10);
    const mes = Number.parseInt(partes[1], 10) - 1;
    const dia = Number.parseInt(partes[2], 10);
    const fecha = new Date(anio, mes, dia);
    if (Number.isNaN(fecha.getTime())) return String(fechaIso || "");
    return new Intl.DateTimeFormat("es-CO", {
      weekday: "short",
      day: "numeric",
      month: "short",
      year: "numeric",
    }).format(fecha);
  }

  function normalizarTextoBusqueda(texto) {
    return String(texto || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .trim();
  }

  function filtrarMovimientosPorTexto(gastos, termino) {
    const consulta = normalizarTextoBusqueda(termino);
    if (!consulta) return gastos;
    return gastos.filter((gasto) => {
      const desc = normalizarTextoBusqueda(gasto.descripcion);
      const notas = normalizarTextoBusqueda(gasto.notas || "");
      return desc.includes(consulta) || notas.includes(consulta);
    });
  }

  function parsearEnteroCop(texto) {
    const digitos = String(texto || "").replace(/[^\d]/g, "");
    if (!digitos) {
      return null;
    }
    return Number.parseInt(digitos, 10);
  }

  function mostrarToast(mensaje, esError = false, duracionMs = 3400) {
    const contenedor = $("toast-container");
    const item = document.createElement("div");
    item.className = esError ? "toast toast-error" : "toast";
    item.textContent = mensaje;
    contenedor.appendChild(item);
    window.setTimeout(() => {
      item.remove();
    }, duracionMs);
  }

  function mostrarErrorInline(idElemento, mensaje) {
    const el = $(idElemento);
    if (!el) return;
    if (!mensaje) {
      el.textContent = "";
      el.classList.add("hidden");
      return;
    }
    el.textContent = mensaje;
    el.classList.remove("hidden");
  }

  async function apiFetch(ruta, opciones = {}) {
    const config = {
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        ...(opciones.body ? { "Content-Type": "application/json" } : {}),
        ...(opciones.headers || {}),
      },
      ...opciones,
    };

    const resp = await fetch(ruta, config);
    if (resp.status === 204) {
      return null;
    }

    let cuerpo = null;
    const contentType = resp.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      cuerpo = await resp.json();
    }

    if (!resp.ok) {
      if (resp.status === 401 && ruta !== "/api/auth/login" && ruta !== "/api/auth/me") {
        mostrarVistaLogin();
      }
      const detalle =
        cuerpo && typeof cuerpo.detalle === "string"
          ? cuerpo.detalle
          : "No fue posible completar la solicitud.";
      const error = new Error(detalle);
      error.status = resp.status;
      error.codigo = cuerpo ? cuerpo.error : "error_http";
      error.campo = cuerpo ? cuerpo.campo : null;
      throw error;
    }
    return cuerpo;
  }

  /* ======================== Navegación y sesión ======================== */

  function mostrarVistaLogin() {
    estado.usuario = null;
    $("app-shell").classList.add("hidden");
    $("vista-login").classList.remove("hidden");
    $("login-password").value = "";
    $("login-username").focus();
  }

  function mostrarAppPrincipal(usuario) {
    estado.usuario = usuario;
    $("usuario-activo-label").textContent = `Sesión: ${usuario.nombre_visible}`;
    $("vista-login").classList.add("hidden");
    $("app-shell").classList.remove("hidden");
  }

  function cambiarTab(nombreTab) {
    estado.tabActiva = nombreTab;
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("hidden", panel.id !== `tab-${nombreTab}`);
    });
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.classList.toggle("nav-item-active", btn.dataset.tab === nombreTab);
    });
    const btnAjustesTopbar = $("btn-ajustes-topbar");
    if (btnAjustesTopbar) {
      btnAjustesTopbar.classList.toggle("nav-item-topbar-active", nombreTab === "ajustes");
    }

    if (nombreTab === "movimientos") {
      actualizarUIRangoRapido();
      aplicarFiltroCompartidoAControles();
      cargarMovimientos().catch((err) => mostrarToast(err.message, true));
    } else if (nombreTab === "presupuestos") {
      cargarPresupuestos().catch((err) => mostrarToast(err.message, true));
    } else if (nombreTab === "resumen" || nombreTab === "tendencias") {
      actualizarUIRangoRapido();
      aplicarFiltroCompartidoAControles();
      cargarAnalitica().catch((err) => mostrarToast(err.message, true));
    } else if (nombreTab === "ajustes") {
      renderGestionEtiquetas();
      renderGestionPlantillas();
    }
  }

  /* ======================== Modal de confirmación ======================== */

  function abrirModalConfirmacion(mensaje, onConfirmar) {
    estado.confirmarAccion = onConfirmar;
    $("modal-mensaje").textContent = mensaje;
    $("modal-confirmar").classList.remove("hidden");
  }

  function cerrarModalConfirmacion() {
    estado.confirmarAccion = null;
    $("modal-confirmar").classList.add("hidden");
  }

  /* ======================== Carga inicial de datos ======================== */

  async function cargarDatosBase() {
    const [catalogos, etiquetas, plantillas] = await Promise.all([
      apiFetch("/api/catalogos"),
      apiFetch("/api/etiquetas"),
      apiFetch("/api/plantillas"),
    ]);
    estado.catalogos = catalogos;
    estado.etiquetas = etiquetas;
    estado.plantillas = plantillas;

    if (!estado.filtroCompartido.desde && !estado.filtroCompartido.hasta && estado.rangoRapido !== "manual") {
      const rangoInicial = calcularRangoFechasRapido(estado.rangoRapido);
      estado.filtroCompartido.desde = rangoInicial.desde;
      estado.filtroCompartido.hasta = rangoInicial.hasta;
    }

    poblarSelectsCatalogos();
    actualizarUIRangoRapido();
    aplicarDefaultsFormularioGasto();
    renderChipsFormularioGasto();
    renderPlantillasRapidas();
    renderGestionEtiquetas();
    renderGestionPlantillas();
  }

  function poblarSelect(id, valores, etiquetaTodos = null) {
    const select = $(id);
    if (!select) return;
    const valorPrevio = select.value;
    select.innerHTML = "";
    if (etiquetaTodos !== null) {
      const optTodos = document.createElement("option");
      optTodos.value = "";
      optTodos.textContent = etiquetaTodos;
      select.appendChild(optTodos);
    }
    valores.forEach((item) => {
      const opt = document.createElement("option");
      if (typeof item === "string") {
        opt.value = item;
        opt.textContent = item;
      } else {
        opt.value = item.value;
        opt.textContent = item.label;
      }
      select.appendChild(opt);
    });
    if (valorPrevio && Array.from(select.options).some((o) => o.value === valorPrevio)) {
      select.value = valorPrevio;
    }
  }

  function poblarSelectsCatalogos() {
    if (!estado.catalogos) return;
    const { categorias, beneficiarios, pagadores, metodos_pago } = estado.catalogos;
    const opcionesEtiquetas = estado.etiquetas.map((e) => ({
      value: e.slug,
      label: `${e.nombre_visible} (${e.slug})`,
    }));

    poblarSelect("mov-categoria", categorias, "Todas");
    poblarSelect("mov-etiqueta", opcionesEtiquetas, "Todas");
    poblarSelect("mov-beneficiario", beneficiarios, "Todos");
    poblarSelect("mov-pagador", pagadores, "Todos");
    poblarSelect("mov-metodo", metodos_pago, "Todos");

    poblarSelect("ana-categoria", categorias, "Todas");
    poblarSelect("ana-etiqueta", opcionesEtiquetas, "Todas");
    poblarSelect("ana-beneficiario", beneficiarios, "Todos");
    poblarSelect("ana-pagador", pagadores, "Todos");
    poblarSelect("ana-metodo", metodos_pago, "Todos");

    poblarSelect("plantilla-categoria", categorias);
    poblarSelect("plantilla-beneficiario", beneficiarios);
    poblarSelect("plantilla-metodo", metodos_pago);
    poblarSelect("presupuesto-etiqueta", opcionesEtiquetas);

    aplicarFiltroCompartidoAControles();
  }

  const MAPA_CONTROLES_FILTRO = [
    ["desde", "mov-desde", "ana-desde"],
    ["hasta", "mov-hasta", "ana-hasta"],
    ["categoria", "mov-categoria", "ana-categoria"],
    ["etiqueta", "mov-etiqueta", "ana-etiqueta"],
    ["beneficiario", "mov-beneficiario", "ana-beneficiario"],
    ["pagado_por", "mov-pagador", "ana-pagador"],
    ["metodo_pago", "mov-metodo", "ana-metodo"],
    ["es_hormiga", "mov-hormiga", "ana-hormiga"],
    ["es_fijo", "mov-fijo", "ana-fijo"],
  ];

  function resolverNombreEtiqueta(slug) {
    const encontrada = estado.etiquetas.find((e) => e.slug === slug);
    return encontrada && encontrada.nombre_visible ? encontrada.nombre_visible : slug;
  }

  function actualizarUIRangoRapido() {
    document.querySelectorAll("#chips-rango-rapido .chip, #mov-chips-rango-rapido .chip").forEach((b) => {
      b.classList.toggle("chip-active", b.dataset.rango === estado.rangoRapido);
    });
    const esManual = estado.rangoRapido === "manual";
    $("grupo-rango-manual").classList.toggle("hidden", !esManual);
    const movManual = $("mov-grupo-rango-manual");
    if (movManual) {
      movManual.classList.toggle("hidden", !esManual);
    }
  }

  function seleccionarRangoRapido(rango, origen) {
    estado.rangoRapido = rango;
    if (rango !== "manual") {
      const rangoFechas = calcularRangoFechasRapido(rango);
      estado.filtroCompartido.desde = rangoFechas.desde;
      estado.filtroCompartido.hasta = rangoFechas.hasta;
      aplicarFiltroCompartidoAControles();
    }
    actualizarUIRangoRapido();
    if (rango !== "manual") {
      if (origen === "movimientos") {
        cargarMovimientos().catch((err) => mostrarToast(err.message, true));
      } else if (origen === "resumen") {
        cargarAnalitica().catch((err) => mostrarToast(err.message, true));
      }
    }
  }

  function aplicarFiltroCompartidoAControles() {
    MAPA_CONTROLES_FILTRO.forEach(([clave, idMov, idAna]) => {
      const valor = estado.filtroCompartido[clave] || "";
      [$(idMov), $(idAna)].forEach((el) => {
        if (!el) return;
        if (
          el.tagName === "SELECT" &&
          valor &&
          !Array.from(el.options).some((opt) => opt.value === valor)
        ) {
          el.value = "";
        } else {
          el.value = valor;
        }
      });
    });
  }

  function sincronizarFiltrosDesdeVista(origen, incluirFechas = true) {
    MAPA_CONTROLES_FILTRO.forEach(([clave, idMov, idAna]) => {
      const esFecha = clave === "desde" || clave === "hasta";
      if (esFecha && !incluirFechas) {
        return;
      }
      const el = $(origen === "movimientos" ? idMov : idAna);
      if (el) {
        estado.filtroCompartido[clave] = el.value || "";
      }
    });
    if (incluirFechas) {
      if (estado.filtroCompartido.desde || estado.filtroCompartido.hasta) {
        estado.rangoRapido = "manual";
        actualizarUIRangoRapido();
      }
    }
    aplicarFiltroCompartidoAControles();
  }

  /* ======================== Formulario de gastos ======================== */

  function aplicarDefaultsFormularioGasto() {
    if (!estado.catalogos) return;
    const { categorias, beneficiarios, defaults } = estado.catalogos;
    $("gasto-edit-id").value = "";
    $("titulo-registrar").textContent = "Registrar gasto";
    $("subtitulo-edicion").classList.add("hidden");
    $("btn-cancelar-edicion").classList.add("hidden");
    $("btn-guardar-gasto").textContent = "Guardar gasto";

    $("gasto-fecha").value = fechaLocalHoyIso();
    $("gasto-monto").value = "";
    $("gasto-monto-preview").textContent = formatearCop(0);
    $("gasto-descripcion").value = "";
    $("gasto-notas").value = "";
    $("gasto-es-hormiga").checked = Boolean(defaults.es_hormiga);
    $("gasto-es-fijo").checked = Boolean(defaults.es_fijo);
    mostrarErrorInline("gasto-form-error", "");

    estado.formGasto.categoria = categorias[0] || "";
    estado.formGasto.beneficiario = beneficiarios[0] || "";
    estado.formGasto.pagado_por = defaults.pagado_por || "Compartido";
    estado.formGasto.metodo_pago = defaults.metodo_pago || "Efectivo";
    estado.formGasto.etiquetas = new Set();
  }

  function renderGrupoChipsUnico(contenedorId, opciones, valorActual, onSeleccionar) {
    const contenedor = $(contenedorId);
    contenedor.innerHTML = "";
    opciones.forEach((opcion) => {
      const btn = document.createElement("button");
      btn.type = "button";
      const activo = opcion === valorActual;
      btn.className = activo ? "chip chip-active" : "chip";
      btn.setAttribute("aria-pressed", String(activo));
      btn.textContent = opcion;
      btn.addEventListener("click", () => {
        onSeleccionar(opcion);
        renderGrupoChipsUnico(contenedorId, opciones, opcion, onSeleccionar);
      });
      contenedor.appendChild(btn);
    });
  }

  function renderChipsEtiquetasFormulario() {
    const contenedor = $("chips-etiquetas");
    contenedor.innerHTML = "";
    estado.etiquetas.forEach((et) => {
      const activa = estado.formGasto.etiquetas.has(et.slug);
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = activa ? "chip chip-active" : "chip";
      btn.setAttribute("aria-pressed", String(activa));

      const dot = document.createElement("span");
      dot.className = "chip-dot";
      dot.style.backgroundColor = activa ? "#ffffff" : et.color;
      btn.appendChild(dot);

      const texto = document.createElement("span");
      texto.textContent = et.nombre_visible;
      btn.appendChild(texto);

      btn.addEventListener("click", () => {
        if (estado.formGasto.etiquetas.has(et.slug)) {
          estado.formGasto.etiquetas.delete(et.slug);
        } else {
          if (estado.formGasto.etiquetas.size >= 10) {
            mostrarToast("Máximo 10 etiquetas por gasto.", true);
            return;
          }
          estado.formGasto.etiquetas.add(et.slug);
        }
        renderChipsEtiquetasFormulario();
      });
      contenedor.appendChild(btn);
    });
  }

  function renderChipsFormularioGasto() {
    if (!estado.catalogos) return;
    renderGrupoChipsUnico(
      "chips-categoria",
      estado.catalogos.categorias,
      estado.formGasto.categoria,
      (valor) => {
        estado.formGasto.categoria = valor;
      }
    );
    renderGrupoChipsUnico(
      "chips-beneficiario",
      estado.catalogos.beneficiarios,
      estado.formGasto.beneficiario,
      (valor) => {
        estado.formGasto.beneficiario = valor;
      }
    );
    renderGrupoChipsUnico(
      "chips-pagador",
      estado.catalogos.pagadores,
      estado.formGasto.pagado_por,
      (valor) => {
        estado.formGasto.pagado_por = valor;
      }
    );
    renderGrupoChipsUnico(
      "chips-metodo",
      estado.catalogos.metodos_pago,
      estado.formGasto.metodo_pago,
      (valor) => {
        estado.formGasto.metodo_pago = valor;
      }
    );
    renderChipsEtiquetasFormulario();
  }

  function renderPlantillasRapidas() {
    const contenedor = $("lista-plantillas-rapidas");
    contenedor.innerHTML = "";
    if (!estado.plantillas.length) {
      const hint = document.createElement("span");
      hint.className = "empty-hint";
      hint.textContent = "Sin plantillas aún. Créalas en Ajustes.";
      contenedor.appendChild(hint);
      return;
    }

    estado.plantillas.forEach((pl) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip chip-template";
      const montoTexto = pl.monto_sugerido_cop
        ? ` · ${formatearCop(pl.monto_sugerido_cop)}`
        : "";
      btn.textContent = `${pl.nombre}${montoTexto}`;
      btn.addEventListener("click", () => {
        $("gasto-descripcion").value = pl.nombre;
        if (pl.monto_sugerido_cop) {
          $("gasto-monto").value = String(pl.monto_sugerido_cop);
          $("gasto-monto-preview").textContent = formatearCop(pl.monto_sugerido_cop);
        }
        estado.formGasto.categoria = pl.categoria;
        estado.formGasto.beneficiario = pl.beneficiario;
        estado.formGasto.metodo_pago = pl.metodo_pago;
        estado.formGasto.etiquetas = new Set(pl.etiquetas || []);
        $("gasto-es-hormiga").checked = Boolean(pl.es_hormiga);
        $("gasto-es-fijo").checked = Boolean(pl.es_fijo);
        renderChipsFormularioGasto();
        mostrarToast(`Plantilla "${pl.nombre}" aplicada.`);
      });
      contenedor.appendChild(btn);
    });
  }

  function iniciarEdicionGasto(gasto) {
    $("gasto-edit-id").value = String(gasto.id);
    $("titulo-registrar").textContent = "Editar gasto";
    $("subtitulo-edicion").textContent = `Editando movimiento #${gasto.id}`;
    $("subtitulo-edicion").classList.remove("hidden");
    $("btn-cancelar-edicion").classList.remove("hidden");
    $("btn-guardar-gasto").textContent = "Actualizar gasto";

    $("gasto-fecha").value = gasto.fecha;
    $("gasto-monto").value = String(gasto.monto_cop);
    $("gasto-monto-preview").textContent = formatearCop(gasto.monto_cop);
    $("gasto-descripcion").value = gasto.descripcion;
    $("gasto-notas").value = gasto.notas || "";
    $("gasto-es-hormiga").checked = Boolean(gasto.es_hormiga);
    $("gasto-es-fijo").checked = Boolean(gasto.es_fijo);

    estado.formGasto.categoria = gasto.categoria;
    estado.formGasto.beneficiario = gasto.beneficiario;
    estado.formGasto.pagado_por = gasto.pagado_por;
    estado.formGasto.metodo_pago = gasto.metodo_pago;
    estado.formGasto.etiquetas = new Set(gasto.etiquetas || []);
    renderChipsFormularioGasto();
    mostrarErrorInline("gasto-form-error", "");
    cambiarTab("registrar");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function construirResumenImpactoPresupuestos(presupuestosAfectados) {
    if (!presupuestosAfectados || !presupuestosAfectados.length) {
      return { texto: "", hayExcedido: false };
    }
    let hayExcedido = false;
    const partes = presupuestosAfectados.map((p) => {
      const pct = Number(p.porcentaje_consumido || 0).toFixed(0);
      if (p.restante_cop < 0) {
        hayExcedido = true;
        return `${p.nombre}: excedido por ${formatearCop(Math.abs(p.restante_cop))} (${pct}%)`;
      }
      return `${p.nombre}: quedan ${formatearCop(p.restante_cop)} (${pct}%)`;
    });
    return {
      texto: partes.join(" · "),
      hayExcedido,
    };
  }

  async function consultarImpactoPresupuestosGasto(payload) {
    const etiquetasGasto = Array.isArray(payload.etiquetas) ? payload.etiquetas : [];
    if (!etiquetasGasto.length || !payload.fecha) {
      return [];
    }
    try {
      const qs = new URLSearchParams({
        estado: "todos",
        en_fecha: payload.fecha,
      }).toString();
      const todosEnFecha = await apiFetch(`/api/presupuestos?${qs}`);
      const setEtiquetas = new Set(etiquetasGasto);
      return (todosEnFecha || []).filter((p) => setEtiquetas.has(p.etiqueta));
    } catch (_err) {
      return [];
    }
  }

  async function manejarGuardarGasto(event) {
    event.preventDefault();
    mostrarErrorInline("gasto-form-error", "");

    const monto = parsearEnteroCop($("gasto-monto").value);
    if (monto === null || monto < 1 || monto > 100000000) {
      mostrarErrorInline(
        "gasto-form-error",
        "Ingresa un monto entero en COP entre $ 1 y $ 100.000.000."
      );
      return;
    }

    const notasRaw = $("gasto-notas").value.trim();
    const payload = {
      fecha: $("gasto-fecha").value,
      descripcion: $("gasto-descripcion").value.trim(),
      monto_cop: monto,
      categoria: estado.formGasto.categoria,
      etiquetas: Array.from(estado.formGasto.etiquetas),
      beneficiario: estado.formGasto.beneficiario,
      pagado_por: estado.formGasto.pagado_por,
      metodo_pago: estado.formGasto.metodo_pago,
      es_hormiga: $("gasto-es-hormiga").checked,
      es_fijo: $("gasto-es-fijo").checked,
      notas: notasRaw ? notasRaw : null,
    };

    const editId = $("gasto-edit-id").value;
    try {
      if (editId) {
        await apiFetch(`/api/gastos/${editId}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
      } else {
        await apiFetch("/api/gastos", {
          method: "POST",
          body: JSON.stringify(payload),
        });
      }
      const afectados = await consultarImpactoPresupuestosGasto(payload);
      const resumenImpacto = construirResumenImpactoPresupuestos(afectados);
      const prefijo = editId ? "Gasto actualizado." : "Gasto registrado.";
      if (resumenImpacto.texto) {
        mostrarToast(`${prefijo} ${resumenImpacto.texto}`, resumenImpacto.hayExcedido, 5200);
      } else {
        mostrarToast(
          editId ? "Gasto actualizado correctamente." : "Gasto registrado correctamente."
        );
      }
      await cargarDatosBase();
    } catch (err) {
      mostrarErrorInline("gasto-form-error", err.message);
    }
  }

  async function manejarAgregarEtiquetaEnGasto() {
    const input = $("input-nueva-etiqueta-gasto");
    const nombre = input.value.trim();
    if (!nombre) return;
    if (estado.formGasto.etiquetas.size >= 10) {
      mostrarToast("Máximo 10 etiquetas por gasto.", true);
      return;
    }

    try {
      const etiqueta = await apiFetch("/api/etiquetas", {
        method: "POST",
        body: JSON.stringify({ nombre_visible: nombre }),
      });
      if (!estado.etiquetas.some((e) => e.id === etiqueta.id)) {
        estado.etiquetas.push(etiqueta);
      }
      estado.formGasto.etiquetas.add(etiqueta.slug);
      input.value = "";
      poblarSelectsCatalogos();
      renderChipsEtiquetasFormulario();
      renderGestionEtiquetas();
    } catch (err) {
      mostrarToast(err.message, true);
    }
  }

  /* ======================== Movimientos ======================== */

  function construirQueryMovimientos() {
    const params = new URLSearchParams();
    let desde = $("mov-desde").value;
    let hasta = $("mov-hasta").value;
    if (estado.rangoRapido !== "manual") {
      const rango = calcularRangoFechasRapido(estado.rangoRapido);
      desde = rango.desde;
      hasta = rango.hasta;
      estado.filtroCompartido.desde = desde;
      estado.filtroCompartido.hasta = hasta;
      $("mov-desde").value = desde;
      $("mov-hasta").value = hasta;
    }

    const campos = [
      ["desde", desde],
      ["hasta", hasta],
      ["categoria", $("mov-categoria").value],
      ["etiqueta", $("mov-etiqueta").value],
      ["beneficiario", $("mov-beneficiario").value],
      ["pagado_por", $("mov-pagador").value],
      ["metodo_pago", $("mov-metodo").value],
      ["es_hormiga", $("mov-hormiga").value],
      ["es_fijo", $("mov-fijo").value],
    ];
    campos.forEach(([clave, valor]) => {
      if (valor) params.set(clave, valor);
    });
    const qs = params.toString();
    return qs ? `?${qs}` : "";
  }

  async function cargarMovimientos() {
    const gastos = await apiFetch(`/api/gastos${construirQueryMovimientos()}`);
    estado.gastos = gastos;
    renderListaMovimientos();
  }

  function renderFiltrosActivosMovimientos() {
    const barra = $("mov-filtros-activos");
    if (!barra) return;
    barra.innerHTML = "";

    const chips = [];
    const etiquetasPeriodo = {
      mes_anterior: "Periodo: Mes anterior",
      ultimos_30_dias: "Periodo: Últimos 30 días",
    };

    if (estado.rangoRapido === "manual") {
      const desde = estado.filtroCompartido.desde || "...";
      const hasta = estado.filtroCompartido.hasta || "...";
      if (estado.filtroCompartido.desde || estado.filtroCompartido.hasta) {
        chips.push({
          label: `Periodo: ${desde} a ${hasta}`,
          onRemove: () => seleccionarRangoRapido("mes_actual", "movimientos"),
        });
      }
    } else if (etiquetasPeriodo[estado.rangoRapido]) {
      chips.push({
        label: etiquetasPeriodo[estado.rangoRapido],
        onRemove: () => seleccionarRangoRapido("mes_actual", "movimientos"),
      });
    }

    const textoBuscar = ($("mov-buscar") ? $("mov-buscar").value : estado.busquedaMovimientos).trim();
    if (textoBuscar) {
      chips.push({
        label: `Buscar: "${textoBuscar}"`,
        onRemove: () => {
          estado.busquedaMovimientos = "";
          if ($("mov-buscar")) $("mov-buscar").value = "";
          renderListaMovimientos();
        },
      });
    }

    const definiciones = [
      ["categoria", "Categoría", (v) => v],
      ["etiqueta", "Etiqueta", (v) => resolverNombreEtiqueta(v)],
      ["beneficiario", "Beneficiario", (v) => v],
      ["pagado_por", "Pagador", (v) => v],
      ["metodo_pago", "Método", (v) => v],
      ["es_hormiga", "Hormiga", (v) => (v === "true" ? "Sí" : "No")],
      ["es_fijo", "Tipo", (v) => (v === "true" ? "Fijo" : "Variable")],
    ];
    definiciones.forEach(([clave, titulo, formatearValor]) => {
      const valor = estado.filtroCompartido[clave];
      if (!valor) return;
      chips.push({
        label: `${titulo}: ${formatearValor(valor)}`,
        onRemove: () => {
          estado.filtroCompartido[clave] = "";
          aplicarFiltroCompartidoAControles();
          cargarMovimientos().catch((err) => mostrarToast(err.message, true));
        },
      });
    });

    if (!chips.length) {
      barra.classList.add("hidden");
      return;
    }

    barra.classList.remove("hidden");
    chips.forEach((chip) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "active-filter-chip";
      btn.setAttribute("aria-label", `Quitar filtro ${chip.label}`);

      const texto = document.createElement("span");
      texto.textContent = chip.label;
      const cerrar = document.createElement("span");
      cerrar.className = "active-filter-chip-close";
      cerrar.setAttribute("aria-hidden", "true");
      cerrar.textContent = "×";

      btn.append(texto, cerrar);
      btn.addEventListener("click", chip.onRemove);
      barra.appendChild(btn);
    });
  }

  function renderListaMovimientos() {
    renderFiltrosActivosMovimientos();

    const contenedor = $("lista-movimientos");
    contenedor.innerHTML = "";
    const termino = $("mov-buscar") ? $("mov-buscar").value : estado.busquedaMovimientos;
    const gastosFiltrados = filtrarMovimientosPorTexto(estado.gastos, termino);
    const total = gastosFiltrados.reduce((acc, g) => acc + g.monto_cop, 0);
    $("movimientos-resumen-pill").textContent = `${gastosFiltrados.length} gastos · ${formatearCop(total)}`;

    if (!gastosFiltrados.length) {
      const vacio = document.createElement("div");
      vacio.className = "card empty-hint";
      vacio.textContent = estado.gastos.length
        ? "No hay movimientos que coincidan con la búsqueda."
        : "No hay movimientos con los filtros seleccionados.";
      contenedor.appendChild(vacio);
      return;
    }

    const coloresPorSlug = new Map(estado.etiquetas.map((e) => [e.slug, e.color]));
    const gruposPorFecha = new Map();
    gastosFiltrados.forEach((gasto) => {
      const claveFecha = gasto.fecha || "";
      if (!gruposPorFecha.has(claveFecha)) {
        gruposPorFecha.set(claveFecha, []);
      }
      gruposPorFecha.get(claveFecha).push(gasto);
    });

    const fechasOrdenadas = Array.from(gruposPorFecha.keys()).sort((a, b) => b.localeCompare(a));

    fechasOrdenadas.forEach((fechaIso) => {
      const items = gruposPorFecha.get(fechaIso) || [];
      const subtotalDia = items.reduce((acc, g) => acc + g.monto_cop, 0);

      const grupo = document.createElement("section");
      grupo.className = "day-group";
      grupo.dataset.fecha = fechaIso;

      const cabecera = document.createElement("header");
      cabecera.className = "day-group-header";

      const fechaWrap = document.createElement("div");
      const fechaLegible = document.createElement("span");
      fechaLegible.className = "day-group-date";
      fechaLegible.textContent = formatearFechaLegible(fechaIso);
      const fechaCodigo = document.createElement("span");
      fechaCodigo.className = "day-group-iso";
      fechaCodigo.textContent = fechaIso;
      fechaWrap.append(fechaLegible, fechaCodigo);

      const resumenWrap = document.createElement("div");
      resumenWrap.className = "day-group-summary";
      const conteoDia = document.createElement("span");
      conteoDia.className = "day-group-count";
      conteoDia.textContent = items.length === 1 ? "1 gasto" : `${items.length} gastos`;
      const subtotalEl = document.createElement("strong");
      subtotalEl.className = "day-group-subtotal";
      subtotalEl.textContent = formatearCop(subtotalDia);
      resumenWrap.append(conteoDia, subtotalEl);

      cabecera.append(fechaWrap, resumenWrap);
      grupo.appendChild(cabecera);

      const listaDia = document.createElement("div");
      listaDia.className = "day-group-items";

      items.forEach((gasto) => {
        const card = document.createElement("article");
        card.className = "expense-card";

        const top = document.createElement("div");
        top.className = "expense-top";
        const desc = document.createElement("h3");
        desc.className = "expense-desc";
        desc.textContent = gasto.descripcion;
        const monto = document.createElement("span");
        monto.className = "expense-amount";
        monto.textContent = formatearCop(gasto.monto_cop);
        top.append(desc, monto);
        card.appendChild(top);

        const meta = document.createElement("div");
        meta.className = "expense-meta";
        const metaItems = [
          gasto.fecha,
          gasto.categoria,
          `Para: ${gasto.beneficiario}`,
          `Pagó: ${gasto.pagado_por}`,
          gasto.metodo_pago,
        ];
        if (gasto.creado_por_nombre) {
          metaItems.push(`Reg.: ${gasto.creado_por_nombre}`);
        }
        metaItems.forEach((dato) => {
          const span = document.createElement("span");
          span.textContent = dato;
          meta.appendChild(span);
        });
        card.appendChild(meta);

        if (gasto.notas) {
          const notas = document.createElement("p");
          notas.className = "expense-notes";
          notas.textContent = gasto.notas;
          card.appendChild(notas);
        }

        const footer = document.createElement("div");
        footer.className = "expense-footer";

        const tagsWrap = document.createElement("div");
        tagsWrap.className = "chips-wrap";
        if (gasto.es_hormiga) {
          const hormiga = document.createElement("span");
          hormiga.className = "badge-hormiga";
          hormiga.textContent = "Hormiga";
          tagsWrap.appendChild(hormiga);
        }
        if (gasto.es_fijo) {
          const fijo = document.createElement("span");
          fijo.className = "badge-fijo";
          fijo.textContent = "Fijo";
          tagsWrap.appendChild(fijo);
        }
        (gasto.etiquetas || []).forEach((slug) => {
          const pill = document.createElement("span");
          pill.className = "tag-pill";
          const dot = document.createElement("span");
          dot.className = "chip-dot";
          dot.style.backgroundColor = coloresPorSlug.get(slug) || "#64748b";
          const txt = document.createElement("span");
          txt.textContent = resolverNombreEtiqueta(slug);
          pill.append(dot, txt);
          tagsWrap.appendChild(pill);
        });

        const acciones = document.createElement("div");
        acciones.className = "actions-row";
        const btnEditar = document.createElement("button");
        btnEditar.type = "button";
        btnEditar.className = "btn btn-ghost btn-sm";
        btnEditar.textContent = "Editar";
        btnEditar.addEventListener("click", () => iniciarEdicionGasto(gasto));

        const btnEliminar = document.createElement("button");
        btnEliminar.type = "button";
        btnEliminar.className = "btn btn-ghost btn-sm";
        btnEliminar.textContent = "Eliminar";
        btnEliminar.addEventListener("click", () => {
          abrirModalConfirmacion(
            `¿Confirmar eliminación de "${gasto.descripcion}" por ${formatearCop(gasto.monto_cop)}? Esta acción no se puede deshacer.`,
            async () => {
              await apiFetch(`/api/gastos/${gasto.id}`, { method: "DELETE" });
              mostrarToast("Gasto eliminado.");
              await cargarMovimientos();
            }
          );
        });

        acciones.append(btnEditar, btnEliminar);
        footer.append(tagsWrap, acciones);
        card.appendChild(footer);
        listaDia.appendChild(card);
      });

      grupo.appendChild(listaDia);
      contenedor.appendChild(grupo);
    });
  }

  /* ======================== Presupuestos ======================== */

  function calcularSiguientePeriodoCliente(desdeIso, hastaIso) {
    const pDesde = String(desdeIso || "").split("-").map((n) => Number.parseInt(n, 10));
    const pHasta = String(hastaIso || "").split("-").map((n) => Number.parseInt(n, 10));
    if (pDesde.length !== 3 || pHasta.length !== 3) {
      return { desde: "", hasta: "" };
    }
    const [aD, mD, dD] = pDesde;
    const [aH, mH, dH] = pHasta;

    // Año calendario completo (1 ene .. 31 dic)
    if (aD === aH && mD === 1 && dD === 1 && mH === 12 && dH === 31) {
      const sigAnio = aD + 1;
      return { desde: `${sigAnio}-01-01`, hasta: `${sigAnio}-12-31` };
    }

    // Mes calendario completo (día 1 .. último día del mismo mes)
    const ultimoDiaMes = new Date(aD, mD, 0).getDate();
    if (aD === aH && mD === mH && dD === 1 && dH === ultimoDiaMes) {
      const sigAnio = mD === 12 ? aD + 1 : aD;
      const sigMes = mD === 12 ? 1 : mD + 1;
      const sigUltimoDia = new Date(sigAnio, sigMes, 0).getDate();
      const mesPad = String(sigMes).padStart(2, "0");
      return {
        desde: `${sigAnio}-${mesPad}-01`,
        hasta: `${sigAnio}-${mesPad}-${String(sigUltimoDia).padStart(2, "0")}`,
      };
    }

    // Quincena o rango libre: periodo contiguo inmediato de igual duración
    const fDesde = new Date(aD, mD - 1, dD);
    const fHasta = new Date(aH, mH - 1, dH);
    const diffDias = Math.round((fHasta.getTime() - fDesde.getTime()) / 86400000);
    const nuevoDesde = new Date(aH, mH - 1, dH + 1);
    const nuevoHasta = new Date(
      nuevoDesde.getFullYear(),
      nuevoDesde.getMonth(),
      nuevoDesde.getDate() + diffDias
    );
    return {
      desde: formatearFechaIsoLocal(nuevoDesde),
      hasta: formatearFechaIsoLocal(nuevoHasta),
    };
  }

  function limpiarFormPresupuesto() {
    $("presupuesto-edit-id").value = "";
    $("presupuesto-repetir-id").value = "";
    $("presupuesto-nombre").value = "";
    $("presupuesto-monto").value = "";
    $("presupuesto-monto-preview").textContent = formatearCop(0);
    const rangoMes = calcularRangoFechasRapido("mes_actual");
    $("presupuesto-desde").value = rangoMes.desde;
    $("presupuesto-hasta").value = rangoMes.hasta;
    $("presupuesto-etiqueta").disabled = false;
    $("titulo-form-presupuesto").textContent = "Nuevo presupuesto";
    $("subtitulo-form-presupuesto").textContent = "";
    $("subtitulo-form-presupuesto").classList.add("hidden");
    $("btn-guardar-presupuesto").textContent = "Guardar presupuesto";
    $("btn-cancelar-presupuesto").classList.add("hidden");
    mostrarErrorInline("presupuesto-error", "");
  }

  async function cargarPresupuestos() {
    const qs = new URLSearchParams({
      estado: estado.filtroEstadoPresupuestos,
    }).toString();
    const lista = await apiFetch(`/api/presupuestos?${qs}`);
    estado.presupuestos = lista || [];
    renderListaPresupuestos();
  }

  function abrirMovimientosDesdePresupuesto(item) {
    Object.keys(estado.filtroCompartido).forEach((clave) => {
      estado.filtroCompartido[clave] = "";
    });
    estado.busquedaMovimientos = "";
    if ($("mov-buscar")) $("mov-buscar").value = "";
    estado.rangoRapido = "manual";
    estado.filtroCompartido.desde = item.desde;
    estado.filtroCompartido.hasta = item.hasta;
    estado.filtroCompartido.etiqueta = item.etiqueta;
    actualizarUIRangoRapido();
    aplicarFiltroCompartidoAControles();
    cambiarTab("movimientos");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function iniciarEdicionPresupuesto(item) {
    $("presupuesto-repetir-id").value = "";
    $("presupuesto-edit-id").value = String(item.id);
    $("presupuesto-nombre").value = item.nombre;
    $("presupuesto-etiqueta").value = item.etiqueta;
    $("presupuesto-etiqueta").disabled = false;
    $("presupuesto-monto").value = String(item.monto_cop);
    $("presupuesto-monto-preview").textContent = formatearCop(item.monto_cop);
    $("presupuesto-desde").value = item.desde;
    $("presupuesto-hasta").value = item.hasta;
    $("titulo-form-presupuesto").textContent = "Editar presupuesto";
    $("subtitulo-form-presupuesto").textContent = `Editando "${item.nombre}" (#${item.id})`;
    $("subtitulo-form-presupuesto").classList.remove("hidden");
    $("btn-guardar-presupuesto").textContent = "Actualizar presupuesto";
    $("btn-cancelar-presupuesto").classList.remove("hidden");
    mostrarErrorInline("presupuesto-error", "");
    $("card-form-presupuesto").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function iniciarRepeticionPresupuesto(item) {
    const siguiente = calcularSiguientePeriodoCliente(item.desde, item.hasta);
    $("presupuesto-edit-id").value = "";
    $("presupuesto-repetir-id").value = String(item.id);
    $("presupuesto-nombre").value = item.nombre;
    $("presupuesto-etiqueta").value = item.etiqueta;
    $("presupuesto-etiqueta").disabled = true;
    $("presupuesto-monto").value = String(item.monto_cop);
    $("presupuesto-monto-preview").textContent = formatearCop(item.monto_cop);
    $("presupuesto-desde").value = siguiente.desde;
    $("presupuesto-hasta").value = siguiente.hasta;
    $("titulo-form-presupuesto").textContent = "Repetir presupuesto";
    $("subtitulo-form-presupuesto").textContent =
      `Ajusta fechas, nombre o monto antes de confirmar el siguiente periodo de "${item.nombre}".`;
    $("subtitulo-form-presupuesto").classList.remove("hidden");
    $("btn-guardar-presupuesto").textContent = "Confirmar repetición";
    $("btn-cancelar-presupuesto").classList.remove("hidden");
    mostrarErrorInline("presupuesto-error", "");
    $("card-form-presupuesto").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async function manejarGuardarPresupuesto(event) {
    event.preventDefault();
    mostrarErrorInline("presupuesto-error", "");

    const monto = parsearEnteroCop($("presupuesto-monto").value);
    if (monto === null || monto < 1 || monto > 100000000) {
      mostrarErrorInline(
        "presupuesto-error",
        "Ingresa un monto entero en COP entre $ 1 y $ 100.000.000."
      );
      return;
    }

    const nombre = $("presupuesto-nombre").value.trim();
    const etiqueta = $("presupuesto-etiqueta").value;
    const desde = $("presupuesto-desde").value;
    const hasta = $("presupuesto-hasta").value;

    const repetirId = $("presupuesto-repetir-id").value;
    const editId = $("presupuesto-edit-id").value;

    try {
      if (repetirId) {
        await apiFetch(`/api/presupuestos/${repetirId}/repetir`, {
          method: "POST",
          body: JSON.stringify({
            nombre,
            monto_cop: monto,
            desde,
            hasta,
          }),
        });
        mostrarToast("Presupuesto repetido para el siguiente periodo.");
      } else if (editId) {
        await apiFetch(`/api/presupuestos/${editId}`, {
          method: "PUT",
          body: JSON.stringify({
            nombre,
            etiqueta,
            monto_cop: monto,
            desde,
            hasta,
          }),
        });
        mostrarToast("Presupuesto actualizado.");
      } else {
        await apiFetch("/api/presupuestos", {
          method: "POST",
          body: JSON.stringify({
            nombre,
            etiqueta,
            monto_cop: monto,
            desde,
            hasta,
          }),
        });
        mostrarToast("Presupuesto creado.");
      }
      limpiarFormPresupuesto();
      await cargarPresupuestos();
    } catch (err) {
      mostrarErrorInline("presupuesto-error", err.message);
    }
  }

  function renderListaPresupuestos() {
    const contenedor = $("lista-presupuestos");
    if (!contenedor) return;
    contenedor.innerHTML = "";

    const total = estado.presupuestos.length;
    const etiquetaFiltro = estado.filtroEstadoPresupuestos === "vigentes" ? "vigentes" : "en total";
    $("presupuestos-resumen-pill").textContent = `${total} ${etiquetaFiltro}`;

    if (!total) {
      const vacio = document.createElement("div");
      vacio.className = "card empty-hint";
      vacio.textContent =
        estado.filtroEstadoPresupuestos === "vigentes"
          ? "No hay presupuestos vigentes. Crea uno abajo o consulta Todos."
          : "Todavía no hay presupuestos creados.";
      contenedor.appendChild(vacio);
      return;
    }

    const textoFase = {
      programado: "Programado",
      en_curso: "En curso",
      cerrado: "Cerrado",
    };
    const textoSemaforo = {
      ok: "En control",
      en_riesgo: "En riesgo",
      excedido: "Excedido",
    };

    estado.presupuestos.forEach((item) => {
      const semaforo = item.semaforo || "ok";
      const card = document.createElement("article");
      card.className = `budget-card budget-card-${semaforo}`;

      const header = document.createElement("div");
      header.className = "budget-header";

      const titulo = document.createElement("h3");
      titulo.className = "budget-title";
      titulo.textContent = item.nombre;

      const badges = document.createElement("div");
      badges.className = "budget-badges";

      const tagBadge = document.createElement("span");
      tagBadge.className = "tag-pill";
      tagBadge.textContent = item.etiqueta_nombre_visible || resolverNombreEtiqueta(item.etiqueta);

      const faseBadge = document.createElement("span");
      faseBadge.className = "badge-muted";
      faseBadge.textContent = textoFase[item.fase] || item.fase;

      const semBadge = document.createElement("span");
      semBadge.className = `badge-muted badge-semaforo-${semaforo}`;
      semBadge.textContent = textoSemaforo[semaforo] || semaforo;

      badges.append(tagBadge, faseBadge, semBadge);
      header.append(titulo, badges);
      card.appendChild(header);

      const montos = document.createElement("div");
      montos.className = "budget-amounts";
      const gastadoTxt = document.createElement("span");
      gastadoTxt.className = "budget-spent";
      gastadoTxt.textContent = `${formatearCop(item.gastado_cop)} de ${formatearCop(item.monto_cop)}`;
      const pctTxt = document.createElement("span");
      pctTxt.className = "budget-pct";
      pctTxt.textContent = `${Number(item.porcentaje_consumido || 0).toFixed(1)}%`;
      montos.append(gastadoTxt, pctTxt);
      card.appendChild(montos);

      const track = document.createElement("div");
      track.className = "budget-progress-track";
      const fill = document.createElement("div");
      fill.className = `budget-progress-fill budget-semaforo-${semaforo}`;
      const anchoPct = Math.min(100, Math.max(0, Number(item.porcentaje_consumido || 0)));
      fill.style.width = `${anchoPct}%`;
      track.appendChild(fill);
      card.appendChild(track);

      const saldo = document.createElement("div");
      if (item.restante_cop < 0) {
        saldo.className = "budget-balance budget-balance-excedido";
        saldo.textContent = `Excedido por ${formatearCop(Math.abs(item.restante_cop))}`;
      } else {
        saldo.className = "budget-balance budget-balance-ok";
        saldo.textContent = `Restante: ${formatearCop(item.restante_cop)}`;
      }
      card.appendChild(saldo);

      const meta = document.createElement("div");
      meta.className = "budget-meta";
      const diasTxt =
        item.fase === "cerrado"
          ? "Cerrado (0 días restantes)"
          : `${item.dias_restantes} ${item.dias_restantes === 1 ? "día restante" : "días restantes"}`;
      const conteoTxt = `${item.conteo_gastos} ${item.conteo_gastos === 1 ? "gasto" : "gastos"}`;
      const datosMeta = [`${item.desde} a ${item.hasta}`, diasTxt, conteoTxt];
      if (item.proyeccion_cierre_cop !== null && item.proyeccion_cierre_cop !== undefined) {
        datosMeta.push(`Proyección al cierre: ${formatearCop(item.proyeccion_cierre_cop)}`);
      }
      datosMeta.forEach((txt) => {
        const span = document.createElement("span");
        span.textContent = txt;
        meta.appendChild(span);
      });
      card.appendChild(meta);

      const acciones = document.createElement("div");
      acciones.className = "actions-row";

      const btnVerMovs = document.createElement("button");
      btnVerMovs.type = "button";
      btnVerMovs.className = "btn btn-secondary btn-sm";
      btnVerMovs.textContent = "Ver movimientos";
      btnVerMovs.addEventListener("click", () => abrirMovimientosDesdePresupuesto(item));

      const btnRepetir = document.createElement("button");
      btnRepetir.type = "button";
      btnRepetir.className = "btn btn-ghost btn-sm";
      btnRepetir.textContent = "Repetir";
      btnRepetir.addEventListener("click", () => iniciarRepeticionPresupuesto(item));

      const btnEditar = document.createElement("button");
      btnEditar.type = "button";
      btnEditar.className = "btn btn-ghost btn-sm";
      btnEditar.textContent = "Editar";
      btnEditar.addEventListener("click", () => iniciarEdicionPresupuesto(item));

      const btnEliminar = document.createElement("button");
      btnEliminar.type = "button";
      btnEliminar.className = "btn btn-ghost btn-sm";
      btnEliminar.textContent = "Eliminar";
      btnEliminar.addEventListener("click", () => {
        abrirModalConfirmacion(
          `¿Confirmar eliminación del presupuesto "${item.nombre}"? Tus gastos registrados no se borrarán.`,
          async () => {
            await apiFetch(`/api/presupuestos/${item.id}`, { method: "DELETE" });
            mostrarToast("Presupuesto eliminado.");
            await cargarPresupuestos();
          }
        );
      });

      acciones.append(btnVerMovs, btnRepetir, btnEditar, btnEliminar);
      card.appendChild(acciones);
      contenedor.appendChild(card);
    });
  }

  /* ======================== Analítica y Exportación ======================== */

  function construirQueryAnalitica() {
    const params = new URLSearchParams();
    if (estado.rangoRapido === "manual") {
      const desde = $("ana-desde").value;
      const hasta = $("ana-hasta").value;
      if (desde) params.set("desde", desde);
      if (hasta) params.set("hasta", hasta);
    } else {
      params.set("rango_rapido", estado.rangoRapido);
    }

    const filtros = [
      ["categoria", $("ana-categoria").value],
      ["etiqueta", $("ana-etiqueta").value],
      ["beneficiario", $("ana-beneficiario").value],
      ["pagado_por", $("ana-pagador").value],
      ["metodo_pago", $("ana-metodo").value],
      ["es_hormiga", $("ana-hormiga").value],
      ["es_fijo", $("ana-fijo").value],
    ];
    filtros.forEach(([clave, valor]) => {
      if (valor) params.set(clave, valor);
    });
    return params.toString();
  }

  async function cargarAnalitica() {
    const qs = construirQueryAnalitica();
    const resumen = await apiFetch(`/api/analitica${qs ? `?${qs}` : ""}`);
    renderAnalitica(resumen);
  }

  function destruirChart(clave) {
    if (estado.charts[clave]) {
      estado.charts[clave].destroy();
      estado.charts[clave] = null;
    }
  }

  function aplicarDrillDown(campo, valor) {
    if (!Object.prototype.hasOwnProperty.call(estado.filtroCompartido, campo) || !valor) {
      return;
    }
    estado.filtroCompartido[campo] = valor;
    aplicarFiltroCompartidoAControles();
    cambiarTab("movimientos");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function renderMiniTablaDesglose(contenedorId, items, campoFiltro = null) {
    const contenedor = $(contenedorId);
    contenedor.innerHTML = "";
    if (!items || !items.length) {
      const hint = document.createElement("span");
      hint.className = "empty-hint";
      hint.textContent = "Sin movimientos en este periodo.";
      contenedor.appendChild(hint);
      return;
    }
    items.forEach((item) => {
      const row = document.createElement(campoFiltro ? "button" : "div");
      if (campoFiltro) {
        row.type = "button";
        row.className = "mini-row mini-row-interactive";
        row.setAttribute("aria-label", `Ver movimientos de ${item.clave}`);
        row.addEventListener("click", () => aplicarDrillDown(campoFiltro, item.clave));
      } else {
        row.className = "mini-row";
      }
      const izq = document.createElement("div");
      const titulo = document.createElement("span");
      titulo.className = "mini-row-title";
      titulo.textContent = item.clave;
      const sub = document.createElement("span");
      sub.className = "mini-row-sub";
      sub.textContent = `${item.conteo} mov. · Prom. ${formatearCop(item.promedio_cop)}`;
      izq.append(titulo, sub);

      const der = document.createElement("div");
      der.className = "mini-row-val";
      der.textContent = `${formatearCop(item.total_cop)} (${item.porcentaje.toFixed(1)}%)`;

      row.append(izq, der);
      contenedor.appendChild(row);
    });
  }

  function renderAnalitica(resumen) {
    estado.filtroCompartido.desde = resumen.periodo_desde || "";
    estado.filtroCompartido.hasta = resumen.periodo_hasta || "";
    aplicarFiltroCompartidoAControles();

    const textoDias =
      typeof resumen.dias_transcurridos === "number" &&
      resumen.dias_transcurridos < resumen.dias_periodo
        ? `${resumen.dias_transcurridos} de ${resumen.dias_periodo} días`
        : `${resumen.dias_periodo} días`;
    $("ana-periodo-texto").textContent = `Periodo: ${resumen.periodo_desde} a ${resumen.periodo_hasta} (${textoDias})`;
    $("kpi-total").textContent = formatearCop(resumen.total_cop);
    $("kpi-conteo").textContent = `${resumen.conteo} movimientos`;

    const tieneProyeccion =
      resumen.proyeccion_cierre_cop !== null && resumen.proyeccion_cierre_cop !== undefined;
    if (tieneProyeccion) {
      $("kpi-proyeccion").textContent = formatearCop(resumen.proyeccion_cierre_cop);
      $("kpi-proyeccion-detalle").textContent =
        `${formatearCop(resumen.gasto_diario_promedio_cop)} / día`;
    } else {
      $("kpi-proyeccion").textContent = "No aplica";
      $("kpi-proyeccion-detalle").textContent =
        `Ticket promedio: ${formatearCop(resumen.ticket_promedio_cop)} · ${formatearCop(resumen.gasto_diario_promedio_cop)} / día`;
    }

    const variacionEl = $("kpi-variacion");
    variacionEl.classList.remove("kpi-delta-up", "kpi-delta-down");
    if (
      resumen.variacion_vs_anterior_pct !== null &&
      resumen.variacion_vs_anterior_pct !== undefined
    ) {
      const pct = resumen.variacion_vs_anterior_pct;
      const signo = pct > 0 ? "+" : "";
      variacionEl.textContent = `${signo}${pct.toFixed(1)}% vs periodo anterior`;
      if (pct > 0) {
        variacionEl.classList.add("kpi-delta-up");
      } else if (pct < 0) {
        variacionEl.classList.add("kpi-delta-down");
      }
    } else {
      variacionEl.textContent = "Sin datos en periodo anterior";
    }

    $("kpi-hormiga").textContent = formatearCop(resumen.total_hormiga_cop);
    $("kpi-hormiga-pct").textContent = `${resumen.porcentaje_hormiga.toFixed(1)}% (${resumen.conteo_hormiga} gastos)`;

    const itemCredito = (resumen.por_metodo_pago || []).find((i) => i.clave === "Crédito");
    const creditoTotal = itemCredito ? itemCredito.total_cop : 0;
    const creditoPct = itemCredito ? itemCredito.porcentaje : 0;
    const creditoConteo = itemCredito ? itemCredito.conteo : 0;
    $("kpi-credito").textContent = formatearCop(creditoTotal);
    $("kpi-credito-pct").textContent = `${creditoPct.toFixed(1)}% (${creditoConteo} ${creditoConteo === 1 ? "gasto" : "gastos"})`;

    const fijoTotal = resumen.total_fijo_cop || 0;
    const fijoPct = resumen.porcentaje_fijo || 0;
    const fijoConteo = resumen.conteo_fijo || 0;
    const varTotal = resumen.total_variable_cop || 0;
    if ($("kpi-fijo")) {
      $("kpi-fijo").textContent = formatearCop(fijoTotal);
      $("kpi-fijo-detalle").textContent = `${fijoPct.toFixed(1)}% fijos (${fijoConteo}) · Var: ${formatearCop(varTotal)}`;
    }

    renderMiniTablaDesglose("tabla-categoria", resumen.por_categoria, "categoria");
    renderMiniTablaDesglose("tabla-beneficiario", resumen.por_beneficiario, "beneficiario");
    renderMiniTablaDesglose("tabla-pagador", resumen.por_pagador, "pagado_por");
    renderMiniTablaDesglose("tabla-metodo", resumen.por_metodo_pago, "metodo_pago");

    const cardPagadorMes = $("card-pagador-mes");
    if (cardPagadorMes) {
      cardPagadorMes.classList.toggle("hidden", (resumen.por_pagador || []).length <= 1);
    }

    // Top hormiga
    const contHormiga = $("tabla-top-hormiga");
    contHormiga.innerHTML = "";
    if (!resumen.top_hormiga.length) {
      contHormiga.innerHTML = '<span class="empty-hint">Sin gastos hormiga en este periodo.</span>';
    } else {
      resumen.top_hormiga.forEach((item) => {
        const row = document.createElement("div");
        row.className = "mini-row";
        const izq = document.createElement("div");
        const t = document.createElement("span");
        t.className = "mini-row-title";
        t.textContent = item.descripcion;
        const s = document.createElement("span");
        s.className = "mini-row-sub";
        s.textContent = `${item.conteo} veces`;
        izq.append(t, s);
        const val = document.createElement("span");
        val.className = "mini-row-val";
        val.textContent = formatearCop(item.monto_acumulado_cop);
        row.append(izq, val);
        contHormiga.appendChild(row);
      });
    }

    // Recurrentes (ventana 90 días en Tendencias)
    const listaRecurrentes =
      resumen.gastos_recurrentes_90d && resumen.gastos_recurrentes_90d.length
        ? resumen.gastos_recurrentes_90d
        : resumen.gastos_recurrentes || [];
    const contRec = $("tabla-recurrentes");
    contRec.innerHTML = "";
    if (!listaRecurrentes.length) {
      contRec.innerHTML = '<span class="empty-hint">Ninguna descripción repetida 3 o más veces en 90 días.</span>';
    } else {
      listaRecurrentes.forEach((item) => {
        const row = document.createElement("div");
        row.className = "mini-row";
        const izq = document.createElement("div");
        const t = document.createElement("span");
        t.className = "mini-row-title";
        t.textContent = item.descripcion_normalizada;
        const s = document.createElement("span");
        s.className = "mini-row-sub";
        s.textContent = `${item.frecuencia} veces · Prom. ${formatearCop(item.promedio_cop)}`;
        izq.append(t, s);
        const val = document.createElement("span");
        val.className = "mini-row-val";
        val.textContent = formatearCop(item.monto_acumulado_cop);
        row.append(izq, val);
        contRec.appendChild(row);
      });
    }

    // Top 10 individuales
    const contTop = $("tabla-top-gastos");
    contTop.innerHTML = "";
    if (!resumen.top_gastos_individuales.length) {
      contTop.innerHTML = '<span class="empty-hint">Sin gastos registrados en el periodo.</span>';
    } else {
      resumen.top_gastos_individuales.forEach((g) => {
        const row = document.createElement("div");
        row.className = "mini-row";
        const izq = document.createElement("div");
        const t = document.createElement("span");
        t.className = "mini-row-title";
        t.textContent = g.descripcion;
        const s = document.createElement("span");
        s.className = "mini-row-sub";
        s.textContent = `${g.fecha} · ${g.categoria}`;
        izq.append(t, s);
        const val = document.createElement("span");
        val.className = "mini-row-val";
        val.textContent = formatearCop(g.monto_cop);
        row.append(izq, val);
        contTop.appendChild(row);
      });
    }

    renderTendencias(resumen);
    renderGraficosAnalitica(resumen);
  }

  function renderTendencias(resumen) {
    const periodoTend = $("tendencias-periodo-texto");
    if (periodoTend) {
      periodoTend.textContent = `Corte a ${resumen.periodo_hasta}`;
    }

    renderMiniTablaDesglose("tabla-tendencias-pagador", resumen.por_pagador, "pagado_por");

    const contTendCat = $("tabla-tendencia-categorias");
    if (!contTendCat) return;
    contTendCat.innerHTML = "";
    const tendencias = resumen.tendencia_categorias || [];
    if (!tendencias.length) {
      contTendCat.innerHTML = '<span class="empty-hint">Sin datos suficientes para calcular tendencias por categoría.</span>';
      return;
    }

    tendencias.forEach((item) => {
      const row = document.createElement("button");
      row.type = "button";
      row.className = "mini-row mini-row-interactive";
      row.setAttribute("aria-label", `Ver movimientos de ${item.categoria}`);
      row.addEventListener("click", () => aplicarDrillDown("categoria", item.categoria));

      const izq = document.createElement("div");
      const titulo = document.createElement("span");
      titulo.className = "mini-row-title";
      titulo.textContent = item.categoria;
      const sub = document.createElement("span");
      sub.className = "mini-row-sub";
      sub.textContent = `Prom. 3m: ${formatearCop(item.promedio_3m_cop)}`;
      izq.append(titulo, sub);

      const der = document.createElement("div");
      der.className = "mini-row-val";
      const montoSpan = document.createElement("span");
      montoSpan.textContent = formatearCop(item.total_actual_cop);

      const badge = document.createElement("span");
      badge.className = "trend-badge";
      if (item.variacion_pct === null || item.variacion_pct === undefined) {
        badge.classList.add("trend-flat");
        badge.textContent = "Sin base 3m";
      } else if (item.variacion_pct > 0) {
        badge.classList.add("trend-up");
        badge.textContent = `↑ +${item.variacion_pct.toFixed(1)}%`;
      } else if (item.variacion_pct < 0) {
        badge.classList.add("trend-down");
        badge.textContent = `↓ ${item.variacion_pct.toFixed(1)}%`;
      } else {
        badge.classList.add("trend-flat");
        badge.textContent = "→ 0.0%";
      }

      der.append(montoSpan, badge);
      row.append(izq, der);
      contTendCat.appendChild(row);
    });
  }

  function renderGraficosAnalitica(resumen) {
    if (typeof window.Chart !== "function") {
      return;
    }

    destruirChart("categorias");
    destruirChart("etiquetas");
    destruirChart("ritmo");
    destruirChart("mensual");
    destruirChart("fijoVariable");
    destruirChart("diaSemana");

    const categoriasOrdenadas = [...(resumen.por_categoria || [])].sort(
      (a, b) => b.total_cop - a.total_cop
    );
    const categoriasClaves = categoriasOrdenadas.map((i) => i.clave);
    const ctxCat = $("chart-categorias").getContext("2d");
    estado.charts.categorias = new window.Chart(ctxCat, {
      type: "bar",
      data: {
        labels: categoriasOrdenadas.map((i) => `${i.clave} (${i.porcentaje.toFixed(1)}%)`),
        datasets: [
          {
            label: "Total COP",
            data: categoriasOrdenadas.map((i) => i.total_cop),
            backgroundColor: categoriasOrdenadas.map(
              (_, idx) => PALETA_GRAFICOS[idx % PALETA_GRAFICOS.length]
            ),
            borderRadius: 6,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        onHover: (event, elements) => {
          if (event && event.native && event.native.target) {
            event.native.target.style.cursor = elements && elements.length ? "pointer" : "default";
          }
        },
        onClick: (_event, elements) => {
          if (!elements || !elements.length) return;
          const categoria = categoriasClaves[elements[0].index];
          if (categoria) aplicarDrillDown("categoria", categoria);
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => {
                const item = categoriasOrdenadas[ctx.dataIndex];
                if (!item) return formatearCop(ctx.parsed.x);
                return `${formatearCop(item.total_cop)} (${item.porcentaje.toFixed(1)}%)`;
              },
            },
          },
        },
      },
    });

    const ctxEt = $("chart-etiquetas").getContext("2d");
    const topEtiquetas = resumen.por_etiqueta.slice(0, 10);
    const etiquetasSlugs = topEtiquetas.map((i) => i.clave);
    estado.charts.etiquetas = new window.Chart(ctxEt, {
      type: "bar",
      data: {
        labels: topEtiquetas.map((i) => resolverNombreEtiqueta(i.clave)),
        datasets: [
          {
            label: "Total COP",
            data: topEtiquetas.map((i) => i.total_cop),
            backgroundColor: "#0f766e",
            borderRadius: 6,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        onHover: (event, elements) => {
          if (event && event.native && event.native.target) {
            event.native.target.style.cursor = elements && elements.length ? "pointer" : "default";
          }
        },
        onClick: (_event, elements) => {
          if (!elements || !elements.length) return;
          const slug = etiquetasSlugs[elements[0].index];
          if (slug) aplicarDrillDown("etiqueta", slug);
        },
        plugins: { legend: { display: false } },
      },
    });

    const puntosRitmo = resumen.serie_diaria_acumulada || [];
    const ctxRitmo = $("chart-ritmo").getContext("2d");
    estado.charts.ritmo = new window.Chart(ctxRitmo, {
      type: "line",
      data: {
        labels: puntosRitmo.map((p) => `Día ${p.dia}`),
        datasets: [
          {
            label: "Periodo actual (COP)",
            data: puntosRitmo.map((p) => p.acumulado_actual_cop),
            borderColor: "#0f766e",
            backgroundColor: "rgba(15, 118, 110, 0.12)",
            borderWidth: 2.5,
            tension: 0.2,
            pointRadius: 2,
            spanGaps: false,
          },
          {
            label: "Periodo anterior (COP)",
            data: puntosRitmo.map((p) => p.acumulado_anterior_cop),
            borderColor: "#94a3b8",
            borderDash: [5, 5],
            borderWidth: 2,
            tension: 0.2,
            pointRadius: 0,
            spanGaps: false,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        spanGaps: false,
        plugins: { legend: { position: "bottom" } },
      },
    });

    const serieMensual =
      resumen.serie_ultimos_6_meses && resumen.serie_ultimos_6_meses.length
        ? resumen.serie_ultimos_6_meses
        : resumen.serie_mensual || [];
    const ctxMes = $("chart-mensual").getContext("2d");
    estado.charts.mensual = new window.Chart(ctxMes, {
      type: "bar",
      data: {
        labels: serieMensual.map((i) => i.mes),
        datasets: [
          {
            label: "Total mensual (COP)",
            data: serieMensual.map((i) => i.total_cop),
            backgroundColor: "#0f766e",
            borderRadius: 6,
          },
          {
            label: "Hormiga (COP)",
            data: serieMensual.map((i) => i.total_hormiga_cop),
            backgroundColor: "#f59e0b",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "bottom" } },
      },
    });

    const canvasFijo = $("chart-fijo-variable");
    if (canvasFijo) {
      estado.charts.fijoVariable = new window.Chart(canvasFijo.getContext("2d"), {
        type: "bar",
        data: {
          labels: serieMensual.map((i) => i.mes),
          datasets: [
            {
              label: "Fijos (COP)",
              data: serieMensual.map((i) => i.total_fijo_cop || 0),
              backgroundColor: "#0284c7",
              borderRadius: 6,
            },
            {
              label: "Variables (COP)",
              data: serieMensual.map((i) =>
                i.total_variable_cop !== undefined
                  ? i.total_variable_cop
                  : Math.max(0, (i.total_cop || 0) - (i.total_fijo_cop || 0))
              ),
              backgroundColor: "#0f766e",
              borderRadius: 6,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            x: { stacked: true },
            y: { stacked: true },
          },
          plugins: { legend: { position: "bottom" } },
        },
      });
    }

    const canvasDiaSemana = $("chart-dia-semana");
    if (canvasDiaSemana) {
      const diasSemana = resumen.por_dia_semana || [];
      estado.charts.diaSemana = new window.Chart(canvasDiaSemana.getContext("2d"), {
        type: "bar",
        data: {
          labels: diasSemana.map((i) => i.clave),
          datasets: [
            {
              label: "Total COP",
              data: diasSemana.map((i) => i.total_cop),
              backgroundColor: "#0f766e",
              borderRadius: 6,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label: (ctx) => {
                  const item = diasSemana[ctx.dataIndex];
                  if (!item) return formatearCop(ctx.parsed.y);
                  return `${formatearCop(item.total_cop)} (${item.porcentaje.toFixed(1)}% · ${item.conteo} mov.)`;
                },
              },
            },
          },
        },
      });
    }
  }

  function descargarExportacion(formato) {
    const qs = construirQueryAnalitica();
    const rutaBase = formato === "csv" ? "/api/exportar/csv" : "/api/exportar/markdown";
    const url = qs ? `${rutaBase}?${qs}` : rutaBase;
    window.location.assign(url);
  }

  /* ======================== Gestión de Etiquetas y Plantillas ======================== */

  function renderGestionEtiquetas() {
    const contenedor = $("lista-etiquetas-gestion");
    contenedor.innerHTML = "";
    estado.etiquetas.forEach((et) => {
      const row = document.createElement("div");
      row.className = "manage-row";

      const info = document.createElement("div");
      info.className = "manage-row-info";

      const inputColor = document.createElement("input");
      inputColor.type = "color";
      inputColor.value = et.color;
      inputColor.className = "input-color";
      inputColor.setAttribute("aria-label", `Color de ${et.nombre_visible}`);

      const inputNombre = document.createElement("input");
      inputNombre.type = "text";
      inputNombre.value = et.nombre_visible;
      inputNombre.maxLength = 40;
      inputNombre.className = "input input-sm";

      const slugBadge = document.createElement("span");
      slugBadge.className = "badge-muted";
      slugBadge.textContent = et.slug;

      info.append(inputColor, inputNombre, slugBadge);

      const acciones = document.createElement("div");
      acciones.className = "actions-row";

      const btnGuardar = document.createElement("button");
      btnGuardar.type = "button";
      btnGuardar.className = "btn btn-secondary btn-sm";
      btnGuardar.textContent = "Guardar";
      btnGuardar.addEventListener("click", async () => {
        mostrarErrorInline("etiqueta-error", "");
        try {
          await apiFetch(`/api/etiquetas/${et.id}`, {
            method: "PUT",
            body: JSON.stringify({
              nombre_visible: inputNombre.value.trim(),
              color: inputColor.value,
            }),
          });
          mostrarToast("Etiqueta actualizada.");
          await cargarDatosBase();
        } catch (err) {
          mostrarErrorInline("etiqueta-error", err.message);
        }
      });

      const btnEliminar = document.createElement("button");
      btnEliminar.type = "button";
      btnEliminar.className = "btn btn-ghost btn-sm";
      btnEliminar.textContent = "Eliminar";
      btnEliminar.addEventListener("click", () => {
        abrirModalConfirmacion(
          `¿Confirmar eliminación de la etiqueta "${et.nombre_visible}" (${et.slug})?`,
          async () => {
            await apiFetch(`/api/etiquetas/${et.id}`, { method: "DELETE" });
            mostrarToast("Etiqueta eliminada.");
            await cargarDatosBase();
          }
        );
      });

      acciones.append(btnGuardar, btnEliminar);
      row.append(info, acciones);
      contenedor.appendChild(row);
    });
  }

  function limpiarFormPlantilla() {
    $("plantilla-edit-id").value = "";
    $("plantilla-nombre").value = "";
    $("plantilla-monto").value = "";
    $("plantilla-etiquetas").value = "";
    $("plantilla-hormiga").checked = false;
    $("plantilla-es-fijo").checked = false;
    $("btn-guardar-plantilla").textContent = "Guardar plantilla";
    $("btn-cancelar-plantilla").classList.add("hidden");
    mostrarErrorInline("plantilla-error", "");
  }

  function renderGestionPlantillas() {
    const contenedor = $("lista-plantillas-gestion");
    contenedor.innerHTML = "";
    if (!estado.plantillas.length) {
      contenedor.innerHTML = '<span class="empty-hint">Todavía no hay plantillas creadas.</span>';
      return;
    }

    estado.plantillas.forEach((pl) => {
      const row = document.createElement("div");
      row.className = "manage-row";

      const info = document.createElement("div");
      const titulo = document.createElement("span");
      titulo.className = "mini-row-title";
      titulo.textContent = pl.nombre;
      const sub = document.createElement("span");
      sub.className = "mini-row-sub";
      const montoTxt = pl.monto_sugerido_cop ? `${formatearCop(pl.monto_sugerido_cop)} · ` : "";
      const fijoTxt = pl.es_fijo ? " · Fijo" : "";
      sub.textContent = `${montoTxt}${pl.categoria} · ${pl.beneficiario} · ${pl.metodo_pago}${fijoTxt}`;
      info.append(titulo, sub);

      const acciones = document.createElement("div");
      acciones.className = "actions-row";

      const btnEditar = document.createElement("button");
      btnEditar.type = "button";
      btnEditar.className = "btn btn-ghost btn-sm";
      btnEditar.textContent = "Editar";
      btnEditar.addEventListener("click", () => {
        $("plantilla-edit-id").value = String(pl.id);
        $("plantilla-nombre").value = pl.nombre;
        $("plantilla-monto").value = pl.monto_sugerido_cop ? String(pl.monto_sugerido_cop) : "";
        $("plantilla-categoria").value = pl.categoria;
        $("plantilla-beneficiario").value = pl.beneficiario;
        $("plantilla-metodo").value = pl.metodo_pago;
        $("plantilla-etiquetas").value = (pl.etiquetas || []).join(", ");
        $("plantilla-hormiga").checked = Boolean(pl.es_hormiga);
        $("plantilla-es-fijo").checked = Boolean(pl.es_fijo);
        $("btn-guardar-plantilla").textContent = "Actualizar plantilla";
        $("btn-cancelar-plantilla").classList.remove("hidden");
      });

      const btnEliminar = document.createElement("button");
      btnEliminar.type = "button";
      btnEliminar.className = "btn btn-ghost btn-sm";
      btnEliminar.textContent = "Eliminar";
      btnEliminar.addEventListener("click", () => {
        abrirModalConfirmacion(
          `¿Confirmar eliminación de la plantilla "${pl.nombre}"?`,
          async () => {
            await apiFetch(`/api/plantillas/${pl.id}`, { method: "DELETE" });
            mostrarToast("Plantilla eliminada.");
            await cargarDatosBase();
          }
        );
      });

      acciones.append(btnEditar, btnEliminar);
      row.append(info, acciones);
      contenedor.appendChild(row);
    });
  }

  /* ======================== Eventos e inicialización ======================== */

  function registrarEventos() {
    $("form-login").addEventListener("submit", async (event) => {
      event.preventDefault();
      mostrarErrorInline("login-error", "");
      try {
        const usuario = await apiFetch("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({
            username: $("login-username").value.trim(),
            password: $("login-password").value,
          }),
        });
        mostrarAppPrincipal(usuario);
        await cargarDatosBase();
        cambiarTab("registrar");
      } catch (err) {
        mostrarErrorInline("login-error", err.message);
      }
    });

    $("btn-logout").addEventListener("click", async () => {
      try {
        await apiFetch("/api/auth/logout", { method: "POST" });
      } catch (_err) {
        // Incluso ante sesión vencida se limpia la vista local.
      }
      mostrarVistaLogin();
      mostrarToast("Sesión cerrada.");
    });

    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => cambiarTab(btn.dataset.tab));
    });
    const btnAjustesTopbar = $("btn-ajustes-topbar");
    if (btnAjustesTopbar) {
      btnAjustesTopbar.addEventListener("click", () => cambiarTab("ajustes"));
    }

    $("gasto-monto").addEventListener("input", () => {
      const entero = parsearEnteroCop($("gasto-monto").value);
      $("gasto-monto-preview").textContent = formatearCop(entero || 0);
    });

    $("form-gasto").addEventListener("submit", manejarGuardarGasto);
    $("btn-cancelar-edicion").addEventListener("click", () => {
      aplicarDefaultsFormularioGasto();
      renderChipsFormularioGasto();
    });
    $("btn-agregar-etiqueta-gasto").addEventListener("click", manejarAgregarEtiquetaEnGasto);

    MAPA_CONTROLES_FILTRO.forEach(([clave, idMov, idAna]) => {
      const esFecha = clave === "desde" || clave === "hasta";
      const elMov = $(idMov);
      const elAna = $(idAna);
      if (elMov) {
        elMov.addEventListener("change", () => sincronizarFiltrosDesdeVista("movimientos", esFecha));
      }
      if (elAna) {
        elAna.addEventListener("change", () => sincronizarFiltrosDesdeVista("resumen", esFecha));
      }
    });

    $("mov-buscar").addEventListener("input", () => {
      estado.busquedaMovimientos = $("mov-buscar").value;
      renderListaMovimientos();
    });

    document.querySelectorAll("#mov-chips-rango-rapido .chip").forEach((btn) => {
      btn.addEventListener("click", () => seleccionarRangoRapido(btn.dataset.rango, "movimientos"));
    });

    $("form-filtros-movimientos").addEventListener("submit", (event) => {
      event.preventDefault();
      sincronizarFiltrosDesdeVista("movimientos", estado.rangoRapido === "manual");
      cargarMovimientos().catch((err) => mostrarToast(err.message, true));
    });

    $("btn-limpiar-movimientos").addEventListener("click", () => {
      Object.keys(estado.filtroCompartido).forEach((clave) => {
        estado.filtroCompartido[clave] = "";
      });
      estado.busquedaMovimientos = "";
      if ($("mov-buscar")) $("mov-buscar").value = "";
      estado.rangoRapido = "mes_actual";
      const rangoInicial = calcularRangoFechasRapido("mes_actual");
      estado.filtroCompartido.desde = rangoInicial.desde;
      estado.filtroCompartido.hasta = rangoInicial.hasta;
      actualizarUIRangoRapido();
      aplicarFiltroCompartidoAControles();
      cargarMovimientos().catch((err) => mostrarToast(err.message, true));
    });

    // Chips de rango rápido (@supuesto §8.2)
    document.querySelectorAll("#chips-rango-rapido .chip").forEach((btn) => {
      btn.addEventListener("click", () => seleccionarRangoRapido(btn.dataset.rango, "resumen"));
    });

    $("btn-aplicar-analitica").addEventListener("click", () => {
      sincronizarFiltrosDesdeVista("resumen", estado.rangoRapido === "manual");
      cargarAnalitica().catch((err) => mostrarToast(err.message, true));
    });
    const kpiCredito = $("kpi-card-credito");
    if (kpiCredito) {
      kpiCredito.addEventListener("click", () => aplicarDrillDown("metodo_pago", "Crédito"));
    }
    $("btn-exportar-csv").addEventListener("click", () => descargarExportacion("csv"));
    $("btn-exportar-md").addEventListener("click", () => descargarExportacion("markdown"));

    $("form-etiqueta").addEventListener("submit", async (event) => {
      event.preventDefault();
      mostrarErrorInline("etiqueta-error", "");
      try {
        await apiFetch("/api/etiquetas", {
          method: "POST",
          body: JSON.stringify({
            nombre_visible: $("etiqueta-nombre").value.trim(),
            color: $("etiqueta-color").value,
          }),
        });
        $("etiqueta-nombre").value = "";
        mostrarToast("Etiqueta guardada.");
        await cargarDatosBase();
      } catch (err) {
        mostrarErrorInline("etiqueta-error", err.message);
      }
    });

    $("form-plantilla").addEventListener("submit", async (event) => {
      event.preventDefault();
      mostrarErrorInline("plantilla-error", "");
      const montoTexto = $("plantilla-monto").value.trim();
      const monto = montoTexto ? parsearEnteroCop(montoTexto) : null;
      const etiquetas = $("plantilla-etiquetas")
        .value.split(",")
        .map((s) => s.trim())
        .filter(Boolean);

      const payload = {
        nombre: $("plantilla-nombre").value.trim(),
        monto_sugerido_cop: monto,
        categoria: $("plantilla-categoria").value,
        beneficiario: $("plantilla-beneficiario").value,
        metodo_pago: $("plantilla-metodo").value,
        etiquetas,
        es_hormiga: $("plantilla-hormiga").checked,
        es_fijo: $("plantilla-es-fijo").checked,
      };
      const editId = $("plantilla-edit-id").value;
      try {
        if (editId) {
          await apiFetch(`/api/plantillas/${editId}`, {
            method: "PUT",
            body: JSON.stringify(payload),
          });
          mostrarToast("Plantilla actualizada.");
        } else {
          await apiFetch("/api/plantillas", {
            method: "POST",
            body: JSON.stringify(payload),
          });
          mostrarToast("Plantilla creada.");
        }
        limpiarFormPlantilla();
        await cargarDatosBase();
      } catch (err) {
        mostrarErrorInline("plantilla-error", err.message);
      }
    });

    $("btn-cancelar-plantilla").addEventListener("click", limpiarFormPlantilla);

    document.querySelectorAll("#presupuestos-filtro-estado .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        estado.filtroEstadoPresupuestos = btn.dataset.estadoPresupuesto || "vigentes";
        document.querySelectorAll("#presupuestos-filtro-estado .chip").forEach((b) => {
          b.classList.toggle(
            "chip-active",
            b.dataset.estadoPresupuesto === estado.filtroEstadoPresupuestos
          );
        });
        cargarPresupuestos().catch((err) => mostrarToast(err.message, true));
      });
    });

    const inputMontoPres = $("presupuesto-monto");
    if (inputMontoPres) {
      inputMontoPres.addEventListener("input", () => {
        const entero = parsearEnteroCop(inputMontoPres.value);
        $("presupuesto-monto-preview").textContent = formatearCop(entero || 0);
      });
    }
    const formPres = $("form-presupuesto");
    if (formPres) {
      formPres.addEventListener("submit", manejarGuardarPresupuesto);
    }
    const btnCancelarPres = $("btn-cancelar-presupuesto");
    if (btnCancelarPres) {
      btnCancelarPres.addEventListener("click", limpiarFormPresupuesto);
    }
    limpiarFormPresupuesto();

    $("btn-modal-cancelar").addEventListener("click", cerrarModalConfirmacion);
    $("btn-modal-confirmar").addEventListener("click", async () => {
      const accion = estado.confirmarAccion;
      cerrarModalConfirmacion();
      if (!accion) return;
      try {
        await accion();
      } catch (err) {
        mostrarToast(err.message, true);
      }
    });
  }

  function registrarServiceWorker() {
    if ("serviceWorker" in navigator) {
      window.addEventListener("load", () => {
        navigator.serviceWorker.register("/sw.js").catch(() => {
          // El shell funciona normalmente aun si el navegador bloquea SW en HTTP LAN.
        });
      });
    }
  }

  async function inicializar() {
    registrarEventos();
    registrarServiceWorker();
    try {
      const usuario = await apiFetch("/api/auth/me");
      mostrarAppPrincipal(usuario);
      await cargarDatosBase();
    } catch (_err) {
      mostrarVistaLogin();
    }
  }

  document.addEventListener("DOMContentLoaded", inicializar);
})();
