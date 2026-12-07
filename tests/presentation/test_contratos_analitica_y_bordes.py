"""Contract tests sin mocks de analítica y exportación contra FastAPI y Pydantic (#10)."""

import ast
import inspect
from datetime import date
from pathlib import Path

import fastapi
import pydantic
import pytest

from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    DesgloseItem,
    Gasto,
    GastoRecurrenteItem,
    MetodoPago,
    Pagador,
    ResumenAnalitico,
    SerieMensualItem,
    TopHormigaItem,
)
from finanzas_pwa.presentation import (
    ESPECIFICACIONES_FIELD_ANALITICA,
    DesgloseItemResponse,
    GastoRecurrenteItemResponse,
    ResumenAnaliticoResponse,
    SerieMensualItemResponse,
    TopHormigaItemResponse,
    construir_parametros_response,
    construir_parametros_router,
)

RAIZ_PRESENTATION = Path(__file__).resolve().parents[2] / "src" / "finanzas_pwa" / "presentation"


def test_contract_pydantic_esquemas_analitica_contra_inspect_signature_10() -> None:
    """Verifica Field y BaseModel de esquemas_analitica.py contra inspect.signature (#10)."""
    firma_field = inspect.signature(pydantic.Field)
    parametros_validos_field = {
        nombre
        for nombre, param in firma_field.parameters.items()
        if param.kind != inspect.Parameter.VAR_KEYWORD
    }

    assert ESPECIFICACIONES_FIELD_ANALITICA
    for nombre_campo, kwargs_field in ESPECIFICACIONES_FIELD_ANALITICA.items():
        assert set(kwargs_field.keys()).issubset(parametros_validos_field), nombre_campo
        firma_field.bind(**kwargs_field)
        info = pydantic.Field(**kwargs_field)
        assert info is not None

    archivo_esquemas = RAIZ_PRESENTATION / "esquemas_analitica.py"
    arbol = ast.parse(archivo_esquemas.read_text(encoding="utf-8"), filename=str(archivo_esquemas))
    llamadas_field = 0
    for nodo in ast.walk(arbol):
        if (
            isinstance(nodo, ast.Call)
            and isinstance(nodo.func, ast.Name)
            and nodo.func.id == "Field"
        ):
            llamadas_field += 1
            for kw in nodo.keywords:
                assert kw.arg in parametros_validos_field, (
                    f"Kwarg inválido en Field de esquemas_analitica.py: {kw.arg}"
                )
    assert llamadas_field >= 20

    modelos = (
        DesgloseItemResponse,
        SerieMensualItemResponse,
        TopHormigaItemResponse,
        GastoRecurrenteItemResponse,
        ResumenAnaliticoResponse,
    )
    for modelo in modelos:
        assert issubclass(modelo, pydantic.BaseModel)
        assert inspect.signature(modelo) is not None
        assert modelo.model_config.get("extra") == "forbid"


def test_contract_apirouter_y_response_analitica_y_exportacion_10() -> None:
    """Verifica APIRouter y Response para analítica/exportación contra inspect.signature (#10)."""
    firma_router = inspect.signature(fastapi.APIRouter.__init__)
    for prefix, tags in (
        ("/api/analitica", ["analitica"]),
        ("/api/exportar", ["exportacion"]),
    ):
        params_router = construir_parametros_router(prefix=prefix, tags=tags)
        assert set(params_router.keys()).issubset(set(firma_router.parameters.keys()))
        firma_router.bind(None, **params_router)
        router_real = fastapi.APIRouter(**params_router)
        assert router_real.prefix == prefix

    firma_response = inspect.signature(fastapi.Response.__init__)
    casos_descarga = (
        (
            b"\xef\xbb\xbfid;fecha\r\n",
            "text/csv; charset=utf-8",
            'attachment; filename="gastos_2026-12-01_2026-12-31.csv"',
        ),
        (
            b"---\ntipo: reporte_gastos_finanzas_pwa\n---\n",
            "text/markdown; charset=utf-8",
            'attachment; filename="gastos_2026-12-01_2026-12-31.md"',
        ),
    )
    for contenido, media_type, disposicion in casos_descarga:
        params_resp = construir_parametros_response(
            content=contenido,
            status_code=200,
            headers={"Content-Disposition": disposicion},
            media_type=media_type,
        )
        assert set(params_resp.keys()).issubset(set(firma_response.parameters.keys()))
        firma_response.bind(None, **params_resp)
        resp_real = fastapi.Response(**params_resp)
        assert resp_real.status_code == 200
        assert resp_real.headers["content-type"] == media_type
        assert resp_real.headers["content-disposition"] == disposicion
        assert resp_real.body == contenido


def test_bordes_serializacion_resumen_analitico_y_extra_forbid_10() -> None:
    """Valida proyección completa desde ResumenAnalitico y rechazo de campos extra (#10)."""
    gasto = Gasto(
        id=1,
        fecha=date(2026, 12, 7),
        descripcion="Café",
        monto_cop=10000,
        categoria=Categoria.ALIMENTACION,
        etiquetas=("cafe",),
        beneficiario=Beneficiario.DANIEL,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.EFECTIVO,
        es_hormiga=True,
    )
    resumen = ResumenAnalitico(
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        dias_periodo=31,
        total_cop=10000,
        conteo=1,
        ticket_promedio_cop=10000.0,
        gasto_diario_promedio_cop=322.58,
        total_hormiga_cop=10000,
        conteo_hormiga=1,
        porcentaje_hormiga=100.0,
        por_categoria=(DesgloseItem("Alimentación", 10000, 100.0, 1, 10000.0),),
        por_etiqueta=(DesgloseItem("cafe", 10000, 100.0, 1, 10000.0),),
        por_beneficiario=(DesgloseItem("Daniel", 10000, 100.0, 1, 10000.0),),
        por_pagador=(DesgloseItem("Compartido", 10000, 100.0, 1, 10000.0),),
        por_metodo_pago=(DesgloseItem("Efectivo", 10000, 100.0, 1, 10000.0),),
        serie_mensual=(SerieMensualItem("2026-12", 10000, 1, 10000, -12.5),),
        top_hormiga=(TopHormigaItem("Café", 10000, 1),),
        gastos_recurrentes=(GastoRecurrenteItem("cafe", 3, 30000, 10000.0),),
        top_gastos_individuales=(gasto,),
    )

    proyectado = ResumenAnaliticoResponse.desde_modelo(resumen)
    assert proyectado.total_cop == 10000
    assert proyectado.serie_mensual[0].variacion_pct == -12.5
    assert proyectado.top_gastos_individuales[0].id == 1

    with pytest.raises(pydantic.ValidationError):
        DesgloseItemResponse.model_validate(
            {
                "clave": "Alimentación",
                "total_cop": 10000,
                "porcentaje": 100.0,
                "conteo": 1,
                "promedio_cop": 10000.0,
                "campo_extra": "prohibido",
            }
        )
