"""Router estático de la PWA móvil (/, /manifest.json, /sw.js y /static/*) sin CDNs."""

from collections.abc import Mapping
from pathlib import Path

from fastapi import APIRouter, Response

from finanzas_pwa.domain import NoEncontradoError
from finanzas_pwa.presentation.constructores import (
    ResponseParams,
    construir_parametros_response,
    construir_parametros_router,
)

DIRECTORIO_STATIC: Path = Path(__file__).resolve().parent / "static"

MEDIA_TYPES_STATIC: Mapping[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


def construir_respuesta_recurso_pwa(
    *,
    contenido: bytes,
    media_type: str,
    headers: Mapping[str, str] | None = None,
) -> ResponseParams:
    """Construye de forma pura los parámetros de ``fastapi.Response`` para recursos PWA."""
    return construir_parametros_response(
        content=contenido,
        status_code=200,
        headers=headers,
        media_type=media_type,
    )


def _resolver_archivo_estatico(ruta_relativa: str, directorio_base: Path) -> tuple[Path, str]:
    """Resuelve un archivo dentro de ``directorio_base`` bloqueando traversal y ocultos."""
    ruta_limpia = ruta_relativa.strip()
    if not ruta_limpia or "\x00" in ruta_limpia or "\\" in ruta_limpia:
        raise NoEncontradoError("El recurso estático solicitado no existe.")

    partes = ruta_limpia.split("/")
    if any(not parte or parte in {".", ".."} or parte.startswith(".") for parte in partes):
        raise NoEncontradoError("El recurso estático solicitado no existe.")

    raiz = directorio_base.resolve()
    candidato = (raiz / Path(*partes)).resolve()
    if not candidato.is_relative_to(raiz) or not candidato.is_file():
        raise NoEncontradoError("El recurso estático solicitado no existe.")

    media_type = MEDIA_TYPES_STATIC.get(candidato.suffix.lower())
    if media_type is None:
        raise NoEncontradoError("El recurso estático solicitado no existe.")
    return candidato, media_type


def _responder_archivo_fijo(
    directorio_base: Path,
    nombre_archivo: str,
    *,
    media_type: str,
    headers: Mapping[str, str] | None = None,
) -> Response:
    """Lee un archivo raíz del shell PWA y construye su respuesta HTTP."""
    archivo, _ = _resolver_archivo_estatico(nombre_archivo, directorio_base)
    params = construir_respuesta_recurso_pwa(
        contenido=archivo.read_bytes(),
        media_type=media_type,
        headers=headers,
    )
    return Response(**params)


def crear_router_pwa(*, directorio_static: Path = DIRECTORIO_STATIC) -> APIRouter:
    """Construye el router público que sirve la PWA estática, manifest.json y sw.js."""
    router = APIRouter(**construir_parametros_router(tags=["pwa"]))

    @router.get("/", include_in_schema=False, response_class=Response)
    def obtener_shell_html() -> Response:
        """Entrega el shell HTML móvil en español de finanzas_pwa."""
        return _responder_archivo_fijo(
            directorio_static,
            "index.html",
            media_type="text/html; charset=utf-8",
            headers={"Cache-Control": "no-cache"},
        )

    @router.get("/manifest.json", include_in_schema=False, response_class=Response)
    def obtener_manifest() -> Response:
        """Entrega el manifiesto PWA instalable con iconos locales bajo /static/."""
        return _responder_archivo_fijo(
            directorio_static,
            "manifest.json",
            media_type="application/manifest+json; charset=utf-8",
            headers={"Cache-Control": "no-cache"},
        )

    @router.get("/sw.js", include_in_schema=False, response_class=Response)
    def obtener_service_worker() -> Response:
        """Entrega el Service Worker básico que cachea únicamente el shell estático."""
        return _responder_archivo_fijo(
            directorio_static,
            "sw.js",
            media_type="application/javascript; charset=utf-8",
            headers={
                "Cache-Control": "no-cache",
                "Service-Worker-Allowed": "/",
            },
        )

    @router.get("/static/{ruta:path}", include_in_schema=False, response_class=Response)
    def obtener_asset_estatico(ruta: str) -> Response:
        """Entrega los assets estáticos locales (CSS, JS, Chart.js vendorizado e iconos)."""
        archivo, media_type = _resolver_archivo_estatico(ruta, directorio_static)
        params = construir_respuesta_recurso_pwa(
            contenido=archivo.read_bytes(),
            media_type=media_type,
            headers={"Cache-Control": "public, max-age=3600"},
        )
        return Response(**params)

    return router
