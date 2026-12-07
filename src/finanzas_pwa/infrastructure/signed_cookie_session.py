"""Adaptador de tokens de sesión firmados y deslizantes sobre itsdangerous==2.2.0."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Required, TypedDict

from itsdangerous import (
    BadSignature,
    SignatureExpired,
    TimestampSigner,
    URLSafeTimedSerializer,
)

MIN_SECRET_KEY_LENGTH = 32
DEFAULT_SESSION_DAYS = 30
SEGUNDOS_POR_DIA = 86_400
DEFAULT_SESSION_SALT = "finanzas_pwa.session.v1"


class SerializerParams(TypedDict, total=False):
    """Parámetros tipados para construir itsdangerous.URLSafeTimedSerializer."""

    secret_key: Required[str]
    salt: Required[str]
    signer: type[TimestampSigner]


def _crear_signer_con_reloj(reloj_utc: Callable[[], datetime]) -> type[TimestampSigner]:
    """Construye un TimestampSigner respaldado por un reloj UTC inyectado."""

    class _RelojTimestampSigner(TimestampSigner):
        def get_timestamp(self) -> int:
            return int(reloj_utc().astimezone(UTC).timestamp())

    return _RelojTimestampSigner


def construir_parametros_serializer(
    secret_key: str,
    *,
    salt: str = DEFAULT_SESSION_SALT,
    signer: type[TimestampSigner] | None = None,
) -> SerializerParams:
    """Construye y valida de forma pura los parámetros de URLSafeTimedSerializer."""
    if len(secret_key.strip()) < MIN_SECRET_KEY_LENGTH:
        raise ValueError(f"SECRET_KEY debe tener al menos {MIN_SECRET_KEY_LENGTH} caracteres.")
    if not salt.strip():
        raise ValueError("El parámetro 'salt' de sesión no puede estar vacío.")

    parametros: SerializerParams = {
        "secret_key": secret_key,
        "salt": salt,
    }
    if signer is not None:
        parametros["signer"] = signer
    return parametros


class SignedCookieSessionAdapter:
    """Implementación de SessionTokenPort con firma HMAC, expiración y renovación deslizante."""

    def __init__(
        self,
        secret_key: str,
        *,
        session_days: int = DEFAULT_SESSION_DAYS,
        salt: str = DEFAULT_SESSION_SALT,
        reloj_utc: Callable[[], datetime] | None = None,
    ) -> None:
        if isinstance(session_days, bool) or not isinstance(session_days, int) or session_days < 1:
            raise ValueError("El parámetro 'session_days' debe ser un entero >= 1.")

        signer_personalizado = _crear_signer_con_reloj(reloj_utc) if reloj_utc is not None else None
        self._session_days = session_days
        self._max_age_seconds = session_days * SEGUNDOS_POR_DIA
        self._parametros = construir_parametros_serializer(
            secret_key,
            salt=salt,
            signer=signer_personalizado,
        )
        self._serializer = URLSafeTimedSerializer(**self._parametros)

    @property
    def session_days(self) -> int:
        """Duración configurada de la sesión en días."""
        return self._session_days

    @property
    def max_age_seconds(self) -> int:
        """Duración máxima de validez del token en segundos (session_days * 86400)."""
        return self._max_age_seconds

    @property
    def parametros(self) -> SerializerParams:
        """Retorna una copia de los parámetros efectivos aplicados a URLSafeTimedSerializer."""
        copia: SerializerParams = {
            "secret_key": self._parametros["secret_key"],
            "salt": self._parametros["salt"],
        }
        if "signer" in self._parametros:
            copia["signer"] = self._parametros["signer"]
        return copia

    def emitir(self, usuario_id: int) -> str:
        """Emite un token firmado con marca de tiempo para el usuario_id indicado."""
        if isinstance(usuario_id, bool) or not isinstance(usuario_id, int) or usuario_id < 1:
            raise ValueError("El parámetro 'usuario_id' debe ser un entero positivo.")
        return self._serializer.dumps({"uid": usuario_id})

    def validar(self, token: str) -> int | None:
        """Valida firma y expiración (max_age); retorna usuario_id o None si es inválido."""
        if not token:
            return None
        try:
            payload: object = self._serializer.loads(token, max_age=self._max_age_seconds)
        except (SignatureExpired, BadSignature):
            return None

        if not isinstance(payload, dict):
            return None

        usuario_id: object = payload.get("uid")
        if isinstance(usuario_id, bool) or not isinstance(usuario_id, int) or usuario_id < 1:
            return None
        return usuario_id

    def renovar(self, token: str) -> str | None:
        """Valida el token y emite uno nuevo con marca de tiempo actualizada (sesión deslizante)."""
        usuario_id = self.validar(token)
        if usuario_id is None:
            return None
        return self.emitir(usuario_id)
