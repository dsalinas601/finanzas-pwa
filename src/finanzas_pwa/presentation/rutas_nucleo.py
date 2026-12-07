"""Routers del núcleo API: salud pública (/api/health) y autenticación (/api/auth/*)."""

from collections.abc import Callable, Mapping
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from finanzas_pwa.application import AutenticarUsuario
from finanzas_pwa.domain import AutenticacionError, RateLimitError, Usuario
from finanzas_pwa.presentation.constructores import construir_parametros_router
from finanzas_pwa.presentation.esquemas import (
    HealthResponse,
    LoginRequest,
    LogoutResponse,
    UsuarioResponse,
)
from finanzas_pwa.presentation.sesion import (
    ConfiguracionSesionHttp,
    eliminar_cookie_sesion,
    establecer_cookie_sesion,
    obtener_usuario_actual,
)

EmitirEventoFn = Callable[
    [str, str, int | None, int | None, Mapping[str, object] | None],
    None,
]


def _registrar_evento_si_disponible(
    emitir_evento: EmitirEventoFn | None,
    evento: str,
    *,
    nivel: str = "INFO",
    usuario_id: int | None = None,
    gasto_id: int | None = None,
    detalles: Mapping[str, object] | None = None,
) -> None:
    """Invoca el callback de auditoría JSON si fue configurado desde la raíz de composición."""
    if emitir_evento is not None:
        emitir_evento(evento, nivel, usuario_id, gasto_id, detalles)


def crear_router_health() -> APIRouter:
    """Construye el router público de salud (GET /api/health)."""
    router = APIRouter(**construir_parametros_router(prefix="/api", tags=["salud"]))

    @router.get("/health", response_model=HealthResponse)
    def obtener_salud() -> HealthResponse:
        """Retorna el estado operativo del servicio sin requerir cookie de sesión."""
        return HealthResponse(status="ok")

    return router


def crear_router_auth(
    *,
    autenticar_usuario: AutenticarUsuario,
    config_sesion: ConfiguracionSesionHttp,
    emitir_evento: EmitirEventoFn | None = None,
) -> APIRouter:
    """Construye el router de autenticación (/api/auth/login, /logout y /me)."""
    router = APIRouter(
        **construir_parametros_router(prefix="/api/auth", tags=["autenticacion"]),
    )

    @router.post("/login", response_model=UsuarioResponse)
    def iniciar_sesion(payload: LoginRequest, response: Response) -> UsuarioResponse:
        """Autentica al usuario, establece la cookie firmada y emite evento de auditoría."""
        username_norm = payload.username.strip().lower()
        try:
            resultado = autenticar_usuario.iniciar_sesion(payload.username, payload.password)
        except RateLimitError:
            _registrar_evento_si_disponible(
                emitir_evento,
                "login_rate_limited",
                nivel="WARNING",
                detalles={"username": username_norm},
            )
            raise
        except AutenticacionError:
            _registrar_evento_si_disponible(
                emitir_evento,
                "login_fail",
                nivel="WARNING",
                detalles={"username": username_norm},
            )
            raise

        establecer_cookie_sesion(response, resultado.token, config_sesion)
        _registrar_evento_si_disponible(
            emitir_evento,
            "login_ok",
            nivel="INFO",
            usuario_id=resultado.usuario.id,
            detalles={"username": resultado.usuario.username},
        )
        return UsuarioResponse.desde_entidad(resultado.usuario)

    @router.post("/logout", response_model=LogoutResponse)
    def cerrar_sesion(
        request: Request,
        response: Response,
        usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> LogoutResponse:
        """Invalida/borra la cookie de sesión del cliente y registra el evento logout."""
        request.state.omitir_renovacion_cookie = True
        eliminar_cookie_sesion(response, config_sesion)
        _registrar_evento_si_disponible(
            emitir_evento,
            "logout",
            nivel="INFO",
            usuario_id=usuario.id,
            detalles={"username": usuario.username},
        )
        return LogoutResponse(status="ok")

    @router.get("/me", response_model=UsuarioResponse)
    def obtener_perfil_actual(
        usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> UsuarioResponse:
        """Retorna la identidad pública del usuario autenticado (la cookie se renueva)."""
        return UsuarioResponse.desde_entidad(usuario)

    return router
