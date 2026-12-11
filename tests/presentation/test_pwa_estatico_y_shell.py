"""Pruebas HTTP, estáticas y contractuales de la interfaz PWA móvil (#11)."""

import ast
import inspect
import json
import re
from pathlib import Path

import fastapi
import pytest
from fastapi.testclient import TestClient

from finanzas_pwa.domain import NoEncontradoError
from finanzas_pwa.main import crear_app_desde_entorno
from finanzas_pwa.presentation.rutas_pwa import (
    DIRECTORIO_STATIC,
    MEDIA_TYPES_STATIC,
    _resolver_archivo_estatico,
    construir_respuesta_recurso_pwa,
    crear_router_pwa,
)

RAIZ_REPO = Path(__file__).resolve().parents[2]
SECRET_KEY_VALIDA = "clave-secreta-super-segura-de-al-menos-32-caracteres"
FIRMA_PNG = b"\x89PNG\r\n\x1a\n"

PATRONES_CDN_PROHIBIDOS: tuple[re.Pattern[str], ...] = (
    re.compile(r"https?://cdn\.", re.IGNORECASE),
    re.compile(r"unpkg\.com", re.IGNORECASE),
    re.compile(r"jsdelivr\.net", re.IGNORECASE),
    re.compile(r"fonts\.googleapis\.com", re.IGNORECASE),
    re.compile(r"fonts\.gstatic\.com", re.IGNORECASE),
    re.compile(r"cdnjs\.cloudflare\.com", re.IGNORECASE),
    re.compile(r"cdn\.tailwindcss\.com", re.IGNORECASE),
    re.compile(r"https?://[^\"'\s>]+/npm/", re.IGNORECASE),
)


def _crear_cliente_pwa(tmp_path: Path) -> TestClient:
    """Construye un TestClient de la aplicación completa usando una BD SQLite temporal."""
    env = {
        "SECRET_KEY": SECRET_KEY_VALIDA,
        "DATABASE_PATH": str(tmp_path / "finanzas_pwa.db"),
        "COOKIE_SECURE": "false",
        "SESSION_DAYS": "30",
        "LOG_LEVEL": "INFO",
    }
    app = crear_app_desde_entorno(env)
    return TestClient(app)


def test_pwa_shell_html_manifest_y_service_worker_11(tmp_path: Path) -> None:
    """GET /, /manifest.json y /sw.js sirven shell en español, manifest PWA y SW básico (#11)."""
    with _crear_cliente_pwa(tmp_path) as client:
        resp_html = client.get("/")
        assert resp_html.status_code == 200
        assert "text/html" in resp_html.headers["content-type"]
        html = resp_html.text
        assert "<!DOCTYPE html>" in html
        assert 'lang="es"' in html
        assert 'href="/manifest.json"' in html
        assert "/static/css/app.css" in html
        assert "/static/vendor/chart.umd.min.js" in html
        assert "/static/js/app.js" in html

        resp_manifest = client.get("/manifest.json")
        assert resp_manifest.status_code == 200
        assert "json" in resp_manifest.headers["content-type"]
        manifest = resp_manifest.json()
        assert isinstance(manifest.get("name"), str) and manifest["name"].strip()
        assert isinstance(manifest.get("short_name"), str) and manifest["short_name"].strip()
        assert manifest.get("start_url") == "/"
        assert manifest.get("display") == "standalone"
        iconos = manifest.get("icons")
        assert isinstance(iconos, list) and len(iconos) >= 2
        for icono in iconos:
            assert isinstance(icono["src"], str)
            assert icono["src"].startswith("/static/")
            assert isinstance(icono["sizes"], str) and "x" in icono["sizes"]
            assert isinstance(icono["type"], str) and icono["type"].startswith("image/")

        resp_sw = client.get("/sw.js")
        assert resp_sw.status_code == 200
        assert "javascript" in resp_sw.headers["content-type"]
        sw_js = resp_sw.text
        assert "caches.open" in sw_js
        assert "/static/css/app.css" in sw_js
        assert "/static/js/app.js" in sw_js
        assert "/static/vendor/chart.umd.min.js" in sw_js
        assert "/api/" in sw_js  # Exclusión explícita de llamadas API del caché
        # Sin IndexedDB ni cola de sincronización offline (fuera de alcance §9)
        sw_lower = sw_js.lower()
        assert "indexeddb" not in sw_lower
        assert "idbdatabase" not in sw_lower
        assert "backgroundsync" not in sw_lower
        assert "syncmanager" not in sw_lower


def test_pwa_todos_los_assets_referenciados_responden_200_11(tmp_path: Path) -> None:
    """Todos los assets locales referenciados en index.html y manifest.json devuelven 200 (#11)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        manifest = client.get("/manifest.json").json()

        rutas_html = set(re.findall(r'(?:src|href)="(/static/[^"]+)"', html))
        rutas_manifest = {icono["src"] for icono in manifest["icons"]}
        rutas_obligatorias = {
            "/static/css/app.css",
            "/static/js/app.js",
            "/static/vendor/chart.umd.min.js",
        }
        todas_las_rutas = rutas_html | rutas_manifest | rutas_obligatorias
        assert rutas_obligatorias.issubset(todas_las_rutas)
        assert len(rutas_manifest) >= 2

        for ruta in sorted(todas_las_rutas):
            resp = client.get(ruta)
            assert resp.status_code == 200, f"Asset local no disponible: {ruta}"
            assert len(resp.content) > 0, f"Asset vacío: {ruta}"
            if ruta.endswith(".css"):
                assert "text/css" in resp.headers["content-type"]
            elif ruta.endswith(".js"):
                assert "javascript" in resp.headers["content-type"]
            elif ruta.endswith(".png"):
                assert resp.headers["content-type"] == "image/png"
                assert resp.content.startswith(FIRMA_PNG)
            elif ruta.endswith(".svg"):
                assert "image/svg+xml" in resp.headers["content-type"]

        # Verificar que Chart.js vendorizado expone la API global Chart real (no un stub vacío)
        chart_js = client.get("/static/vendor/chart.umd.min.js").text
        assert len(chart_js) > 50_000
        assert "Chart" in chart_js


def test_pwa_static_rechaza_path_traversal_y_archivos_inexistentes_11(tmp_path: Path) -> None:
    """Las rutas estáticas bloquean traversal y responden 404 con formato JSON único (#11)."""
    with _crear_cliente_pwa(tmp_path) as client:
        rutas_invalidas = (
            "/static/no-existe.js",
            "/static/css/no-existe.css",
            "/static/..%2Fapp.py",
            "/static/css/..%2F..%2Fapp.py",
            "/static/css",
            "/static/css/.gitkeep",
        )
        for ruta in rutas_invalidas:
            resp = client.get(ruta)
            assert resp.status_code == 404, f"Ruta inválida debería responder 404: {ruta}"
            cuerpo = resp.json()
            assert set(cuerpo.keys()) == {"error", "detalle", "campo"}
            assert cuerpo["error"] == "no_encontrado"


def test_pwa_static_bordes_extension_no_permitida_y_rutas_vacias_11(tmp_path: Path) -> None:
    """Rechaza rutas vacías, backslashes, bytes nulos, ocultos y extensiones no permitidas (#11)."""
    (tmp_path / "notas.txt").write_text("texto no servido", encoding="utf-8")
    (tmp_path / ".secreto").write_text("oculto", encoding="utf-8")
    (tmp_path / "ok.css").write_text("body{}", encoding="utf-8")

    archivo, media_type = _resolver_archivo_estatico("ok.css", tmp_path)
    assert archivo.name == "ok.css"
    assert media_type == "text/css; charset=utf-8"

    for ruta_invalida in ("", "   ", "css\\app.css", "ok.css\x00.png", ".secreto", "notas.txt"):
        with pytest.raises(NoEncontradoError):
            _resolver_archivo_estatico(ruta_invalida, tmp_path)


def test_pwa_ui_cubre_flujos_completos_y_supuesto_8_2_11(tmp_path: Path) -> None:
    """La UI cubre auth, gastos, etiquetas, plantillas, dashboard §8.2 y descargas (#11)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        app_js = client.get("/static/js/app.js").text
        combinado = f"{html}\n{app_js}"

        # Login / logout / sesión
        assert "/api/auth/login" in app_js
        assert "/api/auth/logout" in app_js
        assert "/api/auth/me" in app_js

        # Captura, edición y eliminación con confirmación + chips táctiles + plantillas + es-CO
        assert "/api/catalogos" in app_js
        assert "/api/gastos" in app_js
        assert "/api/plantillas" in app_js
        assert "/api/etiquetas" in app_js
        assert "es-CO" in app_js
        assert "confirmar" in combinado.lower() or "confirm(" in app_js
        assert "es_hormiga" in app_js
        assert "chip" in combinado.lower()

        # Dashboard analítico (@supuesto §8.2: Mes actual, Mes anterior, Últimos 30 días y manual)
        assert "/api/analitica" in app_js
        assert "mes_actual" in combinado
        assert "mes_anterior" in combinado
        assert "ultimos_30_dias" in combinado
        assert "Mes actual" in html
        assert "Mes anterior" in html
        assert "Últimos 30 días" in html
        assert "desde" in combinado and "hasta" in combinado

        # Gráficos locales con Chart.js y descargas CSV + Markdown
        assert "new Chart(" in app_js or "window.Chart" in app_js
        assert "/api/exportar/csv" in app_js
        assert "/api/exportar/markdown" in app_js
        assert "CSV" in html and "Markdown" in html

        # Registro de Service Worker
        assert "serviceWorker" in app_js
        assert "/sw.js" in app_js


def test_pwa_sin_cdns_externos_ni_toolchain_node_11() -> None:
    """Confirma ausencia de CDNs externos en estáticos y de package.json/node_modules (#11)."""
    assert not (RAIZ_REPO / "package.json").exists()
    assert not (RAIZ_REPO / "package-lock.json").exists()
    assert not (RAIZ_REPO / "node_modules").exists()

    archivos_estaticos = [
        p
        for p in DIRECTORIO_STATIC.rglob("*")
        if p.is_file() and p.suffix.lower() in {".html", ".css", ".js", ".json", ".svg"}
    ]
    assert len(archivos_estaticos) >= 5

    for archivo in archivos_estaticos:
        contenido = archivo.read_text(encoding="utf-8")
        for patron in PATRONES_CDN_PROHIBIDOS:
            assert patron.search(contenido) is None, (
                f"Referencia a CDN externo detectada en {archivo.name}: {patron.pattern}"
            )
        if archivo.suffix.lower() in {".html", ".css"}:
            assert not re.search(
                r'(?:src|href|url\()[\s"\']*https?://',
                contenido,
                re.IGNORECASE,
            ), f"URL externa detectada en {archivo.name}"


def test_contract_rutas_pwa_router_y_response_contra_inspect_signature_11() -> None:
    """Contract test sin mocks: valida rutas_pwa.py contra inspect.signature de FastAPI (#11)."""
    firma_router = inspect.signature(fastapi.APIRouter.__init__)
    firma_response = inspect.signature(fastapi.Response.__init__)

    router = crear_router_pwa()
    assert isinstance(router, fastapi.APIRouter)
    rutas_registradas = {getattr(r, "path", "") for r in router.routes}
    assert {"/", "/manifest.json", "/sw.js", "/static/{ruta:path}"}.issubset(rutas_registradas)

    # Recorrer todas las ramas del constructor puro de respuestas de recursos PWA
    casos: list[tuple[bytes, str, str | None, str | None]] = [
        (b"<!DOCTYPE html>", "text/html; charset=utf-8", "no-cache", None),
        (
            json.dumps({"name": "Finanzas"}).encode("utf-8"),
            "application/manifest+json; charset=utf-8",
            "no-cache",
            None,
        ),
        (
            b"self.addEventListener('install', () => {});",
            "application/javascript; charset=utf-8",
            "no-cache",
            "/",
        ),
        (b"body{margin:0}", MEDIA_TYPES_STATIC[".css"], "public, max-age=3600", None),
        (FIRMA_PNG, MEDIA_TYPES_STATIC[".png"], "public, max-age=3600", None),
    ]
    for contenido, media_type, cache_control, sw_allowed in casos:
        headers: dict[str, str] = {}
        if cache_control is not None:
            headers["Cache-Control"] = cache_control
        if sw_allowed is not None:
            headers["Service-Worker-Allowed"] = sw_allowed
        params = construir_respuesta_recurso_pwa(
            contenido=contenido,
            media_type=media_type,
            headers=headers or None,
        )
        assert set(params.keys()).issubset(set(firma_response.parameters.keys()))
        firma_response.bind(None, **params)
        resp_real = fastapi.Response(**params)
        assert resp_real.status_code == 200
        assert resp_real.body == contenido

    # Verificar por AST que rutas_pwa.py solo importa símbolos contratados de FastAPI
    archivo_rutas = RAIZ_REPO / "src" / "finanzas_pwa" / "presentation" / "rutas_pwa.py"
    arbol = ast.parse(archivo_rutas.read_text(encoding="utf-8"), filename=str(archivo_rutas))
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.ImportFrom) and (nodo.module or "").startswith("fastapi"):
            assert nodo.module == "fastapi", f"Submódulo no contratado de fastapi: {nodo.module}"
            for alias in nodo.names:
                assert alias.name in {"APIRouter", "Response"}, (
                    f"Símbolo no esperado en rutas_pwa.py: {alias.name}"
                )
    assert "prefix" in firma_router.parameters


def test_pwa_filtro_metodo_pago_etiquetas_visibles_y_contexto_compartido_13(
    tmp_path: Path,
) -> None:
    """Valida mov-metodo, ana-metodo, nombre_visible en etiquetas y filtroCompartido (#13)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        app_js = client.get("/static/js/app.js").text

        # 1. Selectores mov-metodo y ana-metodo en HTML y poblados desde metodos_pago
        assert re.search(r'<select[^>]*id="mov-metodo"', html) is not None
        assert re.search(r'<select[^>]*id="ana-metodo"', html) is not None
        assert 'poblarSelect("mov-metodo", metodos_pago' in app_js
        assert 'poblarSelect("ana-metodo", metodos_pago' in app_js

        # 2. metodo_pago enviado en construirQueryMovimientos y construirQueryAnalitica
        bloque_mov = re.search(
            r"function construirQueryMovimientos\(\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_mov is not None
        assert '"metodo_pago"' in bloque_mov.group(0)
        assert "mov-metodo" in bloque_mov.group(0)

        bloque_ana = re.search(
            r"function construirQueryAnalitica\(\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_ana is not None
        assert '"metodo_pago"' in bloque_ana.group(0)
        assert "ana-metodo" in bloque_ana.group(0)
        assert "/api/exportar/csv" in app_js and "/api/exportar/markdown" in app_js
        assert "construirQueryAnalitica()" in app_js

        # 3. Resolución de nombre_visible desde estado.etiquetas (con fallback a slug)
        assert "resolverNombreEtiqueta" in app_js
        bloque_resolver = re.search(
            r"function resolverNombreEtiqueta\([^)]*\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_resolver is not None
        assert "estado.etiquetas" in bloque_resolver.group(0)
        assert "nombre_visible" in bloque_resolver.group(0)

        bloque_lista_mov = re.search(
            r"function renderListaMovimientos\(\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_lista_mov is not None
        assert "resolverNombreEtiqueta(slug)" in bloque_lista_mov.group(0)

        bloque_graficos = re.search(
            r"function renderGraficosAnalitica\(resumen\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_graficos is not None
        assert "resolverNombreEtiqueta(" in bloque_graficos.group(0)

        # 4. Contexto de filtros compartido y sincronizado entre Movimientos y Resumen
        assert "filtroCompartido:" in app_js
        for campo in (
            "desde",
            "hasta",
            "categoria",
            "etiqueta",
            "beneficiario",
            "pagado_por",
            "metodo_pago",
            "es_hormiga",
        ):
            assert f"{campo}:" in app_js
        assert "sincronizarFiltrosDesdeVista" in app_js
        assert "aplicarFiltroCompartidoAControles" in app_js


def test_pwa_movimientos_periodo_rapido_y_rango_efectivo_14(tmp_path: Path) -> None:
    """Valida selector de periodo en Movimientos y envío de desde/hasta a /api/gastos (#14)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        app_js = client.get("/static/js/app.js").text

        bloque_tab_mov = re.search(
            r'<section id="tab-movimientos".*?</section>',
            html,
            re.DOTALL,
        )
        assert bloque_tab_mov is not None
        html_mov = bloque_tab_mov.group(0)

        assert 'id="mov-chips-rango-rapido"' in html_mov
        patron_activo = (
            r'class="chip chip-active"[^>]*data-rango="mes_actual"|'
            r'data-rango="mes_actual"[^>]*class="chip chip-active"'
        )
        assert re.search(patron_activo, html_mov)
        for rango in ("mes_actual", "mes_anterior", "ultimos_30_dias", "manual"):
            assert f'data-rango="{rango}"' in html_mov
        assert 'id="mov-grupo-rango-manual"' in html_mov
        assert 'id="mov-desde"' in html_mov
        assert 'id="mov-hasta"' in html_mov

        assert "function calcularRangoFechasRapido(" in app_js
        assert "mov-chips-rango-rapido" in app_js
        assert "mov-grupo-rango-manual" in app_js

        bloque_mov = re.search(
            r"function construirQueryMovimientos\(\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_mov is not None
        cuerpo_mov = bloque_mov.group(0)
        assert "calcularRangoFechasRapido" in cuerpo_mov
        assert '"desde"' in cuerpo_mov and '"hasta"' in cuerpo_mov
        assert "rango_rapido" not in cuerpo_mov


def test_pwa_movimientos_busqueda_agrupacion_y_chips_activos_14(tmp_path: Path) -> None:
    """Valida mov-buscar sin diacríticos, agrupación por fecha y chips activos removibles (#14)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        app_js = client.get("/static/js/app.js").text
        app_css = client.get("/static/css/app.css").text

        assert re.search(r'<input[^>]*id="mov-buscar"', html) is not None
        assert 'id="mov-filtros-activos"' in html

        # Búsqueda sin distinción de mayúsculas ni diacríticos sobre descripcion y notas
        assert "function normalizarTextoBusqueda(" in app_js
        assert 'normalize("NFD")' in app_js
        assert "function filtrarMovimientosPorTexto(" in app_js
        bloque_filtro_txt = re.search(
            r"function filtrarMovimientosPorTexto\([^)]*\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_filtro_txt is not None
        assert "gasto.descripcion" in bloque_filtro_txt.group(0)
        assert "gasto.notas" in bloque_filtro_txt.group(0)

        # Agrupación diaria y actualización de conteo/total filtrado
        bloque_lista_mov = re.search(
            r"function renderListaMovimientos\(\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_lista_mov is not None
        cuerpo_lista = bloque_lista_mov.group(0)
        assert "filtrarMovimientosPorTexto" in cuerpo_lista
        assert "renderFiltrosActivosMovimientos" in cuerpo_lista
        assert "day-group" in cuerpo_lista
        assert "day-group-header" in cuerpo_lista
        assert "formatearFechaLegible" in cuerpo_lista
        assert "movimientos-resumen-pill" in cuerpo_lista

        # Barra de filtros activos removibles
        assert "function renderFiltrosActivosMovimientos(" in app_js
        assert "active-filter-chip" in app_js

        # Estilos locales en app.css
        assert ".day-group" in app_css
        assert ".day-group-header" in app_css
        assert ".active-filters-bar" in app_css
        assert ".active-filter-chip" in app_css


def test_pwa_kpi_cargado_a_credito_15(tmp_path: Path) -> None:
    """Valida tarjeta KPI 'Cargado a crédito' calculada desde por_metodo_pago (#15)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        app_js = client.get("/static/js/app.js").text

        bloque_resumen = re.search(
            r'<section id="tab-resumen".*?</section>',
            html,
            re.DOTALL,
        )
        assert bloque_resumen is not None
        html_res = bloque_resumen.group(0)

        assert "Cargado a crédito" in html_res
        assert 'id="kpi-card-credito"' in html_res
        assert 'id="kpi-credito"' in html_res
        assert 'id="kpi-credito-pct"' in html_res

        bloque_render_ana = re.search(
            r"function renderAnalitica\(resumen\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_render_ana is not None
        cuerpo_ana = bloque_render_ana.group(0)
        assert "por_metodo_pago" in cuerpo_ana
        assert '"Crédito"' in cuerpo_ana
        assert ": 0;" in cuerpo_ana
        assert "kpi-credito" in cuerpo_ana
        assert "kpi-credito-pct" in cuerpo_ana

        assert "kpi-card-credito" in app_js
        assert 'aplicarDrillDown("metodo_pago", "Crédito")' in app_js


def test_pwa_drilldown_desgloses_graficos_y_contexto_15(tmp_path: Path) -> None:
    """Valida drill-down desde desgloses/gráficos y consistencia de contexto compartido (#15)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        app_js = client.get("/static/js/app.js").text
        app_css = client.get("/static/css/app.css").text

        for tabla_id in (
            "tabla-categoria",
            "tabla-metodo",
            "tabla-beneficiario",
            "tabla-pagador",
        ):
            assert f'id="{tabla_id}"' in html

        bloque_drill = re.search(
            r"function aplicarDrillDown\([^)]*\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_drill is not None
        cuerpo_drill = bloque_drill.group(0)
        assert "estado.filtroCompartido" in cuerpo_drill
        assert 'cambiarTab("movimientos")' in cuerpo_drill
        assert "rangoRapido" not in cuerpo_drill

        bloque_render_ana = re.search(
            r"function renderAnalitica\(resumen\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_render_ana is not None
        cuerpo_ana = bloque_render_ana.group(0)
        assert 'renderMiniTablaDesglose("tabla-categoria", resumen.por_categoria' in cuerpo_ana
        assert 'renderMiniTablaDesglose("tabla-metodo", resumen.por_metodo_pago' in cuerpo_ana
        assert (
            'renderMiniTablaDesglose("tabla-beneficiario", resumen.por_beneficiario' in cuerpo_ana
        )
        assert 'renderMiniTablaDesglose("tabla-pagador", resumen.por_pagador' in cuerpo_ana
        assert '"categoria"' in cuerpo_ana
        assert '"metodo_pago"' in cuerpo_ana
        assert '"beneficiario"' in cuerpo_ana

        bloque_tabla = re.search(
            r"function renderMiniTablaDesglose\([^)]*\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_tabla is not None
        cuerpo_tabla = bloque_tabla.group(0)
        assert "mini-row-interactive" in cuerpo_tabla
        assert "aplicarDrillDown(" in cuerpo_tabla

        bloque_graficos = re.search(
            r"function renderGraficosAnalitica\(resumen\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_graficos is not None
        cuerpo_graf = bloque_graficos.group(0)
        assert "onClick" in cuerpo_graf
        assert 'aplicarDrillDown("categoria"' in cuerpo_graf
        assert 'aplicarDrillDown("etiqueta"' in cuerpo_graf

        # Consistencia al limpiar filtros o regresar
        assert "btn-limpiar-movimientos" in app_js
        assert "renderFiltrosActivosMovimientos" in app_js

        # Estilos locales táctiles en app.css
        assert ".kpi-card-interactive" in app_css
        assert ".mini-row-interactive" in app_css


def test_pwa_kpi_proyeccion_cierre_y_variacion_anterior_17(tmp_path: Path) -> None:
    """La UI sustituye 'Ticket promedio' por 'Proyección de cierre' con variación anterior (#17)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        app_js = client.get("/static/js/app.js").text

        bloque_resumen = re.search(
            r'<section id="tab-resumen".*?</section>',
            html,
            re.DOTALL,
        )
        assert bloque_resumen is not None
        html_res = bloque_resumen.group(0)

        assert "Proyección de cierre" in html_res
        assert ">Ticket promedio<" not in html_res
        assert 'id="kpi-proyeccion"' in html_res
        assert 'id="kpi-proyeccion-detalle"' in html_res
        assert 'id="kpi-variacion"' in html_res

        bloque_render_ana = re.search(
            r"function renderAnalitica\(resumen\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_render_ana is not None
        cuerpo_ana = bloque_render_ana.group(0)
        assert "proyeccion_cierre_cop" in cuerpo_ana
        assert "variacion_vs_anterior_pct" in cuerpo_ana
        assert "ticket_promedio_cop" in cuerpo_ana
        assert "kpi-proyeccion" in cuerpo_ana
        assert "kpi-variacion" in cuerpo_ana
        assert "vs periodo anterior" in cuerpo_ana


def test_pwa_chart_ritmo_acumulado_y_serie_6_meses_18(tmp_path: Path) -> None:
    """La PWA renderiza gráfico de ritmo acumulado y usa serie_ultimos_6_meses (#18)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        app_js = client.get("/static/js/app.js").text

        bloque_resumen = re.search(
            r'<section id="tab-resumen".*?</section>',
            html,
            re.DOTALL,
        )
        assert bloque_resumen is not None
        html_res = bloque_resumen.group(0)

        assert 'id="chart-ritmo"' in html_res
        assert "Ritmo acumulado" in html_res

        bloque_graficos = re.search(
            r"function renderGraficosAnalitica\(resumen\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_graficos is not None
        cuerpo_graf = bloque_graficos.group(0)
        assert "chart-ritmo" in cuerpo_graf
        assert 'type: "line"' in cuerpo_graf
        assert "serie_diaria_acumulada" in cuerpo_graf
        assert "acumulado_actual_cop" in cuerpo_graf
        assert "acumulado_anterior_cop" in cuerpo_graf
        assert "spanGaps: false" in cuerpo_graf
        assert "serie_ultimos_6_meses" in cuerpo_graf


def test_pwa_navegacion_5_tabs_ajustes_topbar_mes_y_tendencias_19(tmp_path: Path) -> None:
    """Valida separación Mes/Tendencias, 5 tabs en bottom-nav, Ajustes en topbar (#19, #25)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        app_js = client.get("/static/js/app.js").text

        # 1. Exactamente 5 botones en .bottom-nav (Registrar, Movimientos, Presupuestos, Mes,
        #    Tendencias) — actualizado en #25
        bloque_nav = re.search(
            r'<nav class="bottom-nav"[^>]*>.*?</nav>',
            html,
            re.DOTALL,
        )
        assert bloque_nav is not None
        html_nav = bloque_nav.group(0)
        tabs_nav = re.findall(r'data-tab="([^"]+)"', html_nav)
        assert tabs_nav == ["registrar", "movimientos", "presupuestos", "resumen", "tendencias"]
        assert "<span>Registrar</span>" in html_nav
        assert "<span>Movimientos</span>" in html_nav
        assert "<span>Presupuestos</span>" in html_nav
        assert "<span>Mes</span>" in html_nav
        assert "<span>Tendencias</span>" in html_nav
        assert "Ajustes" not in html_nav

        # 2. Botón Ajustes en .topbar junto a Cerrar sesión
        bloque_topbar = re.search(
            r'<header class="topbar"[^>]*>.*?</header>',
            html,
            re.DOTALL,
        )
        assert bloque_topbar is not None
        html_topbar = bloque_topbar.group(0)
        assert 'data-tab="ajustes"' in html_topbar
        assert "Ajustes" in html_topbar
        assert "btn-logout" in html_topbar

        # 3. Mes (#tab-resumen): filtros avanzados plegables, barras horizontales y pagador <= 1
        bloque_resumen = re.search(
            r'<section id="tab-resumen".*?</section>',
            html,
            re.DOTALL,
        )
        assert bloque_resumen is not None
        html_res = bloque_resumen.group(0)
        assert 'id="ana-filtros-avanzados"' in html_res
        assert 'id="chips-rango-rapido"' in html_res
        assert 'id="ana-metodo"' in html_res
        assert 'id="card-pagador-mes"' in html_res
        assert 'id="chart-mensual"' not in html_res
        assert 'id="tabla-recurrentes"' not in html_res

        bloque_detalles = re.search(
            r'<details id="ana-filtros-avanzados"[^>]*>.*?</details>',
            html_res,
            re.DOTALL,
        )
        assert bloque_detalles is not None
        assert 'id="ana-categoria"' in bloque_detalles.group(0)
        assert 'id="ana-metodo"' not in bloque_detalles.group(0)

        bloque_graficos = re.search(
            r"function renderGraficosAnalitica\(resumen\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_graficos is not None
        cuerpo_graf = bloque_graficos.group(0)
        assert 'type: "doughnut"' not in cuerpo_graf
        assert 'indexAxis: "y"' in cuerpo_graf
        assert "porcentaje.toFixed(1)" in cuerpo_graf

        bloque_render_ana = re.search(
            r"function renderAnalitica\(resumen\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_render_ana is not None
        cuerpo_ana = bloque_render_ana.group(0)
        assert "card-pagador-mes" in cuerpo_ana
        assert ".length <= 1" in cuerpo_ana

        # 4. Tendencias (#tab-tendencias): 6m, tendencia categorías ↑/↓, recurrentes 90d, pagador
        bloque_tendencias = re.search(
            r'<section id="tab-tendencias".*?</section>',
            html,
            re.DOTALL,
        )
        assert bloque_tendencias is not None
        html_tend = bloque_tendencias.group(0)
        assert 'id="chart-mensual"' in html_tend
        assert 'id="tabla-tendencia-categorias"' in html_tend
        assert 'id="tabla-recurrentes"' in html_tend
        assert 'id="tabla-tendencias-pagador"' in html_tend

        assert "tendencia_categorias" in app_js
        assert "gastos_recurrentes_90d" in app_js
        assert "tabla-tendencia-categorias" in app_js
        assert "tabla-tendencias-pagador" in app_js
        assert "↑" in app_js and "↓" in app_js


def test_pwa_es_fijo_controles_kpi_y_grafico_20(tmp_path: Path) -> None:
    """Valida toggles es_fijo, filtros #mov-fijo/#ana-fijo, badge, KPI y gráfico (#20)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        app_js = client.get("/static/js/app.js").text
        app_css = client.get("/static/css/app.css").text

        # 1. Toggles en Registrar y Plantillas
        assert re.search(r'<input[^>]*id="gasto-es-fijo"', html) is not None
        assert re.search(r'<input[^>]*id="plantilla-es-fijo"', html) is not None
        assert "gasto-es-fijo" in app_js
        assert "plantilla-es-fijo" in app_js
        assert "pl.es_fijo" in app_js

        # 2. Filtros sincronizados #mov-fijo y #ana-fijo
        assert re.search(r'<select[^>]*id="mov-fijo"', html) is not None
        assert re.search(r'<select[^>]*id="ana-fijo"', html) is not None
        assert '["es_fijo", "mov-fijo", "ana-fijo"]' in app_js
        assert "es_fijo:" in app_js

        bloque_mov = re.search(
            r"function construirQueryMovimientos\(\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_mov is not None and '"es_fijo"' in bloque_mov.group(0)

        bloque_ana = re.search(
            r"function construirQueryAnalitica\(\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_ana is not None and '"es_fijo"' in bloque_ana.group(0)

        # 3. Badge Fijo en Movimientos
        assert "badge-fijo" in app_js
        assert ".badge-fijo" in app_css

        # 4. KPI Fijos vs Variables en Mes
        bloque_resumen = re.search(
            r'<section id="tab-resumen".*?</section>',
            html,
            re.DOTALL,
        )
        assert bloque_resumen is not None
        assert 'id="kpi-fijo"' in bloque_resumen.group(0)
        assert "Fijos vs Variables" in bloque_resumen.group(0)
        assert "total_fijo_cop" in app_js
        assert "total_variable_cop" in app_js

        # 5. Gráfico Fijos vs Variables en Tendencias
        bloque_tendencias = re.search(
            r'<section id="tab-tendencias".*?</section>',
            html,
            re.DOTALL,
        )
        assert bloque_tendencias is not None
        assert 'id="chart-fijo-variable"' in bloque_tendencias.group(0)
        assert "chart-fijo-variable" in app_js


def test_pwa_tendencias_dia_semana_y_movimientos_autor_21(tmp_path: Path) -> None:
    """Valida gráfico/tabla por día de semana en Tendencias y autor en Movimientos (#21)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        app_js = client.get("/static/js/app.js").text

        bloque_tendencias = re.search(
            r'<section id="tab-tendencias".*?</section>',
            html,
            re.DOTALL,
        )
        assert bloque_tendencias is not None
        html_tend = bloque_tendencias.group(0)
        assert 'id="chart-dia-semana"' in html_tend
        assert "por_dia_semana" in app_js
        assert "chart-dia-semana" in app_js

        bloque_lista_mov = re.search(
            r"function renderListaMovimientos\(\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_lista_mov is not None
        assert "creado_por_nombre" in bloque_lista_mov.group(0)


def test_pwa_presupuestos_tab_semaforo_filtro_y_drilldown_25(tmp_path: Path) -> None:
    """Valida #tab-presupuestos con Vigentes/Todos, barras de semáforo y drill-down (#25)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        app_js = client.get("/static/js/app.js").text
        app_css = client.get("/static/css/app.css").text

        bloque_pres = re.search(
            r'<section id="tab-presupuestos".*?</section>',
            html,
            re.DOTALL,
        )
        assert bloque_pres is not None
        html_pres = bloque_pres.group(0)

        # Filtro Vigentes / Todos y contenedor de tarjetas
        assert 'id="presupuestos-filtro-estado"' in html_pres
        assert 'data-estado-presupuesto="vigentes"' in html_pres
        assert 'data-estado-presupuesto="todos"' in html_pres
        assert "Vigentes" in html_pres
        assert "Todos" in html_pres
        assert 'id="lista-presupuestos"' in html_pres

        # Consumo de /api/presupuestos y renderizado de tarjetas con semáforo, saldo y proyección
        assert "/api/presupuestos" in app_js
        bloque_render = re.search(
            r"function renderListaPresupuestos\(\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_render is not None
        cuerpo_render = bloque_render.group(0)
        for token in (
            "budget-card",
            "budget-progress-track",
            "budget-progress-fill",
            "semaforo",
            "gastado_cop",
            "monto_cop",
            "restante_cop",
            "Excedido por",
            "Restante:",
            "dias_restantes",
            "proyeccion_cierre_cop",
            "abrirMovimientosDesdePresupuesto",
        ):
            assert token in cuerpo_render, f"Falta {token} en renderListaPresupuestos"

        # Drill-down hacia Movimientos con etiqueta y rango manual aplicados
        bloque_drill = re.search(
            r"function abrirMovimientosDesdePresupuesto\([^)]*\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_drill is not None
        cuerpo_drill = bloque_drill.group(0)
        assert 'estado.rangoRapido = "manual"' in cuerpo_drill
        assert "estado.filtroCompartido.desde" in cuerpo_drill
        assert "estado.filtroCompartido.hasta" in cuerpo_drill
        assert "estado.filtroCompartido.etiqueta" in cuerpo_drill
        assert 'cambiarTab("movimientos")' in cuerpo_drill

        # Estilos locales para 5 columnas en .bottom-nav y semáforos en app.css
        assert "repeat(5, minmax(0, 1fr))" in app_css
        for clase in (
            ".budget-card",
            ".budget-progress-track",
            ".budget-progress-fill",
            ".budget-semaforo-ok",
            ".budget-semaforo-en_riesgo",
            ".budget-semaforo-excedido",
        ):
            assert clase in app_css, f"Falta clase CSS {clase}"


def test_pwa_presupuestos_formulario_crud_y_repetir_25(tmp_path: Path) -> None:
    """Valida formulario crear/editar/eliminar y botón Repetir contra /repetir (#25)."""
    with _crear_cliente_pwa(tmp_path) as client:
        html = client.get("/").text
        app_js = client.get("/static/js/app.js").text

        bloque_pres = re.search(
            r'<section id="tab-presupuestos".*?</section>',
            html,
            re.DOTALL,
        )
        assert bloque_pres is not None
        html_pres = bloque_pres.group(0)

        for campo_id in (
            "form-presupuesto",
            "presupuesto-edit-id",
            "presupuesto-repetir-id",
            "presupuesto-nombre",
            "presupuesto-etiqueta",
            "presupuesto-monto",
            "presupuesto-desde",
            "presupuesto-hasta",
            "presupuesto-error",
            "btn-guardar-presupuesto",
            "btn-cancelar-presupuesto",
        ):
            assert f'id="{campo_id}"' in html_pres, f"Falta #{campo_id} en #tab-presupuestos"

        assert 'poblarSelect("presupuesto-etiqueta"' in app_js
        assert "function iniciarRepeticionPresupuesto(" in app_js
        assert "function calcularSiguientePeriodoCliente(" in app_js

        bloque_guardar = re.search(
            r"async function manejarGuardarPresupuesto\([^)]*\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_guardar is not None
        cuerpo_guardar = bloque_guardar.group(0)
        assert "/api/presupuestos/${repetirId}/repetir" in cuerpo_guardar
        assert "/api/presupuestos/${editId}" in cuerpo_guardar
        assert '"/api/presupuestos"' in cuerpo_guardar
        assert 'method: "POST"' in cuerpo_guardar
        assert 'method: "PUT"' in cuerpo_guardar

        assert 'method: "DELETE"' in app_js
        assert "/api/presupuestos/${" in app_js


def test_pwa_toast_impacto_presupuestos_al_guardar_gasto_y_sw_cache_25(tmp_path: Path) -> None:
    """Valida toast de impacto presupuestal al guardar/editar gasto y bump de CACHE_SHELL (#25)."""
    with _crear_cliente_pwa(tmp_path) as client:
        app_js = client.get("/static/js/app.js").text
        sw_js = client.get("/sw.js").text

        # Toast con impacto presupuestal al guardar/editar en #tab-registrar
        assert "async function consultarImpactoPresupuestosGasto(" in app_js
        assert "function construirResumenImpactoPresupuestos(" in app_js

        bloque_consulta = re.search(
            r"async function consultarImpactoPresupuestosGasto\([^)]*\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_consulta is not None
        assert "/api/presupuestos" in bloque_consulta.group(0)
        assert "en_fecha" in bloque_consulta.group(0)

        bloque_resumen = re.search(
            r"function construirResumenImpactoPresupuestos\([^)]*\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_resumen is not None
        cuerpo_resumen = bloque_resumen.group(0)
        assert "restante_cop" in cuerpo_resumen
        assert "porcentaje_consumido" in cuerpo_resumen
        assert "excedido por" in cuerpo_resumen.lower()

        bloque_gasto = re.search(
            r"async function manejarGuardarGasto\([^)]*\)\s*\{.*?\n  \}",
            app_js,
            re.DOTALL,
        )
        assert bloque_gasto is not None
        assert "consultarImpactoPresupuestosGasto(" in bloque_gasto.group(0)

        # Incremento de CACHE_SHELL en sw.js (ya no v1)
        match_cache = re.search(r'CACHE_SHELL\s*=\s*"finanzas-pwa-shell-v(\d+)"', sw_js)
        assert match_cache is not None
        assert int(match_cache.group(1)) >= 2
