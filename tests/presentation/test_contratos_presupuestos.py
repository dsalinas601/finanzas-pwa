"""Contract tests sin mocks de esquemas Pydantic y router FastAPI de presupuestos (#24)."""

import ast
import inspect
from datetime import date
from pathlib import Path

import fastapi
import pydantic
import pytest

from finanzas_pwa.application import GestionarPresupuestos
from finanzas_pwa.domain import (
    EstadoPresupuesto,
    FasePresupuesto,
    Presupuesto,
    SemaforoPresupuesto,
)
from finanzas_pwa.presentation import (
    ESPECIFICACIONES_FIELD_PRESUPUESTOS,
    EstadoPresupuestoResponse,
    PresupuestoRequest,
    RepetirPresupuestoRequest,
    construir_parametros_router,
    crear_router_presupuestos,
)
from tests.application.dobles import (
    InMemoryEtiquetaRepository,
    InMemoryGastoRepository,
    InMemoryPresupuestoRepository,
)

RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
RAIZ_PRESENTATION = RAIZ_PROYECTO / "src" / "finanzas_pwa" / "presentation"
RAW_PYDANTIC = RAIZ_PROYECTO / "docs" / "deps" / "raw" / "pydantic.txt"
RAW_FASTAPI = RAIZ_PROYECTO / "docs" / "deps" / "raw" / "fastapi.txt"


def test_contract_esquemas_presupuestos_contra_pydantic_y_raw_24() -> None:
    """Valida vía AST, inspect.signature y docs/deps/raw/pydantic.txt los esquemas (#24)."""
    contenido_raw = RAW_PYDANTIC.read_text(encoding="utf-8")
    for simbolo in (
        "pydantic:BaseModel",
        "pydantic:Field",
        "pydantic:ConfigDict",
        "pydantic:field_validator",
    ):
        assert simbolo in contenido_raw

    firma_field = inspect.signature(pydantic.Field)
    parametros_validos_field = {
        nombre
        for nombre, param in firma_field.parameters.items()
        if param.kind != inspect.Parameter.VAR_KEYWORD
    }
    assert ESPECIFICACIONES_FIELD_PRESUPUESTOS
    for nombre_campo, kwargs_field in ESPECIFICACIONES_FIELD_PRESUPUESTOS.items():
        assert set(kwargs_field.keys()).issubset(parametros_validos_field), nombre_campo
        firma_field.bind(**kwargs_field)
        info = pydantic.Field(**kwargs_field)
        assert info is not None

    firma_validator = inspect.signature(pydantic.field_validator)
    archivo_esquemas = RAIZ_PRESENTATION / "esquemas_presupuestos.py"
    arbol = ast.parse(archivo_esquemas.read_text(encoding="utf-8"), filename=str(archivo_esquemas))
    llamadas_field = 0
    llamadas_validator = 0
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name):
            if nodo.func.id == "Field":
                llamadas_field += 1
                for kw in nodo.keywords:
                    assert kw.arg in parametros_validos_field, (
                        f"Kwarg inválido en Field de esquemas_presupuestos.py: {kw.arg}"
                    )
            elif nodo.func.id == "field_validator":
                llamadas_validator += 1
                for kw in nodo.keywords:
                    assert kw.arg in firma_validator.parameters, (
                        f"Kwarg inválido en field_validator de esquemas_presupuestos.py: {kw.arg}"
                    )

    assert llamadas_field >= 20
    assert llamadas_validator >= 5

    for modelo in (
        PresupuestoRequest,
        RepetirPresupuestoRequest,
        EstadoPresupuestoResponse,
    ):
        assert issubclass(modelo, pydantic.BaseModel)
        assert modelo.model_config.get("extra") == "forbid"
        assert inspect.signature(modelo) is not None


def test_contract_router_presupuestos_contra_fastapi_y_raw_24() -> None:
    """Valida router /api/presupuestos contra inspect.signature y raw/fastapi.txt (#24)."""
    contenido_raw = RAW_FASTAPI.read_text(encoding="utf-8")
    for simbolo in ("fastapi:APIRouter", "fastapi:Depends", "fastapi:Response"):
        assert simbolo in contenido_raw

    firma_router = inspect.signature(fastapi.APIRouter.__init__)
    params = construir_parametros_router(prefix="/api/presupuestos", tags=["presupuestos"])
    assert set(params.keys()).issubset(set(firma_router.parameters.keys()))
    firma_router.bind(None, **params)
    router_vacio = fastapi.APIRouter(**params)
    assert router_vacio.prefix == "/api/presupuestos"

    servicio = GestionarPresupuestos(
        presupuesto_repo=InMemoryPresupuestoRepository(),
        gasto_repo=InMemoryGastoRepository(),
        etiqueta_repo=InMemoryEtiquetaRepository(),
    )
    router_real = crear_router_presupuestos(gestionar_presupuestos=servicio)
    assert router_real.prefix == "/api/presupuestos"

    rutas_metodos: set[tuple[str, str]] = set()
    for ruta in router_real.routes:
        if isinstance(ruta, fastapi.routing.APIRoute):
            for metodo in ruta.methods:
                rutas_metodos.add((metodo, ruta.path))

    assert ("GET", "/api/presupuestos") in rutas_metodos
    assert ("POST", "/api/presupuestos") in rutas_metodos
    assert ("PUT", "/api/presupuestos/{presupuesto_id}") in rutas_metodos
    assert ("DELETE", "/api/presupuestos/{presupuesto_id}") in rutas_metodos
    assert ("POST", "/api/presupuestos/{presupuesto_id}/repetir") in rutas_metodos


def test_bordes_esquemas_presupuestos_24() -> None:
    """Cubre bordes de validación y serialización de los esquemas de presupuestos (#24)."""
    presupuesto_sin_id = Presupuesto(
        nombre="Mercado",
        etiqueta="mercado",
        monto_cop=500000,
        desde=date(2026, 12, 1),
        hasta=date(2026, 12, 31),
    )
    estado_sin_id = EstadoPresupuesto(
        presupuesto=presupuesto_sin_id,
        gastado_cop=0,
        restante_cop=500000,
        porcentaje_consumido=0.0,
        dias_totales=31,
        dias_transcurridos=10,
        dias_restantes=21,
        porcentaje_tiempo=32.26,
        proyeccion_cierre_cop=0,
        fase=FasePresupuesto.EN_CURSO,
        semaforo=SemaforoPresupuesto.OK,
        conteo_gastos=0,
    )
    with pytest.raises(ValueError, match="id"):
        EstadoPresupuestoResponse.desde_estado(estado_sin_id)

    presupuesto_con_id = Presupuesto(
        id=4,
        nombre="Mercado",
        etiqueta="mercado",
        monto_cop=500000,
        desde=date(2026, 12, 1),
        hasta=date(2026, 12, 31),
    )
    estado_con_id = EstadoPresupuesto(
        presupuesto=presupuesto_con_id,
        gastado_cop=0,
        restante_cop=500000,
        porcentaje_consumido=0.0,
        dias_totales=31,
        dias_transcurridos=10,
        dias_restantes=21,
        porcentaje_tiempo=32.26,
        proyeccion_cierre_cop=0,
        fase=FasePresupuesto.EN_CURSO,
        semaforo=SemaforoPresupuesto.OK,
        conteo_gastos=0,
    )
    resp_fallback = EstadoPresupuestoResponse.desde_estado(estado_con_id)
    assert resp_fallback.etiqueta_nombre_visible == "mercado"

    with pytest.raises(pydantic.ValidationError):
        PresupuestoRequest(
            nombre="   ",
            etiqueta="mercado",
            monto_cop=500000,
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
        )

    with pytest.raises(pydantic.ValidationError):
        PresupuestoRequest(
            nombre="Mercado",
            etiqueta="   ",
            monto_cop=500000,
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
        )

    with pytest.raises(pydantic.ValidationError):
        PresupuestoRequest(
            nombre="Mercado",
            etiqueta="mercado",
            monto_cop=True,
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
        )

    with pytest.raises(pydantic.ValidationError):
        PresupuestoRequest(
            nombre="Mercado",
            etiqueta="mercado",
            monto_cop=500000,
            desde=12345,  # type: ignore[arg-type]
            hasta=date(2026, 12, 31),
        )

    rep_vacio = RepetirPresupuestoRequest()
    assert rep_vacio.nombre is None
    assert rep_vacio.monto_cop is None
    assert rep_vacio.desde is None
    assert rep_vacio.hasta is None

    with pytest.raises(pydantic.ValidationError):
        RepetirPresupuestoRequest(nombre="   ")

    with pytest.raises(pydantic.ValidationError):
        RepetirPresupuestoRequest(monto_cop=False)

    with pytest.raises(pydantic.ValidationError):
        RepetirPresupuestoRequest(desde=True)  # type: ignore[arg-type]
