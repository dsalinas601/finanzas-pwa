"""Caso de uso AutenticarUsuario: login con rate limiting y sesión deslizante."""

from dataclasses import dataclass

from finanzas_pwa.application.puertos import (
    LoginRateLimiterPort,
    PasswordHasherPort,
    SessionTokenPort,
    UsuarioRepositoryPort,
)
from finanzas_pwa.domain import (
    AutenticacionError,
    RateLimitError,
    Usuario,
    ValidacionDominioError,
)


@dataclass(frozen=True)
class ResultadoAutenticacion:
    """Resultado de inicio o renovación deslizante de una sesión autenticada."""

    usuario: Usuario
    token: str


class AutenticarUsuario:
    """Orquesta autenticación segura, protección contra fuerza bruta y renovación deslizante."""

    def __init__(
        self,
        usuario_repo: UsuarioRepositoryPort,
        password_hasher: PasswordHasherPort,
        session_tokens: SessionTokenPort,
        rate_limiter: LoginRateLimiterPort,
    ) -> None:
        self._usuario_repo = usuario_repo
        self._password_hasher = password_hasher
        self._session_tokens = session_tokens
        self._rate_limiter = rate_limiter

    def iniciar_sesion(self, username: str, password: str) -> ResultadoAutenticacion:
        """Valida credenciales respetando el límite de fuerza bruta y emite un token de sesión."""
        if not isinstance(username, str) or not username.strip():
            raise ValidacionDominioError(
                "El nombre de usuario es obligatorio.",
                campo="username",
            )
        if not isinstance(password, str):
            raise ValidacionDominioError(
                "La contraseña debe ser texto.",
                campo="password",
            )

        username_normalizado = username.strip().lower()
        if self._rate_limiter.esta_bloqueado(username_normalizado):
            raise RateLimitError(
                "Demasiados intentos fallidos de inicio de sesión. "
                "Intenta nuevamente en unos minutos.",
                campo="username",
            )

        usuario = self._usuario_repo.obtener_por_username(username_normalizado)
        credenciales_validas = (
            usuario is not None
            and usuario.activo
            and usuario.id is not None
            and bool(password)
            and self._password_hasher.verificar(usuario.password_hash, password)
        )
        if not credenciales_validas or usuario is None or usuario.id is None:
            self._rate_limiter.registrar_fallo(username_normalizado)
            raise AutenticacionError("Credenciales inválidas o usuario inactivo.")

        self._rate_limiter.reiniciar(username_normalizado)
        token = self._session_tokens.emitir(usuario.id)
        return ResultadoAutenticacion(usuario=usuario, token=token)

    def validar_y_renovar_sesion(self, token: str) -> ResultadoAutenticacion:
        """Valida un token de sesión activo, verifica usuario vigente y renueva el token."""
        if not isinstance(token, str) or not token.strip():
            raise AutenticacionError("La sesión no es válida o ha expirado.")

        usuario_id = self._session_tokens.validar(token)
        if usuario_id is None:
            raise AutenticacionError("La sesión no es válida o ha expirado.")

        usuario = self._usuario_repo.obtener_por_id(usuario_id)
        if usuario is None or not usuario.activo:
            raise AutenticacionError("La sesión corresponde a un usuario inexistente o inactivo.")

        token_renovado = self._session_tokens.renovar(token)
        if token_renovado is None:
            raise AutenticacionError("No fue posible renovar la sesión activa.")

        return ResultadoAutenticacion(usuario=usuario, token=token_renovado)
