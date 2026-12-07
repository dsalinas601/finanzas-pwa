"""Esquemas Pydantic HTTP del núcleo API (errores, salud y autenticación).

Concentra las opciones de ``Field``, ``ConfigDict`` y ``field_validator`` verificadas
contra ``docs/deps/raw/pydantic.txt`` exclusivamente dentro de ``presentation/``.
"""

from collections.abc import Callable
from typing import Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field, field_validator

from finanzas_pwa.domain import Usuario

CONFIG_HTTP_ESTRICTO = ConfigDict(extra="forbid")

MODO_VALIDATOR_AFTER: Literal["after"] = "after"


class FieldParams(TypedDict, total=False):
    """Parámetros verificados para ``pydantic.Field``."""

    default: object
    default_factory: Callable[[], object]
    min_length: int
    max_length: int
    ge: int
    le: int
    description: str
    strict: bool


class FieldValidatorParams(TypedDict, total=False):
    """Parámetros verificados para ``pydantic.field_validator``."""

    mode: Literal["before", "after", "wrap", "plain"]
    check_fields: bool | None


_SIN_DEFAULT = object()


def construir_parametros_field(
    *,
    default: object = _SIN_DEFAULT,
    default_factory: Callable[[], object] | None = None,
    min_length: int | None = None,
    max_length: int | None = None,
    ge: int | None = None,
    le: int | None = None,
    description: str | None = None,
    strict: bool | None = None,
) -> FieldParams:
    """Construye de forma pura los kwargs permitidos para ``pydantic.Field``."""
    params: FieldParams = {}
    if default is not _SIN_DEFAULT:
        params["default"] = default
    if default_factory is not None:
        params["default_factory"] = default_factory
    if min_length is not None:
        params["min_length"] = min_length
    if max_length is not None:
        params["max_length"] = max_length
    if ge is not None:
        params["ge"] = ge
    if le is not None:
        params["le"] = le
    if description is not None:
        params["description"] = description
    if strict is not None:
        params["strict"] = strict
    return params


def construir_parametros_field_validator(
    *,
    mode: Literal["before", "after", "wrap", "plain"] = "after",
    check_fields: bool | None = True,
) -> FieldValidatorParams:
    """Construye de forma pura los kwargs permitidos para ``pydantic.field_validator``."""
    return {
        "mode": mode,
        "check_fields": check_fields,
    }


ESPECIFICACIONES_FIELD_NUCLEO: dict[str, FieldParams] = {
    "error": construir_parametros_field(
        min_length=1,
        max_length=80,
        description="Código de error estable en snake_case.",
    ),
    "detalle": construir_parametros_field(
        min_length=1,
        max_length=500,
        description="Descripción clara del error en español.",
    ),
    "campo": construir_parametros_field(
        default=None,
        description="Nombre del campo asociado al error, si aplica.",
    ),
    "status": construir_parametros_field(
        default="ok",
        description="Estado operativo de la respuesta.",
    ),
    "username": construir_parametros_field(
        min_length=1,
        max_length=64,
        description="Nombre de usuario autorizado.",
    ),
    "password": construir_parametros_field(
        min_length=1,
        max_length=256,
        description="Contraseña del usuario.",
    ),
    "usuario_id": construir_parametros_field(
        ge=1,
        description="Identificador numérico del usuario autenticado.",
    ),
    "nombre_visible": construir_parametros_field(
        min_length=1,
        max_length=80,
        description="Nombre visible del usuario.",
    ),
}

ESPECIFICACION_VALIDATOR_NUCLEO: FieldValidatorParams = construir_parametros_field_validator(
    mode=MODO_VALIDATOR_AFTER,
    check_fields=True,
)


class ErrorResponse(BaseModel):
    """Formato único de error HTTP de finanzas_pwa (ARCHITECTURE_BRIEF §6.2)."""

    model_config = CONFIG_HTTP_ESTRICTO

    error: str = Field(
        min_length=1,
        max_length=80,
        description="Código de error estable en snake_case.",
    )
    detalle: str = Field(
        min_length=1,
        max_length=500,
        description="Descripción clara del error en español.",
    )
    campo: str | None = Field(
        default=None,
        description="Nombre del campo asociado al error, si aplica.",
    )


class HealthResponse(BaseModel):
    """Respuesta pública del endpoint de salud GET /api/health."""

    model_config = CONFIG_HTTP_ESTRICTO

    status: Literal["ok"] = Field(
        default="ok",
        description="Estado operativo de la respuesta.",
    )


class LogoutResponse(BaseModel):
    """Respuesta del endpoint de cierre de sesión POST /api/auth/logout."""

    model_config = CONFIG_HTTP_ESTRICTO

    status: Literal["ok"] = Field(
        default="ok",
        description="Estado operativo de la respuesta.",
    )


class LoginRequest(BaseModel):
    """Payload JSON para iniciar sesión en POST /api/auth/login."""

    model_config = CONFIG_HTTP_ESTRICTO

    username: str = Field(
        min_length=1,
        max_length=64,
        description="Nombre de usuario autorizado.",
    )
    password: str = Field(
        min_length=1,
        max_length=256,
        description="Contraseña del usuario.",
    )

    @field_validator("username", mode=MODO_VALIDATOR_AFTER, check_fields=True)
    @classmethod
    def validar_username_no_vacio(cls, valor: str) -> str:
        """Recorta espacios laterales y rechaza nombres de usuario vacíos."""
        limpio = valor.strip()
        if not limpio:
            raise ValueError("El nombre de usuario es obligatorio.")
        return limpio

    @field_validator("password", mode=MODO_VALIDATOR_AFTER, check_fields=True)
    @classmethod
    def validar_password_no_vacia(cls, valor: str) -> str:
        """Rechaza contraseñas vacías o compuestas únicamente por espacios."""
        if not valor.strip():
            raise ValueError("La contraseña es obligatoria.")
        return valor


class UsuarioResponse(BaseModel):
    """Representación pública segura del usuario autenticado (sin password_hash)."""

    model_config = CONFIG_HTTP_ESTRICTO

    id: int = Field(
        ge=1,
        description="Identificador numérico del usuario autenticado.",
    )
    username: str = Field(
        min_length=1,
        max_length=64,
        description="Nombre de usuario autorizado.",
    )
    nombre_visible: str = Field(
        min_length=1,
        max_length=80,
        description="Nombre visible del usuario.",
    )

    @classmethod
    def desde_entidad(cls, usuario: Usuario) -> "UsuarioResponse":
        """Proyecta una entidad Usuario del dominio omitiendo credenciales internas."""
        if usuario.id is None:
            raise ValueError("La entidad Usuario debe tener 'id' asignado para serializarse.")
        return cls(
            id=usuario.id,
            username=usuario.username,
            nombre_visible=usuario.nombre_visible,
        )
