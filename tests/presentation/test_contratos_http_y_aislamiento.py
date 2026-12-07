"""Contract tests de FastAPI/Pydantic/python-multipart y aislamiento AST de presentation/ (#8)."""

import ast
import importlib.metadata
import inspect
from pathlib import Path

import fastapi
import pydantic
import pytest

from finanzas_pwa.presentation import (
    ESPECIFICACION_VALIDATOR_NUCLEO,
    ESPECIFICACIONES_FIELD_NUCLEO,
    MAX_BODY_SIZE_BYTES,
    ErrorResponse,
    HealthResponse,
    LoginRequest,
    LogoutResponse,
    UsuarioResponse,
    construir_parametros_fastapi,
    construir_parametros_field,
    construir_parametros_field_validator,
    construir_parametros_response,
    construir_parametros_router,
)

RAIZ_PRESENTATION = Path(__file__).resolve().parents[2] / "src" / "finanzas_pwa" / "presentation"
MODULOS_PROHIBIDOS_PRESENTATION: frozenset[str] = frozenset(
    {
        "finanzas_pwa.infrastructure",
        "sqlite3",
        "argon2",
        "itsdangerous",
        "uvicorn",
    }
)


def test_contract_fastapi_router_y_response_contra_inspect_signature_8() -> None:
    """Verifica kwargs de FastAPI, APIRouter y Response contra inspect.signature real (#8)."""
    firma_fastapi = inspect.signature(fastapi.FastAPI.__init__)
    params_fastapi = construir_parametros_fastapi(
        title="Finanzas PWA",
        version="0.1.0",
        max_body_size=MAX_BODY_SIZE_BYTES,
        strict_content_type=True,
    )
    assert set(params_fastapi.keys()).issubset(set(firma_fastapi.parameters.keys()))
    firma_fastapi.bind(None, **params_fastapi)
    app_real = fastapi.FastAPI(**params_fastapi)
    assert app_real.title == "Finanzas PWA"

    firma_router = inspect.signature(fastapi.APIRouter.__init__)
    params_router = construir_parametros_router(prefix="/api/auth", tags=["autenticacion"])
    assert set(params_router.keys()).issubset(set(firma_router.parameters.keys()))
    firma_router.bind(None, **params_router)
    router_real = fastapi.APIRouter(**params_router)
    assert router_real.prefix == "/api/auth"

    firma_response = inspect.signature(fastapi.Response.__init__)
    params_response = construir_parametros_response(
        content='{"error":"no_autenticado","detalle":"No autenticado.","campo":null}',
        status_code=401,
        media_type="application/json",
    )
    assert set(params_response.keys()).issubset(set(firma_response.parameters.keys()))
    firma_response.bind(None, **params_response)
    response_real = fastapi.Response(**params_response)
    assert response_real.status_code == 401
    assert response_real.media_type == "application/json"


def test_contract_pydantic_basemodel_field_y_field_validator_contra_inspect_signature_8() -> None:
    """Verifica BaseModel, Field y field_validator contra inspect.signature de pydantic (#8)."""
    firma_field = inspect.signature(pydantic.Field)
    parametros_validos_field = {
        nombre
        for nombre, param in firma_field.parameters.items()
        if param.kind != inspect.Parameter.VAR_KEYWORD
    }
    assert ESPECIFICACIONES_FIELD_NUCLEO
    for nombre_campo, kwargs_field in ESPECIFICACIONES_FIELD_NUCLEO.items():
        assert set(kwargs_field.keys()).issubset(parametros_validos_field), nombre_campo
        firma_field.bind(**kwargs_field)
        info = pydantic.Field(**kwargs_field)
        assert info is not None

    kwargs_extra = construir_parametros_field(
        default="ok",
        min_length=1,
        max_length=20,
        description="Estado de prueba",
    )
    assert set(kwargs_extra.keys()).issubset(parametros_validos_field)
    firma_field.bind(**kwargs_extra)

    firma_validator = inspect.signature(pydantic.field_validator)
    assert set(ESPECIFICACION_VALIDATOR_NUCLEO.keys()).issubset(
        set(firma_validator.parameters.keys())
    )
    firma_validator.bind("username", **ESPECIFICACION_VALIDATOR_NUCLEO)
    kwargs_validator = construir_parametros_field_validator(mode="after", check_fields=True)
    firma_validator.bind("username", **kwargs_validator)

    # Verificar también vía AST que cada llamada real a Field(...) y field_validator(...)
    # en esquemas.py usa únicamente kwargs válidos en inspect.signature real de pydantic.
    archivo_esquemas = RAIZ_PRESENTATION / "esquemas.py"
    arbol_esquemas = ast.parse(archivo_esquemas.read_text(encoding="utf-8"))
    llamadas_field = 0
    llamadas_validator = 0
    for nodo in ast.walk(arbol_esquemas):
        if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name):
            if nodo.func.id == "Field":
                llamadas_field += 1
                for kw in nodo.keywords:
                    assert kw.arg in parametros_validos_field, f"Kwarg inválido en Field: {kw.arg}"
            elif nodo.func.id == "field_validator":
                llamadas_validator += 1
                for kw in nodo.keywords:
                    assert kw.arg in firma_validator.parameters, (
                        f"Kwarg inválido en field_validator: {kw.arg}"
                    )
    assert llamadas_field >= 10
    assert llamadas_validator >= 2

    # Verificar que todos los modelos heredan de pydantic.BaseModel y validan datos reales
    for modelo in (ErrorResponse, HealthResponse, LoginRequest, UsuarioResponse, LogoutResponse):
        assert issubclass(modelo, pydantic.BaseModel)
        assert inspect.signature(modelo) is not None

    login_valido = LoginRequest(username="daniel", password="123")
    assert login_valido.username == "daniel"
    with pytest.raises(pydantic.ValidationError):
        LoginRequest(username="   ", password="123")


def test_contract_python_multipart_disponible_en_venv_8() -> None:
    """Verifica instalación real y disponibilidad de python-multipart==0.0.34 en .venv (#8)."""
    version_instalada = importlib.metadata.version("python-multipart")
    assert version_instalada == "0.0.34"

    import python_multipart
    from python_multipart import multipart

    assert python_multipart.__version__ == "0.0.34"
    assert hasattr(python_multipart, "MultipartParser")
    assert callable(python_multipart.parse_form)
    assert callable(multipart.parse_options_header)


def test_aislamiento_ast_capa_presentation_8() -> None:
    """Verifica por AST que presentation/ no importa módulos prohibidos ni lee os.environ (#8)."""
    archivos_py = sorted(RAIZ_PRESENTATION.rglob("*.py"))
    assert archivos_py

    for archivo in archivos_py:
        arbol = ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                for alias in nodo.names:
                    for prohibido in MODULOS_PROHIBIDOS_PRESENTATION:
                        assert alias.name != prohibido and not alias.name.startswith(
                            f"{prohibido}."
                        ), f"{archivo.name} importa módulo prohibido '{alias.name}'"
            elif isinstance(nodo, ast.ImportFrom):
                modulo = nodo.module or ""
                for prohibido in MODULOS_PROHIBIDOS_PRESENTATION:
                    assert modulo != prohibido and not modulo.startswith(f"{prohibido}."), (
                        f"{archivo.name} importa desde módulo prohibido '{modulo}'"
                    )
            elif isinstance(nodo, ast.Attribute) and nodo.attr == "environ":
                raise AssertionError(f"{archivo.name} accede a '.environ' fuera de la raíz")
            elif (
                isinstance(nodo, ast.Call)
                and isinstance(nodo.func, ast.Attribute)
                and nodo.func.attr == "getenv"
            ):
                raise AssertionError(f"{archivo.name} invoca 'getenv' fuera de la raíz")
