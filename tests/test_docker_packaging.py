"""Pruebas estructurales y contractuales del empaquetado Docker local (#12).

Valida Dockerfile, docker-compose.yml, .dockerignore y .env.example en la raíz del
repositorio y contrasta cada flag/valor del comando uvicorn de Dockerfile contra
la salida real de ``.venv\\Scripts\\uvicorn --help`` y ``construir_comando_uvicorn``.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from finanzas_pwa.config import (
    DEFAULT_COOKIE_SECURE,
    DEFAULT_DATABASE_PATH,
    DEFAULT_LOG_LEVEL,
    DEFAULT_SESSION_DAYS,
    ConfiguracionError,
    cargar_configuracion_app,
)
from finanzas_pwa.main import DEFAULT_UVICORN_APP, construir_comando_uvicorn

REPO_ROOT = Path(__file__).resolve().parent.parent
DOCKERFILE_PATH = REPO_ROOT / "Dockerfile"
COMPOSE_PATH = REPO_ROOT / "docker-compose.yml"
DOCKERIGNORE_PATH = REPO_ROOT / ".dockerignore"
ENV_EXAMPLE_PATH = REPO_ROOT / ".env.example"


def _obtener_uvicorn_help() -> str:
    """Ejecuta el binario real de uvicorn en .venv y devuelve su salida --help."""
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
    return resultado.stdout


def _extraer_cmd_dockerfile(contenido: str) -> list[str]:
    """Extrae la instrucción CMD en formato JSON exec del Dockerfile."""
    lineas_cmd = [
        linea.strip()
        for linea in contenido.splitlines()
        if linea.strip().upper().startswith("CMD ")
    ]
    assert len(lineas_cmd) == 1, f"Se esperaba exactamente una línea CMD, halladas: {lineas_cmd}"
    payload = lineas_cmd[0][4:].strip()
    assert payload.startswith("[") and payload.endswith("]"), (
        "CMD en Dockerfile debe usar formato JSON exec array."
    )
    tokens = json.loads(payload)
    assert isinstance(tokens, list) and all(isinstance(t, str) for t in tokens)
    return tokens


def _parsear_env_example(contenido: str) -> dict[str, str]:
    """Parsea pares CLAVE=VALOR ignorando comentarios y líneas en blanco."""
    variables: dict[str, str] = {}
    for linea in contenido.splitlines():
        limpia = linea.strip()
        if not limpia or limpia.startswith("#"):
            continue
        assert "=" in limpia, f"Línea inválida en .env.example: {limpia!r}"
        clave, valor = limpia.split("=", 1)
        clave = clave.strip()
        assert clave not in variables, f"Variable duplicada en .env.example: {clave}"
        variables[clave] = valor.strip()
    return variables


def test_dockerfile_instala_pyproject_declara_volumen_y_uvicorn_single_worker_12() -> None:
    """Dockerfile instala pyproject.toml, declara volumen y arranca uvicorn --workers 1 (#12)."""
    assert DOCKERFILE_PATH.is_file(), "Falta Dockerfile en la raíz del repositorio."
    contenido = DOCKERFILE_PATH.read_text(encoding="utf-8")

    # Imagen Python >= 3.12 sin Node ni CDNs
    assert re.search(r"^FROM\s+python:3\.1[23]-slim", contenido, re.MULTILINE), (
        "Dockerfile debe partir de una imagen oficial python:3.12-slim o python:3.13-slim."
    )
    assert "node" not in contenido.lower() and "npm" not in contenido.lower()

    # Instala dependencias desde pyproject.toml
    assert re.search(r"^COPY\s+pyproject\.toml\b", contenido, re.MULTILINE), (
        "Dockerfile debe copiar pyproject.toml."
    )
    assert re.search(r"^RUN\s+.*pip\s+install\b.*\.", contenido, re.MULTILINE), (
        "Dockerfile debe instalar el paquete y sus dependencias desde pyproject.toml."
    )

    # Declara volumen para datos SQLite
    assert re.search(r'^VOLUME\s+(\["/app/data"\]|/app/data)\s*$', contenido, re.MULTILINE), (
        "Dockerfile debe declarar VOLUME para /app/data (datos SQLite)."
    )

    # Arranca único proceso uvicorn apuntando a finanzas_pwa.main:app
    cmd = _extraer_cmd_dockerfile(contenido)
    assert cmd[0] == "uvicorn"
    assert cmd[-1] == DEFAULT_UVICORN_APP
    assert "--workers" in cmd
    idx_workers = cmd.index("--workers")
    assert cmd[idx_workers + 1] == "1", "Dockerfile debe fijar --workers 1 (proceso único)."

    # Coherencia directa con el constructor puro en main.py
    assert cmd == construir_comando_uvicorn()


def test_contract_dockerfile_uvicorn_flags_y_valores_contra_help_real_12() -> None:
    """Valida cada flag y valor del CMD uvicorn de Dockerfile contra uvicorn --help (#12)."""
    assert DOCKERFILE_PATH.is_file(), "Falta Dockerfile en la raíz del repositorio."
    cmd = _extraer_cmd_dockerfile(DOCKERFILE_PATH.read_text(encoding="utf-8"))
    ayuda = _obtener_uvicorn_help()

    # Extraer definiciones reales de opciones desde uvicorn --help
    flags_disponibles = set(re.findall(r"--[a-z0-9-]+", ayuda))
    flags_con_tipo: dict[str, str] = {}
    flags_booleanas: set[str] = set()

    for linea in ayuda.splitlines():
        match_pair = re.match(r"^\s+(--[a-z0-9-]+)\s*/\s*(--[a-z0-9-]+)\b", linea)
        if match_pair:
            flags_booleanas.add(match_pair.group(1))
            flags_booleanas.add(match_pair.group(2))
            continue
        match_opt = re.match(
            r"^\s+(--[a-z0-9-]+)(?:\s+(\[[^\]]+\]|TEXT|INTEGER|FLOAT|PATH|BOOLEAN))?", linea
        )
        if match_opt:
            flag = match_opt.group(1)
            tipo = match_opt.group(2)
            if tipo is None:
                flags_booleanas.add(flag)
            else:
                flags_con_tipo[flag] = tipo

    assert cmd[0] == "uvicorn"
    args = cmd[1:]
    posicionales: list[str] = []
    i = 0
    while i < len(args):
        token = args[i]
        if token.startswith("--"):
            assert token in flags_disponibles, (
                f"Flag '{token}' del Dockerfile no existe en uvicorn --help."
            )
            if token in flags_booleanas:
                i += 1
                continue
            assert token in flags_con_tipo, f"Flag '{token}' no reconocida con tipo en --help."
            assert i + 1 < len(args), f"Flag '{token}' requiere un valor en Dockerfile."
            valor = args[i + 1]
            tipo = flags_con_tipo[token]
            if tipo == "INTEGER":
                entero = int(valor)
                if token == "--port":
                    assert 1 <= entero <= 65535
                elif token == "--workers":
                    assert entero == 1
            elif tipo == "TEXT":
                assert valor.strip() != ""
            elif tipo.startswith("[") and tipo.endswith("]"):
                opciones_cerradas = set(tipo[1:-1].split("|"))
                assert valor in opciones_cerradas, (
                    f"Valor '{valor}' para '{token}' fuera de {sorted(opciones_cerradas)}."
                )
            i += 2
        else:
            posicionales.append(token)
            i += 1

    assert posicionales == [DEFAULT_UVICORN_APP], (
        f"Se esperaba argumento posicional APP={DEFAULT_UVICORN_APP!r}, hallado: {posicionales}"
    )


def test_docker_compose_monta_datos_configura_entorno_sin_secretos_y_healthcheck_12() -> None:
    """docker-compose.yml monta ./data:/app/data, configura entorno local y healthcheck (#12)."""
    assert COMPOSE_PATH.is_file(), "Falta docker-compose.yml en la raíz del repositorio."
    contenido = COMPOSE_PATH.read_text(encoding="utf-8")

    # Volumen persistente SQLite
    assert re.search(r"^\s*-\s*['\"]?\./data:/app/data['\"]?\s*$", contenido, re.MULTILINE), (
        "docker-compose.yml debe montar ./data:/app/data."
    )

    # Configuración local explícita
    assert re.search(r"^\s*COOKIE_SECURE:\s*['\"]?false['\"]?\s*$", contenido, re.MULTILINE), (
        "docker-compose.yml debe configurar COOKIE_SECURE=false."
    )
    assert re.search(r"^\s*SESSION_DAYS:\s*['\"]?30['\"]?\s*$", contenido, re.MULTILINE), (
        "docker-compose.yml debe configurar SESSION_DAYS=30."
    )

    # SECRET_KEY referenciada desde entorno sin secreto hardcodeado
    match_secret = re.search(r"^\s*SECRET_KEY:\s*(.+)$", contenido, re.MULTILINE)
    assert match_secret is not None, "docker-compose.yml debe declarar SECRET_KEY."
    valor_secret = match_secret.group(1).strip().strip("'\"")
    assert valor_secret.startswith("${SECRET_KEY"), (
        f"SECRET_KEY no debe hardcodear secretos en docker-compose.yml: {valor_secret!r}"
    )
    assert ":-" not in valor_secret, (
        "SECRET_KEY en docker-compose.yml no debe incluir un valor secreto por defecto con ':-'."
    )

    # Healthcheck contra /api/health
    assert re.search(r"^\s*healthcheck:\s*$", contenido, re.MULTILINE), (
        "docker-compose.yml debe declarar sección healthcheck."
    )
    assert "/api/health" in contenido, "El healthcheck debe verificar /api/health."
    match_hc_script = re.search(r'"(import urllib\.request[^"]+)"', contenido)
    assert match_hc_script is not None, (
        "El healthcheck debe invocar una comprobación Python válida."
    )
    compile(match_hc_script.group(1), "<docker-compose-healthcheck>", "exec")
    assert ":8000/api/health" in match_hc_script.group(1)

    # Fuera de alcance Fase 2 ausente
    for prohibido in ("caddy", "duckdns", "gcloud", "gs://"):
        assert prohibido not in contenido.lower(), (
            f"Referencia fuera de alcance Fase 1 encontrada en docker-compose.yml: {prohibido}"
        )


def test_dockerignore_excluye_entorno_datos_y_secretos_sin_bloquear_build_12() -> None:
    """.dockerignore excluye entorno, datos y secretos sin excluir pyproject.toml ni src/ (#12)."""
    assert DOCKERIGNORE_PATH.is_file(), "Falta .dockerignore en la raíz del repositorio."
    entradas = {
        linea.strip()
        for linea in DOCKERIGNORE_PATH.read_text(encoding="utf-8").splitlines()
        if linea.strip() and not linea.strip().startswith("#")
    }

    for esperado in (".git", ".venv", "__pycache__", "data/", ".env", ".env.*", "*.db", "tests/"):
        assert esperado in entradas, f"Falta patrón obligatorio '{esperado}' en .dockerignore."

    assert "pyproject.toml" not in entradas
    assert "src/" not in entradas
    assert "src" not in entradas


def test_env_example_documenta_exactamente_las_5_variables_sin_secretos_reales_12() -> None:
    """.env.example documenta exactamente las 5 variables de §6.8 sin secretos reales (#12)."""
    assert ENV_EXAMPLE_PATH.is_file(), "Falta .env.example en la raíz del repositorio."
    variables = _parsear_env_example(ENV_EXAMPLE_PATH.read_text(encoding="utf-8"))

    esperadas = ["SECRET_KEY", "DATABASE_PATH", "COOKIE_SECURE", "SESSION_DAYS", "LOG_LEVEL"]
    assert list(variables.keys()) == esperadas, (
        f".env.example debe documentar exactamente {esperadas}, hallado: {list(variables.keys())}"
    )

    # El placeholder de SECRET_KEY nunca debe ser una clave utilizable ni un secreto real
    with pytest.raises(ConfiguracionError, match="SECRET_KEY"):
        cargar_configuracion_app(variables)

    # Los defaults de las otras 4 variables coinciden con ARCHITECTURE_BRIEF §6.8 y config.py
    entorno_valido = dict(variables)
    entorno_valido["SECRET_KEY"] = "clave-de-prueba-valida-con-mas-de-treinta-y-dos-caracteres"
    config = cargar_configuracion_app(entorno_valido)
    assert config.database_path == Path(DEFAULT_DATABASE_PATH)
    assert config.cookie_secure is DEFAULT_COOKIE_SECURE
    assert config.session_days == DEFAULT_SESSION_DAYS
    assert config.log_level == DEFAULT_LOG_LEVEL
