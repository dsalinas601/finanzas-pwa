"""Middleware de sesión deslizante y gestión de cookies HTTP para rutas /api/*."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

from fastapi import FastAPI, Request, Response

from finanzas_pwa.application import AutenticarUsuario
from finanzas_pwa.domain import AutenticacionError, Usuario
from finanzas_pwa.presentation.errores import construir_respuesta_error

NOMBRE_COOKIE_SESION = "finanzas_session"
SEGUNDOS_POR_DIA = 86_400
SAMESITE_COOKIE: Literal["lax"] = "lax"
RUTAS_API_PUBLICAS: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/api/health"),
        ("POST", "/api/auth/login"),
    }
)


@dataclass(frozen=True, slots=True)
class ConfiguracionSesionHttp:
    """Parámetros HTTP de la cookie de sesión deslizante."""

    cookie_secure: bool
    session_days: int
    nombre_cookie: str = NOMBRE_COOKIE_SESION

    def __post_init__(self) -> None:
        if (
            isinstance(self.session_days, bool)
            or not isinstance(self.session_days, int)
            or self.session_days < 1
        ):
            raise ValueError("El parámetro 'session_days' debe ser un entero >= 1.")
        if not self.nombre_cookie.strip():
            raise ValueError("El nombre de la cookie de sesión no puede estar vacío.")

    @property
    def max_age_segundos(self) -> int:
        """Duración de la cookie de sesión en segundos (session_days * 86400)."""
        return self.session_days * SEGUNDOS_POR_DIA


def es_ruta_api_protegida(metodo: str, ruta: str) -> bool:
    """Determina si una solicitud bajo /api/* exige cookie de sesión válida."""
    if ruta != "/api" and not ruta.startswith("/api/"):
        return False
    return (metodo.upper(), ruta) not in RUTAS_API_PUBLICAS


def establecer_cookie_sesion(
    response: Response,
    token: str,
    config: ConfiguracionSesionHttp,
) -> None:
    """Escribe la cookie de sesión firmada con HttpOnly, SameSite=Lax, Secure y Max-Age."""
    response.set_cookie(
        key=config.nombre_cookie,
        value=token,
        max_age=config.max_age_segundos,
        path="/",
        secure=config.cookie_secure,
        httponly=True,
        samesite=SAMESITE_COOKIE,
    )


def eliminar_cookie_sesion(
    response: Response,
    config: ConfiguracionSesionHttp,
) -> None:
    """Invalida y borra la cookie de sesión en el navegador cliente."""
    response.delete_cookie(
        key=config.nombre_cookie,
        path="/",
        secure=config.cookie_secure,
        httponly=True,
        samesite=SAMESITE_COOKIE,
    )


def obtener_usuario_actual(request: Request) -> Usuario:
    """Dependencia FastAPI que entrega el Usuario autenticado validado por el middleware."""
    usuario = getattr(request.state, "usuario_actual", None)
    if not isinstance(usuario, Usuario):
        raise AutenticacionError("Se requiere iniciar sesión para acceder a este recurso.")
    return usuario


def registrar_middleware_sesion(
    app: FastAPI,
    *,
    autenticar_usuario: AutenticarUsuario,
    config_sesion: ConfiguracionSesionHttp,
) -> None:
    """Protege todas las rutas privadas /api/* y renueva la cookie en actividad autenticada."""

    @app.middleware("http")
    async def middleware_sesion_deslizante(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if not es_ruta_api_protegida(request.method, request.url.path):
            return await call_next(request)

        token = request.cookies.get(config_sesion.nombre_cookie)
        if not token:
            return construir_respuesta_error(
                401,
                error="no_autenticado",
                detalle="Se requiere iniciar sesión para acceder a este recurso.",
                campo=None,
            )

        try:
            resultado = autenticar_usuario.validar_y_renovar_sesion(token)
        except AutenticacionError as err:
            return construir_respuesta_error(
                401,
                error=err.codigo,
                detalle=err.detalle,
                campo=err.campo,
            )

        request.state.usuario_actual = resultado.usuario
        request.state.omitir_renovacion_cookie = False

        response = await call_next(request)
        if (
            not getattr(request.state, "omitir_renovacion_cookie", False)
            and 200 <= response.status_code < 400
        ):
            establecer_cookie_sesion(response, resultado.token, config_sesion)
        return response
