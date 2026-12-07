"""Pruebas TDD y contract tests de la raíz de composición CLI local (#7)."""

import inspect
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import argon2

from finanzas_pwa.cli import (
    construir_parser,
    ejecutar_cli,
    ensamblar_password_hasher_cli,
    main,
)
from finanzas_pwa.infrastructure import (
    Argon2PasswordHasher,
    SqliteUsuarioRepository,
    inicializar_base_datos,
)


def _crear_lector_secuencial(respuestas: list[str]) -> tuple[Callable[[str], str], list[str]]:
    """Construye un lector de contraseñas simulado tipo getpass registrando prompts."""
    prompts: list[str] = []
    indice = 0

    def _leer(prompt: str) -> str:
        nonlocal indice
        prompts.append(prompt)
        valor = respuestas[indice]
        indice += 1
        return valor

    return _leer, prompts


def test_cli_crear_usuario_getpass_hash_argon2id_sin_exponer_secretos_7(tmp_path: Path) -> None:
    """Verifica crear-usuario con getpass, migraciones idempotentes y cero fuga de secretos (#7)."""
    ruta_db = tmp_path / "datos" / "finanzas.db"
    secreto = "ClaveSuperSecreta#2026!"
    lector, prompts = _crear_lector_secuencial([secreto, secreto])
    stdout = io.StringIO()
    stderr = io.StringIO()

    codigo = ejecutar_cli(
        ["crear-usuario", "daniel", "--nombre", "Daniel"],
        env={"DATABASE_PATH": str(ruta_db)},
        lector_password=lector,
        stdout=stdout,
        stderr=stderr,
    )

    assert codigo == 0
    assert stderr.getvalue() == ""
    assert len(prompts) == 2
    assert ruta_db.exists()

    repo = SqliteUsuarioRepository(ruta_db)
    usuario = repo.obtener_por_username("daniel")
    assert usuario is not None
    assert usuario.username == "daniel"
    assert usuario.nombre_visible == "Daniel"
    assert usuario.activo is True
    assert usuario.password_hash != secreto
    assert usuario.password_hash.startswith("$argon2id$")

    hasher = Argon2PasswordHasher()
    assert hasher.verificar(usuario.password_hash, secreto) is True
    assert hasher.verificar(usuario.password_hash, "otra-clave") is False

    salida_total = stdout.getvalue() + stderr.getvalue()
    assert secreto not in salida_total
    assert usuario.password_hash not in salida_total
    assert "$argon2id$" not in salida_total
    assert "daniel" in stdout.getvalue()

    # Verifica idempotencia de migraciones y semillas aplicadas
    conexion = sqlite3.connect(str(ruta_db))
    try:
        user_version = int(conexion.execute("PRAGMA user_version;").fetchone()[0])
        etiquetas = int(conexion.execute("SELECT COUNT(*) FROM etiquetas;").fetchone()[0])
    finally:
        conexion.close()
    assert user_version >= 1
    assert etiquetas == 8


def test_cli_no_acepta_password_por_argumento_ni_entorno_7(tmp_path: Path) -> None:
    """Verifica que no existe flag --password ni inyección por variables de entorno (#7)."""
    parser = construir_parser()
    ayuda = parser.format_help()
    assert "--password" not in ayuda

    ruta_db = tmp_path / "finanzas.db"
    stdout = io.StringIO()
    stderr = io.StringIO()

    codigo_crear = ejecutar_cli(
        ["crear-usuario", "daniel", "--nombre", "Daniel", "--password", "secreto"],
        env={"DATABASE_PATH": str(ruta_db)},
        stdout=stdout,
        stderr=stderr,
    )
    assert codigo_crear != 0

    stdout_2 = io.StringIO()
    stderr_2 = io.StringIO()
    codigo_cambiar = ejecutar_cli(
        ["cambiar-password", "daniel", "--password", "secreto"],
        env={"DATABASE_PATH": str(ruta_db)},
        stdout=stdout_2,
        stderr=stderr_2,
    )
    assert codigo_cambiar != 0

    # Variables de entorno como PASSWORD nunca sustituyen a getpass
    invocado_getpass = False

    def _lector_bloqueado(prompt: str) -> str:
        nonlocal invocado_getpass
        invocado_getpass = True
        raise EOFError("stdin cerrado")

    stdout_3 = io.StringIO()
    stderr_3 = io.StringIO()
    codigo_env = ejecutar_cli(
        ["crear-usuario", "lina", "--nombre", "Lina"],
        env={
            "DATABASE_PATH": str(ruta_db),
            "PASSWORD": "ClavePorEntornoProhibida",
            "FINANZAS_PASSWORD": "ClavePorEntornoProhibida",
        },
        lector_password=_lector_bloqueado,
        stdout=stdout_3,
        stderr=stderr_3,
    )
    assert invocado_getpass is True
    assert codigo_env != 0
    assert "ClavePorEntornoProhibida" not in (stdout_3.getvalue() + stderr_3.getvalue())


def test_cli_cambiar_password_actualiza_hash_y_maneja_errores_7(tmp_path: Path) -> None:
    """Verifica cambiar-password, usuario duplicado, usuario inexistente y validaciones (#7)."""
    ruta_db = tmp_path / "finanzas.db"
    clave_inicial = "ClaveInicial#2026"
    clave_nueva = "ClaveNueva#2026"

    # Alta inicial de usuario
    lector_crear, _ = _crear_lector_secuencial([clave_inicial, clave_inicial])
    assert (
        ejecutar_cli(
            ["crear-usuario", "lina", "--nombre", "Lina"],
            env={"DATABASE_PATH": str(ruta_db)},
            lector_password=lector_crear,
            stdout=io.StringIO(),
            stderr=io.StringIO(),
        )
        == 0
    )

    # Cambio de contraseña
    lector_cambio, prompts_cambio = _crear_lector_secuencial([clave_nueva, clave_nueva])
    stdout_cambio = io.StringIO()
    stderr_cambio = io.StringIO()
    codigo_cambio = ejecutar_cli(
        ["cambiar-password", "lina"],
        env={"DATABASE_PATH": str(ruta_db)},
        lector_password=lector_cambio,
        stdout=stdout_cambio,
        stderr=stderr_cambio,
    )

    assert codigo_cambio == 0
    assert stderr_cambio.getvalue() == ""
    assert len(prompts_cambio) == 2

    repo = SqliteUsuarioRepository(ruta_db)
    usuario = repo.obtener_por_username("lina")
    assert usuario is not None
    hasher = Argon2PasswordHasher()
    assert hasher.verificar(usuario.password_hash, clave_inicial) is False
    assert hasher.verificar(usuario.password_hash, clave_nueva) is True

    salida_cambio = stdout_cambio.getvalue() + stderr_cambio.getvalue()
    assert clave_nueva not in salida_cambio
    assert usuario.password_hash not in salida_cambio

    # Duplicar usuario -> código != 0 + mensaje claro en español
    lector_dup, _ = _crear_lector_secuencial(["OtraClave#1", "OtraClave#1"])
    stderr_dup = io.StringIO()
    codigo_dup = ejecutar_cli(
        ["crear-usuario", "lina", "--nombre", "Lina Duplicada"],
        env={"DATABASE_PATH": str(ruta_db)},
        lector_password=lector_dup,
        stdout=io.StringIO(),
        stderr=stderr_dup,
    )
    assert codigo_dup != 0
    assert "existe" in stderr_dup.getvalue().lower()
    assert "OtraClave#1" not in stderr_dup.getvalue()

    # Cambiar contraseña de usuario inexistente -> código != 0 + mensaje claro en español
    lector_no_existe, _ = _crear_lector_secuencial(["OtraClave#2", "OtraClave#2"])
    stderr_no_existe = io.StringIO()
    codigo_no_existe = ejecutar_cli(
        ["cambiar-password", "fantasma"],
        env={"DATABASE_PATH": str(ruta_db)},
        lector_password=lector_no_existe,
        stdout=io.StringIO(),
        stderr=stderr_no_existe,
    )
    assert codigo_no_existe != 0
    assert "no existe" in stderr_no_existe.getvalue().lower()
    assert "OtraClave#2" not in stderr_no_existe.getvalue()


def test_cli_rechaza_password_vacia_no_coincidente_y_validacion_dominio_7(tmp_path: Path) -> None:
    """Verifica rechazo de contraseñas vacías, no coincidentes y errores de dominio (#7)."""
    ruta_db = tmp_path / "finanzas.db"

    # Contraseña vacía
    lector_vacia, _ = _crear_lector_secuencial(["   "])
    stderr_vacia = io.StringIO()
    codigo_vacia = ejecutar_cli(
        ["crear-usuario", "daniel", "--nombre", "Daniel"],
        env={"DATABASE_PATH": str(ruta_db)},
        lector_password=lector_vacia,
        stdout=io.StringIO(),
        stderr=stderr_vacia,
    )
    assert codigo_vacia != 0
    assert "vacía" in stderr_vacia.getvalue().lower()

    # Contraseñas no coincidentes
    lector_distinta, _ = _crear_lector_secuencial(["SecretaUno1!", "SecretaDos2!"])
    stderr_distinta = io.StringIO()
    codigo_distinta = ejecutar_cli(
        ["crear-usuario", "daniel", "--nombre", "Daniel"],
        env={"DATABASE_PATH": str(ruta_db)},
        lector_password=lector_distinta,
        stdout=io.StringIO(),
        stderr=stderr_distinta,
    )
    assert codigo_distinta != 0
    assert "coinciden" in stderr_distinta.getvalue().lower()
    assert "SecretaUno1!" not in stderr_distinta.getvalue()
    assert "SecretaDos2!" not in stderr_distinta.getvalue()

    # Validación de dominio (username con espacios/inválido)
    lector_valido, _ = _crear_lector_secuencial(["ClaveValida#1", "ClaveValida#1"])
    stderr_invalido = io.StringIO()
    codigo_invalido = ejecutar_cli(
        ["crear-usuario", "usuario invalido!", "--nombre", "Daniel"],
        env={"DATABASE_PATH": str(ruta_db)},
        lector_password=lector_valido,
        stdout=io.StringIO(),
        stderr=stderr_invalido,
    )
    assert codigo_invalido != 0
    assert stderr_invalido.getvalue().strip() != ""

    # Error de configuración (LOG_LEVEL inválido)
    stderr_cfg = io.StringIO()
    codigo_cfg = ejecutar_cli(
        ["backup"],
        env={"DATABASE_PATH": str(ruta_db), "LOG_LEVEL": "NO_VALIDO"},
        stdout=io.StringIO(),
        stderr=stderr_cfg,
    )
    assert codigo_cfg != 0
    assert "LOG_LEVEL" in stderr_cfg.getvalue()

    # Cancelación por teclado (KeyboardInterrupt)
    def _interrumpido(prompt: str) -> str:
        raise KeyboardInterrupt()

    stderr_int = io.StringIO()
    codigo_int = ejecutar_cli(
        ["cambiar-password", "daniel"],
        env={"DATABASE_PATH": str(ruta_db)},
        lector_password=_interrumpido,
        stdout=io.StringIO(),
        stderr=stderr_int,
    )
    assert codigo_int != 0
    assert "cancelada" in stderr_int.getvalue().lower()


def test_cli_backup_genera_archivo_consistente_y_emite_json_backup_creado_7(
    tmp_path: Path,
) -> None:
    """Verifica comando backup creando finanzas_YYYYMMDD_HHMMSS.db y evento JSON en stdout (#7)."""
    ruta_db = tmp_path / "data" / "finanzas.db"
    inicializar_base_datos(ruta_db)
    lector_crear, _ = _crear_lector_secuencial(["ClaveBackup#1", "ClaveBackup#1"])
    assert (
        ejecutar_cli(
            ["crear-usuario", "daniel", "--nombre", "Daniel"],
            env={"DATABASE_PATH": str(ruta_db)},
            lector_password=lector_crear,
            stdout=io.StringIO(),
            stderr=io.StringIO(),
        )
        == 0
    )

    reloj_fijo = lambda: datetime(2026, 12, 7, 15, 30, 45, tzinfo=UTC)  # noqa: E731
    stdout = io.StringIO()
    stderr = io.StringIO()

    codigo = ejecutar_cli(
        ["backup"],
        env={"DATABASE_PATH": str(ruta_db), "LOG_LEVEL": "INFO"},
        stdout=stdout,
        stderr=stderr,
        reloj_utc=reloj_fijo,
    )

    assert codigo == 0
    assert stderr.getvalue() == ""

    dir_backups = ruta_db.parent / "backups"
    esperado = dir_backups / "finanzas_20261207_153045.db"
    assert esperado.exists()

    # Verificar integridad de los datos dentro del backup consistente
    conexion = sqlite3.connect(str(esperado))
    try:
        fila = conexion.execute(
            "SELECT username, nombre_visible FROM usuarios WHERE username = 'daniel';"
        ).fetchone()
    finally:
        conexion.close()
    assert fila == ("daniel", "Daniel")

    # Verificar evento JSON Lines válido en stdout
    lineas = [linea for linea in stdout.getvalue().splitlines() if linea.strip()]
    assert len(lineas) == 1
    evento = json.loads(lineas[0])
    assert evento["evento"] == "backup_creado"
    assert evento["nivel"] == "INFO"
    assert evento["timestamp"] == "2026-12-07T15:30:45Z"
    assert evento["usuario_id"] is None
    assert evento["gasto_id"] is None
    assert evento["detalles"]["archivo"] == "finanzas_20261207_153045.db"


def test_cli_backup_falla_si_db_no_existe_7(tmp_path: Path) -> None:
    """Verifica error claro en español si se ejecuta backup sin base de datos existente (#7)."""
    ruta_inexistente = tmp_path / "no_existe" / "finanzas.db"
    stderr = io.StringIO()

    codigo = ejecutar_cli(
        ["backup"],
        env={"DATABASE_PATH": str(ruta_inexistente)},
        stdout=io.StringIO(),
        stderr=stderr,
    )

    assert codigo != 0
    assert "no existe" in stderr.getvalue().lower()


def test_cli_contract_argon2_password_hasher_desde_flujo_cli_7(tmp_path: Path) -> None:
    """Contract test sin mocks: valida parámetros Argon2 ensamblados en CLI contra .venv (#7)."""
    hasher_cli = ensamblar_password_hasher_cli()
    parametros = hasher_cli.parametros
    firma = inspect.signature(argon2.PasswordHasher)

    # Todos los parámetros emitidos por el flujo CLI existen y enlazan contra la firma real
    assert set(parametros).issubset(set(firma.parameters))
    bound = firma.bind(**parametros)
    bound.apply_defaults()
    assert parametros["type"] is argon2.Type.ID

    # Verifica round-trip real con argon2.PasswordHasher(**parametros) y flujo CLI crear-usuario
    hasher_real = argon2.PasswordHasher(**parametros)
    ruta_db = tmp_path / "contract.db"
    clave_contrato = "ContratoArgon2Cli#2026"
    lector, _ = _crear_lector_secuencial([clave_contrato, clave_contrato])

    codigo = ejecutar_cli(
        ["crear-usuario", "daniel", "--nombre", "Daniel"],
        env={"DATABASE_PATH": str(ruta_db)},
        lector_password=lector,
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )
    assert codigo == 0

    usuario = SqliteUsuarioRepository(ruta_db).obtener_por_username("daniel")
    assert usuario is not None
    assert usuario.password_hash.startswith("$argon2id$")
    assert hasher_real.verify(usuario.password_hash, clave_contrato) is True


def test_cli_entrypoint_modulo_real_help_y_backup_7(tmp_path: Path) -> None:
    """Verifica ejecución real de python -m finanzas_pwa.cli (--help y backup) y main() (#7)."""
    env_subproceso = os.environ.copy()
    ruta_src = str(Path(__file__).resolve().parents[1] / "src")
    pythonpath_prev = env_subproceso.get("PYTHONPATH", "")
    env_subproceso["PYTHONPATH"] = (
        f"{ruta_src}{os.pathsep}{pythonpath_prev}" if pythonpath_prev else ruta_src
    )

    resultado_help = subprocess.run(
        [sys.executable, "-m", "finanzas_pwa.cli", "--help"],
        capture_output=True,
        text=True,
        env=env_subproceso,
        check=False,
    )
    assert resultado_help.returncode == 0
    assert "crear-usuario" in resultado_help.stdout
    assert "cambiar-password" in resultado_help.stdout
    assert "backup" in resultado_help.stdout
    assert "--password" not in resultado_help.stdout

    # Ejecutar backup real vía subprocess
    ruta_db = tmp_path / "sub" / "finanzas.db"
    inicializar_base_datos(ruta_db)
    env_backup = env_subproceso.copy()
    env_backup["DATABASE_PATH"] = str(ruta_db)
    env_backup["LOG_LEVEL"] = "INFO"

    resultado_backup = subprocess.run(
        [sys.executable, "-m", "finanzas_pwa.cli", "backup"],
        capture_output=True,
        text=True,
        env=env_backup,
        check=False,
    )
    assert resultado_backup.returncode == 0
    assert resultado_backup.stderr == ""
    evento = json.loads(resultado_backup.stdout.strip())
    assert evento["evento"] == "backup_creado"
    archivo_backup = evento["detalles"]["archivo"]
    assert re.fullmatch(r"finanzas_\d{8}_\d{6}\.db", archivo_backup)
    assert (ruta_db.parent / "backups" / archivo_backup).exists()

    # Verificar wrapper main() con argumentos explícitos
    assert main(["--help"]) == 0
