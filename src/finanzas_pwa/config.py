"""Lectura y validación estricta de configuración por variables de entorno.

Invocable exclusivamente desde las raíces de composición (``main.py`` y ``cli.py``).
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DATABASE_PATH = "./data/finanzas.db"
DEFAULT_COOKIE_SECURE = False
DEFAULT_SESSION_DAYS = 30
DEFAULT_LOG_LEVEL = "INFO"
MIN_SECRET_KEY_LENGTH = 32
NIVELES_LOG_PERMITIDOS: frozenset[str] = frozenset({"DEBUG", "INFO", "WARNING", "ERROR"})
_VALORES_TRUE: frozenset[str] = frozenset({"true", "1", "yes", "si", "sí"})
_VALORES_FALSE: frozenset[str] = frozenset({"false", "0", "no"})


class ConfiguracionError(ValueError):
    """Error lanzado ante variables de entorno faltantes o inválidas."""


@dataclass(frozen=True, slots=True)
class ConfiguracionCli:
    """Configuración requerida por los comandos locales de administración CLI."""

    database_path: Path
    log_level: str

    @property
    def directorio_backups(self) -> Path:
        """Directorio de respaldos ubicado junto a la base de datos SQLite."""
        return self.database_path.parent / "backups"


@dataclass(frozen=True, slots=True)
class ConfiguracionApp:
    """Configuración completa de la aplicación web/API según ARCHITECTURE_BRIEF §6.8."""

    secret_key: str
    database_path: Path
    cookie_secure: bool
    session_days: int
    log_level: str

    @property
    def directorio_backups(self) -> Path:
        """Directorio de respaldos ubicado junto a la base de datos SQLite."""
        return self.database_path.parent / "backups"


def _resolver_entorno(env: Mapping[str, str] | None) -> Mapping[str, str]:
    return os.environ if env is None else env


def _leer_database_path(entorno: Mapping[str, str]) -> Path:
    valor = entorno.get("DATABASE_PATH", DEFAULT_DATABASE_PATH)
    limpio = valor.strip()
    if not limpio:
        raise ConfiguracionError("La variable DATABASE_PATH no puede estar vacía.")
    return Path(limpio)


def _leer_log_level(entorno: Mapping[str, str]) -> str:
    valor = entorno.get("LOG_LEVEL", DEFAULT_LOG_LEVEL)
    nivel = valor.strip().upper()
    if nivel not in NIVELES_LOG_PERMITIDOS:
        permitidos = ", ".join(sorted(NIVELES_LOG_PERMITIDOS))
        raise ConfiguracionError(
            f"La variable LOG_LEVEL tiene un valor inválido ('{valor}'). "
            f"Valores permitidos: {permitidos}."
        )
    return nivel


def _leer_secret_key(entorno: Mapping[str, str]) -> str:
    valor = entorno.get("SECRET_KEY", "").strip()
    if not valor:
        raise ConfiguracionError(
            "La variable obligatoria SECRET_KEY no está definida o está vacía."
        )
    if len(valor) < MIN_SECRET_KEY_LENGTH:
        raise ConfiguracionError(
            f"La variable SECRET_KEY debe tener al menos {MIN_SECRET_KEY_LENGTH} caracteres."
        )
    return valor


def _leer_cookie_secure(entorno: Mapping[str, str]) -> bool:
    valor = entorno.get("COOKIE_SECURE")
    if valor is None:
        return DEFAULT_COOKIE_SECURE
    normalizado = valor.strip().lower()
    if normalizado in _VALORES_TRUE:
        return True
    if normalizado in _VALORES_FALSE:
        return False
    raise ConfiguracionError(
        f"La variable COOKIE_SECURE debe ser booleana ('true' o 'false'); recibido: '{valor}'."
    )


def _leer_session_days(entorno: Mapping[str, str]) -> int:
    valor = entorno.get("SESSION_DAYS")
    if valor is None:
        return DEFAULT_SESSION_DAYS
    limpio = valor.strip()
    try:
        dias = int(limpio)
    except ValueError as err:
        raise ConfiguracionError(
            f"La variable SESSION_DAYS debe ser un entero >= 1; recibido: '{valor}'."
        ) from err
    if dias < 1:
        raise ConfiguracionError(
            f"La variable SESSION_DAYS debe ser un entero >= 1; recibido: {dias}."
        )
    return dias


def cargar_configuracion_cli(env: Mapping[str, str] | None = None) -> ConfiguracionCli:
    """Carga DATABASE_PATH y LOG_LEVEL para el CLI local sin exigir SECRET_KEY."""
    entorno = _resolver_entorno(env)
    return ConfiguracionCli(
        database_path=_leer_database_path(entorno),
        log_level=_leer_log_level(entorno),
    )


def cargar_configuracion_app(env: Mapping[str, str] | None = None) -> ConfiguracionApp:
    """Carga y valida las 5 variables de entorno requeridas por la aplicación HTTP."""
    entorno = _resolver_entorno(env)
    return ConfiguracionApp(
        secret_key=_leer_secret_key(entorno),
        database_path=_leer_database_path(entorno),
        cookie_secure=_leer_cookie_secure(entorno),
        session_days=_leer_session_days(entorno),
        log_level=_leer_log_level(entorno),
    )
