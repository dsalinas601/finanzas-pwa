"""Pruebas unitarias de configuración de entorno compartida para CLI y app (#7)."""

from pathlib import Path

import pytest

from finanzas_pwa.config import (
    DEFAULT_COOKIE_SECURE,
    DEFAULT_DATABASE_PATH,
    DEFAULT_LOG_LEVEL,
    DEFAULT_SESSION_DAYS,
    MIN_SECRET_KEY_LENGTH,
    ConfiguracionError,
    cargar_configuracion_app,
    cargar_configuracion_cli,
)


def test_config_cli_defaults_sin_secret_key_7(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifica defaults de configuración CLI sin exigir SECRET_KEY (#7)."""
    config = cargar_configuracion_cli({})

    assert config.database_path == Path(DEFAULT_DATABASE_PATH)
    assert config.log_level == DEFAULT_LOG_LEVEL
    assert config.directorio_backups == Path("./data/backups")

    monkeypatch.setenv("DATABASE_PATH", "./env_data/finanzas.db")
    monkeypatch.setenv("LOG_LEVEL", "ERROR")
    config_env = cargar_configuracion_cli()
    assert config_env.database_path == Path("./env_data/finanzas.db")
    assert config_env.log_level == "ERROR"


def test_config_cli_personalizada_y_validaciones_7(tmp_path: Path) -> None:
    """Verifica lectura personalizada y rechazo de valores inválidos en configuración CLI (#7)."""
    ruta_db = tmp_path / "custom" / "mi_finanzas.db"
    config = cargar_configuracion_cli(
        {
            "DATABASE_PATH": f"  {ruta_db}  ",
            "LOG_LEVEL": "debug",
        }
    )

    assert config.database_path == ruta_db
    assert config.log_level == "DEBUG"
    assert config.directorio_backups == ruta_db.parent / "backups"

    with pytest.raises(ConfiguracionError, match="DATABASE_PATH"):
        cargar_configuracion_cli({"DATABASE_PATH": "   "})

    with pytest.raises(ConfiguracionError, match="LOG_LEVEL"):
        cargar_configuracion_cli({"LOG_LEVEL": "TRACE"})


def test_config_app_defaults_y_validaciones_7() -> None:
    """Verifica las 5 variables de §6.8 y sus reglas estrictas en configuración de app (#7)."""
    secret_valido = "s" * MIN_SECRET_KEY_LENGTH
    config = cargar_configuracion_app({"SECRET_KEY": secret_valido})

    assert config.secret_key == secret_valido
    assert config.database_path == Path(DEFAULT_DATABASE_PATH)
    assert config.cookie_secure is DEFAULT_COOKIE_SECURE
    assert config.session_days == DEFAULT_SESSION_DAYS
    assert config.log_level == DEFAULT_LOG_LEVEL

    config_custom = cargar_configuracion_app(
        {
            "SECRET_KEY": secret_valido + "extra",
            "DATABASE_PATH": "/tmp/app.db",
            "COOKIE_SECURE": "true",
            "SESSION_DAYS": "45",
            "LOG_LEVEL": "warning",
        }
    )
    assert config_custom.cookie_secure is True
    assert config_custom.session_days == 45
    assert config_custom.log_level == "WARNING"
    assert config_custom.directorio_backups == Path("/tmp/backups")

    config_false = cargar_configuracion_app(
        {
            "SECRET_KEY": secret_valido,
            "COOKIE_SECURE": "false",
        }
    )
    assert config_false.cookie_secure is False

    with pytest.raises(ConfiguracionError, match="SECRET_KEY"):
        cargar_configuracion_app({})

    with pytest.raises(ConfiguracionError, match="32"):
        cargar_configuracion_app({"SECRET_KEY": "muy-corta"})

    with pytest.raises(ConfiguracionError, match="COOKIE_SECURE"):
        cargar_configuracion_app({"SECRET_KEY": secret_valido, "COOKIE_SECURE": "talvez"})

    with pytest.raises(ConfiguracionError, match="SESSION_DAYS"):
        cargar_configuracion_app({"SECRET_KEY": secret_valido, "SESSION_DAYS": "0"})

    with pytest.raises(ConfiguracionError, match="SESSION_DAYS"):
        cargar_configuracion_app({"SECRET_KEY": secret_valido, "SESSION_DAYS": "treinta"})
