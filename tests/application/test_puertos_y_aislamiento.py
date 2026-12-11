"""Pruebas de puertos Protocol y aislamiento de la capa application/ (#3)."""

import ast
from datetime import date
from pathlib import Path
from typing import Protocol

from finanzas_pwa.application import (
    DatabaseBackupPort,
    EtiquetaRepositoryPort,
    FiltroGastos,
    GastoRepositoryPort,
    LoginRateLimiterPort,
    PasswordHasherPort,
    PlantillaRepositoryPort,
    PresupuestoRepositoryPort,
    ReportExporterPort,
    SessionTokenPort,
    UsuarioRepositoryPort,
)
from finanzas_pwa.domain import Beneficiario, Categoria, MetodoPago, Pagador

PUERTOS_ESPERADOS = frozenset(
    {
        "GastoRepositoryPort",
        "EtiquetaRepositoryPort",
        "UsuarioRepositoryPort",
        "PlantillaRepositoryPort",
        "PresupuestoRepositoryPort",
        "PasswordHasherPort",
        "SessionTokenPort",
        "LoginRateLimiterPort",
        "ReportExporterPort",
        "DatabaseBackupPort",
    }
)

MODULOS_PROHIBIDOS_APPLICATION = frozenset(
    {
        "fastapi",
        "sqlite3",
        "argon2",
        "itsdangerous",
        "pydantic",
        "uvicorn",
        "httpx",
        "os",
        "pathlib",
        "subprocess",
        "socket",
        "urllib",
        "http",
        "getpass",
        "finanzas_pwa.infrastructure",
        "finanzas_pwa.presentation",
        "finanzas_pwa.main",
        "finanzas_pwa.cli",
    }
)


def test_application_define_exactamente_los_10_puertos_protocol_23() -> None:
    """Verifica por AST y runtime que application/ define los 10 puertos Protocol (#3, #23)."""
    puertos_exportados = {
        GastoRepositoryPort,
        EtiquetaRepositoryPort,
        UsuarioRepositoryPort,
        PlantillaRepositoryPort,
        PresupuestoRepositoryPort,
        PasswordHasherPort,
        SessionTokenPort,
        LoginRateLimiterPort,
        ReportExporterPort,
        DatabaseBackupPort,
    }
    assert {p.__name__ for p in puertos_exportados} == PUERTOS_ESPERADOS
    for puerto in puertos_exportados:
        assert issubclass(puerto, Protocol)

    app_dir = Path(__file__).resolve().parents[2] / "src" / "finanzas_pwa" / "application"
    protocolos_encontrados: set[str] = set()
    for archivo in sorted(app_dir.glob("*.py")):
        arbol = ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.ClassDef):
                bases = {
                    base.id
                    if isinstance(base, ast.Name)
                    else (base.attr if isinstance(base, ast.Attribute) else "")
                    for base in nodo.bases
                }
                if "Protocol" in bases:
                    protocolos_encontrados.add(nodo.name)

    assert protocolos_encontrados == PUERTOS_ESPERADOS


def test_application_aislamiento_sin_dependencias_prohibidas_ni_io_directo_3() -> None:
    """Verifica por AST que application/ no importa libs prohibidas ni hace I/O (#3)."""
    app_dir = Path(__file__).resolve().parents[2] / "src" / "finanzas_pwa" / "application"
    archivos = sorted(app_dir.glob("*.py"))
    assert len(archivos) >= 2

    for archivo in archivos:
        arbol = ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                for alias in nodo.names:
                    raiz = alias.name.split(".")[0]
                    assert raiz not in MODULOS_PROHIBIDOS_APPLICATION, (
                        f"{archivo.name} importa {alias.name}"
                    )
                    assert alias.name not in MODULOS_PROHIBIDOS_APPLICATION, (
                        f"{archivo.name} importa {alias.name}"
                    )
            elif isinstance(nodo, ast.ImportFrom) and nodo.module is not None:
                raiz = nodo.module.split(".")[0]
                assert raiz not in MODULOS_PROHIBIDOS_APPLICATION, (
                    f"{archivo.name} importa {nodo.module}"
                )
                for prohibido in MODULOS_PROHIBIDOS_APPLICATION:
                    assert not (
                        nodo.module == prohibido or nodo.module.startswith(f"{prohibido}.")
                    ), f"{archivo.name} importa {nodo.module}"
            elif isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name):
                assert nodo.func.id not in {"open", "print"}, (
                    f"{archivo.name} invoca I/O directo {nodo.func.id}()"
                )


def test_filtro_gastos_dto_puro_campos_por_defecto_y_valores_3() -> None:
    """Verifica que FiltroGastos es un DTO puro inmutable con defaults en None (#3)."""
    vacio = FiltroGastos()
    assert vacio.desde is None
    assert vacio.hasta is None
    assert vacio.etiqueta is None
    assert vacio.categoria is None
    assert vacio.beneficiario is None
    assert vacio.pagado_por is None
    assert vacio.metodo_pago is None
    assert vacio.es_hormiga is None

    completo = FiltroGastos(
        desde=date(2026, 12, 1),
        hasta=date(2026, 12, 31),
        etiqueta="oficina",
        categoria=Categoria.ALIMENTACION,
        beneficiario=Beneficiario.DANIEL,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.EFECTIVO,
        es_hormiga=True,
    )
    assert completo.desde == date(2026, 12, 1)
    assert completo.categoria is Categoria.ALIMENTACION
    assert completo.es_hormiga is True
