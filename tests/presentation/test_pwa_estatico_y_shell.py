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
