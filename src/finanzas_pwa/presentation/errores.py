"""Manejador único de errores HTTP de finanzas_pwa (ARCHITECTURE_BRIEF §6.2).

Reemplaza el formato por defecto de FastAPI/Starlette por el contrato uniforme:
``{"error": "<codigo_snake_case>", "detalle": "<mensaje en español>", "campo": "<opcional>"}``.
"""

from collections.abc import Mapping, Sequence

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from finanzas_pwa.domain import (
    AutenticacionError,
    ConflictoError,
    DominioError,
    NoEncontradoError,
    RateLimitError,
    ValidacionDominioError,
)
from finanzas_pwa.presentation.constructores import construir_parametros_response
from finanzas_pwa.presentation.esquemas import ErrorResponse

_CODIGOS_POR_STATUS_HTTP: dict[int, str] = {
    400: "solicitud_invalida",
    401: "no_autenticado",
    403: "prohibido",
    404: "no_encontrado",
    405: "metodo_no_permitido",
    409: "conflicto",
    413: "payload_demasiado_grande",
    415: "tipo_contenido_no_soportado",
    422: "error_validacion",
    429: "demasiados_intentos",
}

_DETALLES_POR_STATUS_HTTP: dict[int, str] = {
    400: "La solicitud enviada no es válida.",
    401: "Se requiere iniciar sesión para acceder a este recurso.",
    403: "No tienes permisos para realizar esta acción.",
    404: "El recurso solicitado no existe.",
    405: "El método HTTP no está permitido para este recurso.",
    409: "La operación entra en conflicto con el estado actual del recurso.",
    413: "El tamaño del cuerpo de la solicitud supera el límite permitido.",
    415: "El tipo de contenido enviado no está soportado.",
    422: "Los datos enviados no superaron la validación.",
    429: "Demasiados intentos. Intenta nuevamente en unos minutos.",
}

_DETALLES_STARLETTE_INGLES: frozenset[str] = frozenset(
    {
        "Not Found",
        "Method Not Allowed",
        "Unauthorized",
        "Forbidden",
        "Bad Request",
        "Request Entity Too Large",
        "Content Too Large",
        "Unsupported Media Type",
        "Unprocessable Entity",
        "Unprocessable Content",
        "Too Many Requests",
    }
)

_PREFIJOS_LOC_IGNORADOS: frozenset[str] = frozenset({"body", "query", "path", "header", "cookie"})


def construir_respuesta_error(
    status_code: int,
    *,
    error: str,
    detalle: str,
    campo: str | None = None,
    headers: Mapping[str, str] | None = None,
) -> Response:
    """Construye una respuesta HTTP JSON conforme al formato único de error."""
    payload = ErrorResponse(error=error, detalle=detalle, campo=campo)
    params = construir_parametros_response(
        content=payload.model_dump_json(),
        status_code=status_code,
        headers=headers,
        media_type="application/json",
    )
    return Response(**params)


def mapear_excepcion_dominio(exc: DominioError) -> tuple[int, str, str, str | None]:
    """Traduce una excepción tipada de dominio a (status_code, error, detalle, campo)."""
    if isinstance(exc, AutenticacionError):
        status_code = 401
    elif isinstance(exc, NoEncontradoError):
        status_code = 404
    elif isinstance(exc, ConflictoError):
        status_code = 409
    elif isinstance(exc, RateLimitError):
        status_code = 429
    elif isinstance(exc, ValidacionDominioError):
        status_code = 422
    else:
        status_code = 422
    return status_code, exc.codigo, exc.detalle, exc.campo


def _extraer_campo_de_loc(loc: object) -> str | None:
    """Extrae un nombre de campo legible desde la tupla ``loc`` de Pydantic/FastAPI."""
    if not isinstance(loc, Sequence) or isinstance(loc, (str, bytes)):
        return None
    segmentos = [str(item) for item in loc]
    if not segmentos:
        return None
    if segmentos[0] in _PREFIJOS_LOC_IGNORADOS:
        segmentos = segmentos[1:]
    if not segmentos:
        return None
    return ".".join(segmentos)


def _traducir_error_validacion(primer_error: Mapping[str, object], campo: str | None) -> str:
    """Normaliza un error de RequestValidationError a un mensaje claro en español."""
    tipo = str(primer_error.get("type", ""))
    msg_crudo = str(primer_error.get("msg", "")).strip()
    etiqueta = f"'{campo}'" if campo else "enviado"

    if tipo == "json_invalid":
        return "El cuerpo JSON enviado no es válido."
    if tipo == "missing":
        return f"El campo {etiqueta} es obligatorio."
    if tipo == "extra_forbidden":
        return f"El campo {etiqueta} no está permitido."
    if tipo == "string_type":
        return f"El campo {etiqueta} debe ser texto."
    if tipo in {"int_parsing", "int_type"}:
        return f"El campo {etiqueta} debe ser un número entero."
    if tipo in {"bool_parsing", "bool_type"}:
        return f"El campo {etiqueta} debe ser booleano."
    if tipo == "string_too_short":
        return f"El campo {etiqueta} es demasiado corto o está vacío."
    if tipo == "string_too_long":
        return f"El campo {etiqueta} supera la longitud máxima permitida."
    if tipo == "greater_than_equal":
        return f"El campo {etiqueta} está por debajo del valor mínimo permitido."
    if tipo == "less_than_equal":
        return f"El campo {etiqueta} supera el valor máximo permitido."
    if tipo == "too_long":
        return f"El campo {etiqueta} supera la cantidad máxima permitida."
    if tipo == "list_type":
        return f"El campo {etiqueta} debe ser una lista."
    if tipo == "enum":
        return f"El valor enviado no pertenece al catálogo permitido para {etiqueta}."
    if tipo in {"date_from_datetime_parsing", "date_parsing", "date_type"}:
        return f"El campo {etiqueta} debe ser una fecha válida en formato YYYY-MM-DD."
    if tipo == "value_error" and msg_crudo.startswith("Value error, "):
        return msg_crudo.removeprefix("Value error, ").strip()
    if msg_crudo:
        return msg_crudo
    return _DETALLES_POR_STATUS_HTTP[422]


def registrar_manejadores_errores(app: FastAPI) -> None:
    """Registra los manejadores globales únicos de errores HTTP sobre la aplicación FastAPI."""

    @app.exception_handler(DominioError)
    async def manejar_error_dominio(_request: Request, exc: DominioError) -> Response:
        status_code, codigo, detalle, campo = mapear_excepcion_dominio(exc)
        return construir_respuesta_error(
            status_code,
            error=codigo,
            detalle=detalle,
            campo=campo,
        )

    @app.exception_handler(RequestValidationError)
    async def manejar_error_validacion(
        _request: Request,
        exc: RequestValidationError,
    ) -> Response:
        errores = exc.errors()
        campo: str | None = None
        detalle = _DETALLES_POR_STATUS_HTTP[422]
        if errores:
            primero = errores[0]
            if isinstance(primero, Mapping):
                campo = _extraer_campo_de_loc(primero.get("loc"))
                detalle = _traducir_error_validacion(primero, campo)
        return construir_respuesta_error(
            422,
            error="error_validacion",
            detalle=detalle,
            campo=campo,
        )

    @app.exception_handler(StarletteHTTPException)
    async def manejar_http_exception(
        _request: Request,
        exc: StarletteHTTPException,
    ) -> Response:
        status_code = exc.status_code
        codigo = _CODIGOS_POR_STATUS_HTTP.get(status_code, "error_http")
        detalle_default = _DETALLES_POR_STATUS_HTTP.get(
            status_code,
            "Ocurrió un error al procesar la solicitud.",
        )
        detail_crudo = exc.detail
        if (
            isinstance(detail_crudo, str)
            and detail_crudo.strip()
            and detail_crudo not in _DETALLES_STARLETTE_INGLES
        ):
            detalle = detail_crudo.strip()
        else:
            detalle = detalle_default

        return construir_respuesta_error(
            status_code,
            error=codigo,
            detalle=detalle,
            campo=None,
            headers=exc.headers,
        )
