"""Pruebas AST de aislamiento puro de la capa domain/ (#1)."""

import ast
from pathlib import Path

MODULOS_PROHIBIDOS = frozenset(
    {
        "fastapi",
        "sqlite3",
        "pydantic",
        "argon2",
        "itsdangerous",
        "uvicorn",
        "httpx",
        "os",
        "time",
        "pathlib",
        "subprocess",
        "socket",
        "urllib",
        "http",
        "logging",
        "getpass",
        "finanzas_pwa.application",
        "finanzas_pwa.infrastructure",
        "finanzas_pwa.presentation",
        "finanzas_pwa.main",
        "finanzas_pwa.cli",
    }
)

ATRIBUTOS_RELOJ_O_ENV_PROHIBIDOS = frozenset(
    {
        "now",
        "utcnow",
        "today",
        "fromtimestamp",
        "utcfromtimestamp",
        "environ",
        "getenv",
        "monotonic",
        "perf_counter",
    }
)


def test_dominio_aislamiento_sin_dependencias_externas_ni_reloj_ni_env_1() -> None:
    """Verifica por AST que domain/ no importa dependencias externas ni lee reloj/entorno (#1)."""
    domain_dir = Path(__file__).resolve().parents[2] / "src" / "finanzas_pwa" / "domain"
    archivos = sorted(domain_dir.glob("*.py"))
    assert len(archivos) >= 4

    for archivo in archivos:
        arbol = ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                for alias in nodo.names:
                    raiz = alias.name.split(".")[0]
                    assert raiz not in MODULOS_PROHIBIDOS, f"{archivo.name} importa {alias.name}"
                    assert alias.name not in MODULOS_PROHIBIDOS, (
                        f"{archivo.name} importa {alias.name}"
                    )
            elif isinstance(nodo, ast.ImportFrom) and nodo.module is not None:
                raiz = nodo.module.split(".")[0]
                assert raiz not in MODULOS_PROHIBIDOS, f"{archivo.name} importa {nodo.module}"
                for prohibido in MODULOS_PROHIBIDOS:
                    assert not (
                        nodo.module == prohibido or nodo.module.startswith(f"{prohibido}.")
                    ), f"{archivo.name} importa {nodo.module}"
            elif isinstance(nodo, ast.Attribute):
                assert nodo.attr not in ATRIBUTOS_RELOJ_O_ENV_PROHIBIDOS, (
                    f"{archivo.name} usa atributo prohibido .{nodo.attr}"
                )
            elif isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name):
                assert nodo.func.id not in {"open", "print"}, (
                    f"{archivo.name} invoca I/O prohibido {nodo.func.id}()"
                )
