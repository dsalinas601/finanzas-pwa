"""Pruebas de raíz de composición HTTP main.py y contract test real de uvicorn (#8)."""

import io
import re
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import finanzas_pwa.main as main_module
from finanzas_pwa.config import (
    DEFAULT_COOKIE_SECURE,
    DEFAULT_DATABASE_PATH,
    DEFAULT_LOG_LEVEL,
    DEFAULT_SESSION_DAYS,
    ConfiguracionError,
    cargar_configuracion_app,
)
from finanzas_pwa.main import (
    DEFAULT_UVICORN_APP,
    construir_comando_uvicorn,
    crear_app_desde_entorno,
)

SECRET_KEY_VALIDA = "clave-secreta-de-prueba-con-mas-de-32-caracteres"


def test_main_configuracion_falla_sin_secret_key_o_invalida_y_aplica_defaults_8(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Falla si falta SECRET_KEY, tiene < 32 chars o SESSION_DAYS < 1; aplica defaults (#8)."""
    with pytest.raises(ConfiguracionError, match="SECRET_KEY"):
        crear_app_desde_entorno({})

    with pytest.raises(ConfiguracionError, match="32"):
        crear_app_desde_entorno({"SECRET_KEY": "corta-menos-32"})

    with pytest.raises(ConfiguracionError, match="SESSION_DAYS"):
        crear_app_desde_entorno({"SECRET_KEY": SECRET_KEY_VALIDA, "SESSION_DAYS": "0"})

    config_defaults = cargar_configuracion_app({"SECRET_KEY": SECRET_KEY_VALIDA})
    assert config_defaults.database_path == Path(DEFAULT_DATABASE_PATH)
    assert config_defaults.cookie_secure is DEFAULT_COOKIE_SECURE
    assert config_defaults.session_days == DEFAULT_SESSION_DAYS
    assert config_defaults.log_level == DEFAULT_LOG_LEVEL

    # Acceso PEP 562 a main.app sin SECRET_KEY falla inmediatamente al arrancar
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(ConfiguracionError, match="SECRET_KEY"):
        _ = main_module.app

    # Acceso a atributo inexistente dispara AttributeError estándar
    with pytest.raises(AttributeError):
        _ = main_module.atributo_inexistente_xyz


def test_main_pep562_app_y_lifespan_inicializa_sqlite_8(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Acceder a main.app con entorno válido retorna FastAPI y lifespan inicializa SQLite (#8)."""
    ruta_db = tmp_path / "subdir" / "finanzas.db"
    monkeypatch.setenv("SECRET_KEY", SECRET_KEY_VALIDA)
    monkeypatch.setenv("DATABASE_PATH", str(ruta_db))
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("SESSION_DAYS", "30")
    monkeypatch.setenv("LOG_LEVEL", "INFO")

    app = main_module.app
    assert isinstance(app, FastAPI)
    assert not ruta_db.exists()

    with TestClient(app) as client:
        assert ruta_db.exists()
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


def test_main_crear_app_desde_entorno_inyecta_todos_los_servicios_8(tmp_path: Path) -> None:
    """Verifica que la composición en main.py cablea todos los casos de uso de application/ (#8)."""
    ruta_db = tmp_path / "wired.db"
    app = crear_app_desde_entorno(
        {
            "SECRET_KEY": SECRET_KEY_VALIDA,
            "DATABASE_PATH": str(ruta_db),
        },
        stream_logs=io.StringIO(),
    )

    servicios = app.state.servicios
    assert servicios.autenticar_usuario is not None
    assert servicios.registrar_gasto is not None
    assert servicios.consultar_analitica is not None
    assert servicios.exportar_reporte is not None
    assert servicios.gestionar_etiquetas is not None
    assert servicios.gestionar_plantillas is not None
    assert servicios.emitir_evento is not None


def test_contract_comando_uvicorn_contra_uvicorn_help_real_8() -> None:
    """Valida flags y valores de construir_comando_uvicorn contra uvicorn --help real (#8)."""
    uvicorn_exe = Path(sys.executable).parent / "uvicorn.exe"
    if not uvicorn_exe.exists():
        uvicorn_exe = Path(sys.executable).parent / "uvicorn"
    assert uvicorn_exe.exists(), f"No se encontró binario uvicorn junto a {sys.executable}"

    resultado = subprocess.run(
        [str(uvicorn_exe), "--help"],
        capture_output=True,
        text=True,
        check=True,
        encoding="utf-8",
    )
    ayuda = resultado.stdout
    flags_disponibles = set(re.findall(r"--[a-z0-9-]+", ayuda))

    comando_base = construir_comando_uvicorn()
    assert comando_base[0] == "uvicorn"
    assert comando_base[-1] == DEFAULT_UVICORN_APP

    comando_completo = construir_comando_uvicorn(
        host="0.0.0.0",
        port=8000,
        workers=1,
        log_level="info",
        app_dir="src",
        proxy_headers=True,
    )
    comando_sin_proxy = construir_comando_uvicorn(proxy_headers=False)

    for cmd in (comando_base, comando_completo, comando_sin_proxy):
        flags_emitidas = [token for token in cmd if token.startswith("--")]
        assert flags_emitidas
        for flag in flags_emitidas:
            assert flag in flags_disponibles, f"Flag '{flag}' no existe en uvicorn --help"

    # Verificar que los niveles permitidos por --log-level existen literalmente en --help
    match_log = re.search(r"--log-level\s+\[([^\]]+)\]", ayuda)
    assert match_log is not None
    niveles_help = set(match_log.group(1).split("|"))
    for nivel in ("critical", "error", "warning", "info", "debug", "trace"):
        assert nivel in niveles_help
        cmd_nivel = construir_comando_uvicorn(log_level=nivel)
        idx = cmd_nivel.index("--log-level")
        assert cmd_nivel[idx + 1] == nivel

    # Validaciones de rechazo de parámetros inválidos en el constructor puro
    with pytest.raises(ValueError, match="log_level"):
        construir_comando_uvicorn(log_level="invalido")
    with pytest.raises(ValueError, match="workers"):
        construir_comando_uvicorn(workers=0)
    with pytest.raises(ValueError, match="port"):
        construir_comando_uvicorn(port=70000)
    with pytest.raises(ValueError, match="host"):
        construir_comando_uvicorn(host="   ")
    with pytest.raises(ValueError, match="app_target"):
        construir_comando_uvicorn(app_target="")
