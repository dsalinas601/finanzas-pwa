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
    tabActiva: "registrar",
    rangoRapido: "mes_actual",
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
      mensual: null,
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

  function parsearEnteroCop(texto) {
    const digitos = String(texto || "").replace(/[^\d]/g, "");
    if (!digitos) {
      return null;
    }
    return Number.parseInt(digitos, 10);
  }

  function mostrarToast(mensaje, esError = false) {
    const contenedor = $("toast-container");
    const item = document.createElement("div");
    item.className = esError ? "toast toast-error" : "toast";
    item.textContent = mensaje;
    contenedor.appendChild(item);
    window.setTimeout(() => {
      item.remove();
    }, 3400);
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

    if (nombreTab === "movimientos") {
      cargarMovimientos().catch((err) => mostrarToast(err.message, true));
    } else if (nombreTab === "resumen") {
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

    poblarSelectsCatalogos();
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

    poblarSelect("ana-categoria", categorias, "Todas");
    poblarSelect("ana-etiqueta", opcionesEtiquetas, "Todas");
    poblarSelect("ana-beneficiario", beneficiarios, "Todos");
    poblarSelect("ana-pagador", pagadores, "Todos");

    poblarSelect("plantilla-categoria", categorias);
    poblarSelect("plantilla-beneficiario", beneficiarios);
    poblarSelect("plantilla-metodo", metodos_pago);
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
      notas: notasRaw ? notasRaw : null,
    };

    const editId = $("gasto-edit-id").value;
    try {
      if (editId) {
        await apiFetch(`/api/gastos/${editId}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        mostrarToast("Gasto actualizado correctamente.");
      } else {
        await apiFetch("/api/gastos", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        mostrarToast("Gasto registrado correctamente.");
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
    const campos = [
      ["desde", $("mov-desde").value],
      ["hasta", $("mov-hasta").value],
      ["categoria", $("mov-categoria").value],
      ["etiqueta", $("mov-etiqueta").value],
      ["beneficiario", $("mov-beneficiario").value],
      ["pagado_por", $("mov-pagador").value],
      ["es_hormiga", $("mov-hormiga").value],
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

  function renderListaMovimientos() {
    const contenedor = $("lista-movimientos");
    contenedor.innerHTML = "";
    const total = estado.gastos.reduce((acc, g) => acc + g.monto_cop, 0);
    $("movimientos-resumen-pill").textContent = `${estado.gastos.length} gastos · ${formatearCop(total)}`;

    if (!estado.gastos.length) {
      const vacio = document.createElement("div");
      vacio.className = "card empty-hint";
      vacio.textContent = "No hay movimientos con los filtros seleccionados.";
      contenedor.appendChild(vacio);
      return;
    }

    const coloresPorSlug = new Map(estado.etiquetas.map((e) => [e.slug, e.color]));

    estado.gastos.forEach((gasto) => {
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
      [
        gasto.fecha,
        gasto.categoria,
        `Para: ${gasto.beneficiario}`,
        `Pagó: ${gasto.pagado_por}`,
        gasto.metodo_pago,
      ].forEach((dato) => {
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
      (gasto.etiquetas || []).forEach((slug) => {
        const pill = document.createElement("span");
        pill.className = "tag-pill";
        const dot = document.createElement("span");
        dot.className = "chip-dot";
        dot.style.backgroundColor = coloresPorSlug.get(slug) || "#64748b";
        const txt = document.createElement("span");
        txt.textContent = slug;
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
      ["es_hormiga", $("ana-hormiga").value],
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

  function renderMiniTablaDesglose(contenedorId, items) {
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
      const row = document.createElement("div");
      row.className = "mini-row";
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
    $("ana-periodo-texto").textContent = `Periodo: ${resumen.periodo_desde} a ${resumen.periodo_hasta} (${resumen.dias_periodo} días)`;
    $("kpi-total").textContent = formatearCop(resumen.total_cop);
    $("kpi-conteo").textContent = `${resumen.conteo} movimientos`;
    $("kpi-ticket").textContent = formatearCop(resumen.ticket_promedio_cop);
    $("kpi-diario").textContent = `${formatearCop(resumen.gasto_diario_promedio_cop)} / día`;
    $("kpi-hormiga").textContent = formatearCop(resumen.total_hormiga_cop);
    $("kpi-hormiga-pct").textContent = `${resumen.porcentaje_hormiga.toFixed(1)}% (${resumen.conteo_hormiga} gastos)`;

    renderMiniTablaDesglose("tabla-beneficiario", resumen.por_beneficiario);
    renderMiniTablaDesglose("tabla-pagador", resumen.por_pagador);
    renderMiniTablaDesglose("tabla-metodo", resumen.por_metodo_pago);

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

    // Recurrentes
    const contRec = $("tabla-recurrentes");
    contRec.innerHTML = "";
    if (!resumen.gastos_recurrentes.length) {
      contRec.innerHTML = '<span class="empty-hint">Ninguna descripción repetida 3 o más veces.</span>';
    } else {
      resumen.gastos_recurrentes.forEach((item) => {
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

    renderGraficosAnalitica(resumen);
  }

  function renderGraficosAnalitica(resumen) {
    if (typeof window.Chart !== "function") {
      return;
    }

    destruirChart("categorias");
    destruirChart("etiquetas");
    destruirChart("mensual");

    const ctxCat = $("chart-categorias").getContext("2d");
    estado.charts.categorias = new window.Chart(ctxCat, {
      type: "doughnut",
      data: {
        labels: resumen.por_categoria.map((i) => i.clave),
        datasets: [
          {
            data: resumen.por_categoria.map((i) => i.total_cop),
            backgroundColor: PALETA_GRAFICOS,
            borderWidth: 1,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "bottom", labels: { boxWidth: 12 } },
        },
      },
    });

    const ctxEt = $("chart-etiquetas").getContext("2d");
    const topEtiquetas = resumen.por_etiqueta.slice(0, 10);
    estado.charts.etiquetas = new window.Chart(ctxEt, {
      type: "bar",
      data: {
        labels: topEtiquetas.map((i) => i.clave),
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
        plugins: { legend: { display: false } },
      },
    });

    const ctxMes = $("chart-mensual").getContext("2d");
    estado.charts.mensual = new window.Chart(ctxMes, {
      type: "bar",
      data: {
        labels: resumen.serie_mensual.map((i) => i.mes),
        datasets: [
          {
            label: "Total mensual (COP)",
            data: resumen.serie_mensual.map((i) => i.total_cop),
            backgroundColor: "#0f766e",
            borderRadius: 6,
          },
          {
            label: "Hormiga (COP)",
            data: resumen.serie_mensual.map((i) => i.total_hormiga_cop),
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
      sub.textContent = `${montoTxt}${pl.categoria} · ${pl.beneficiario} · ${pl.metodo_pago}`;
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

    $("form-filtros-movimientos").addEventListener("submit", (event) => {
      event.preventDefault();
      cargarMovimientos().catch((err) => mostrarToast(err.message, true));
    });

    $("btn-limpiar-movimientos").addEventListener("click", () => {
      ["mov-desde", "mov-hasta", "mov-categoria", "mov-etiqueta", "mov-beneficiario", "mov-pagador", "mov-hormiga"].forEach(
        (id) => {
          $(id).value = "";
        }
      );
      cargarMovimientos().catch((err) => mostrarToast(err.message, true));
    });

    // Chips de rango rápido (@supuesto §8.2)
    document.querySelectorAll("#chips-rango-rapido .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        estado.rangoRapido = btn.dataset.rango;
        document.querySelectorAll("#chips-rango-rapido .chip").forEach((b) => {
          b.classList.toggle("chip-active", b === btn);
        });
        $("grupo-rango-manual").classList.toggle("hidden", estado.rangoRapido !== "manual");
        if (estado.rangoRapido !== "manual") {
          cargarAnalitica().catch((err) => mostrarToast(err.message, true));
        }
      });
    });

    $("btn-aplicar-analitica").addEventListener("click", () => {
      cargarAnalitica().catch((err) => mostrarToast(err.message, true));
    });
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
