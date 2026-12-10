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
    PuntoDiarioAcumulado,
    ResumenAnalitico,
    SerieMensualItem,
    TendenciaCategoriaItem,
    TopHormigaItem,
)
from finanzas_pwa.presentation import (
    ESPECIFICACIONES_FIELD_ANALITICA,
    DesgloseItemResponse,
    GastoRecurrenteItemResponse,
    PuntoDiarioAcumuladoResponse,
    ResumenAnaliticoResponse,
    SerieMensualItemResponse,
    TendenciaCategoriaItemResponse,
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
    assert "dias_transcurridos" in ESPECIFICACIONES_FIELD_ANALITICA
    for campo_17 in (
        "proyeccion_cierre_cop",
        "total_periodo_anterior_cop",
        "total_anterior_misma_fecha_cop",
        "variacion_vs_anterior_pct",
    ):
        assert campo_17 in ESPECIFICACIONES_FIELD_ANALITICA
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
        PuntoDiarioAcumuladoResponse,
        TopHormigaItemResponse,
        GastoRecurrenteItemResponse,
        ResumenAnaliticoResponse,
    )
    for modelo in modelos:
        assert issubclass(modelo, pydantic.BaseModel)
        assert inspect.signature(modelo) is not None
        assert modelo.model_config.get("extra") == "forbid"

    for campo_18 in (
        "dia_periodo",
        "fecha_punto",
        "acumulado_actual_cop",
        "acumulado_anterior_cop",
        "serie_ultimos_6_meses",
        "serie_diaria_acumulada",
    ):
        assert campo_18 in ESPECIFICACIONES_FIELD_ANALITICA

    assert issubclass(TendenciaCategoriaItemResponse, pydantic.BaseModel)
    assert TendenciaCategoriaItemResponse.model_config.get("extra") == "forbid"
    for campo_19 in (
        "categoria_tendencia",
        "total_actual_cop",
        "promedio_3m_cop",
        "tendencia_categorias",
        "gastos_recurrentes_90d",
    ):
        assert campo_19 in ESPECIFICACIONES_FIELD_ANALITICA

    for campo_20 in (
        "total_fijo_cop",
        "conteo_fijo",
        "porcentaje_fijo",
        "total_variable_cop",
    ):
        assert campo_20 in ESPECIFICACIONES_FIELD_ANALITICA

    assert "por_dia_semana" in ESPECIFICACIONES_FIELD_ANALITICA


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
        dias_transcurridos=10,
        total_cop=10000,
        conteo=1,
        ticket_promedio_cop=10000.0,
        gasto_diario_promedio_cop=1000.0,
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
    assert proyectado.dias_transcurridos == 10
    assert proyectado.gasto_diario_promedio_cop == 1000.0
    assert proyectado.proyeccion_cierre_cop is None
    assert proyectado.total_periodo_anterior_cop == 0
    assert proyectado.total_anterior_misma_fecha_cop == 0
    assert proyectado.variacion_vs_anterior_pct is None
    assert proyectado.serie_mensual[0].variacion_pct == -12.5
    assert proyectado.top_gastos_individuales[0].id == 1

    resumen_con_comparativo = ResumenAnalitico(
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        dias_periodo=31,
        dias_transcurridos=10,
        total_cop=10000,
        conteo=1,
        ticket_promedio_cop=10000.0,
        gasto_diario_promedio_cop=1000.0,
        proyeccion_cierre_cop=31000,
        total_periodo_anterior_cop=25000,
        total_anterior_misma_fecha_cop=8000,
        variacion_vs_anterior_pct=25.0,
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
    proyectado_comp = ResumenAnaliticoResponse.desde_modelo(resumen_con_comparativo)
    assert proyectado_comp.proyeccion_cierre_cop == 31000
    assert proyectado_comp.total_periodo_anterior_cop == 25000
    assert proyectado_comp.total_anterior_misma_fecha_cop == 8000
    assert proyectado_comp.variacion_vs_anterior_pct == 25.0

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


def test_bordes_serializacion_serie_6_meses_y_diaria_acumulada_18() -> None:
    """Valida PuntoDiarioAcumuladoResponse y proyección de series nuevas en API (#18)."""
    resumen = ResumenAnalitico(
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        dias_periodo=31,
        dias_transcurridos=10,
        total_cop=10000,
        conteo=1,
        ticket_promedio_cop=10000.0,
        gasto_diario_promedio_cop=1000.0,
        total_hormiga_cop=0,
        conteo_hormiga=0,
        porcentaje_hormiga=0.0,
        por_categoria=(),
        por_etiqueta=(),
        por_beneficiario=(),
        por_pagador=(),
        por_metodo_pago=(),
        serie_mensual=(SerieMensualItem("2026-12", 10000, 1, 0, None),),
        top_hormiga=(),
        gastos_recurrentes=(),
        top_gastos_individuales=(),
        serie_ultimos_6_meses=(
            SerieMensualItem("2026-07", 0, 0, 0, None),
            SerieMensualItem("2026-08", 0, 0, 0, None),
            SerieMensualItem("2026-09", 0, 0, 0, None),
            SerieMensualItem("2026-10", 0, 0, 0, None),
            SerieMensualItem("2026-11", 5000, 1, 0, None),
            SerieMensualItem("2026-12", 10000, 1, 0, 100.0),
        ),
        serie_diaria_acumulada=(
            PuntoDiarioAcumulado(1, date(2026, 12, 1), 10000, 5000),
            PuntoDiarioAcumulado(2, date(2026, 12, 2), None, 5000),
        ),
    )
    proyectado = ResumenAnaliticoResponse.desde_modelo(resumen)
    assert len(proyectado.serie_ultimos_6_meses) == 6
    assert proyectado.serie_ultimos_6_meses[-1].variacion_pct == 100.0
    assert len(proyectado.serie_diaria_acumulada) == 2
    assert proyectado.serie_diaria_acumulada[0].acumulado_actual_cop == 10000
    assert proyectado.serie_diaria_acumulada[1].acumulado_actual_cop is None

    with pytest.raises(pydantic.ValidationError):
        PuntoDiarioAcumuladoResponse.model_validate(
            {
                "dia": 1,
                "fecha": "2026-12-01",
                "acumulado_actual_cop": 1000,
                "acumulado_anterior_cop": 500,
                "extra_no_permitido": 1,
            }
        )


def test_bordes_serializacion_tendencia_categorias_y_recurrentes_90d_19() -> None:
    """Valida TendenciaCategoriaItemResponse y gastos_recurrentes_90d en API (#19)."""
    resumen = ResumenAnalitico(
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        dias_periodo=31,
        dias_transcurridos=10,
        total_cop=10000,
        conteo=1,
        ticket_promedio_cop=10000.0,
        gasto_diario_promedio_cop=1000.0,
        total_hormiga_cop=0,
        conteo_hormiga=0,
        porcentaje_hormiga=0.0,
        por_categoria=(),
        por_etiqueta=(),
        por_beneficiario=(),
        por_pagador=(),
        por_metodo_pago=(),
        serie_mensual=(SerieMensualItem("2026-12", 10000, 1, 0, None),),
        top_hormiga=(),
        gastos_recurrentes=(),
        top_gastos_individuales=(),
        tendencia_categorias=(
            TendenciaCategoriaItem("Alimentación", 10000, 5000.0, 100.0),
            TendenciaCategoriaItem("Salud", 0, 20000.0, -100.0),
        ),
        gastos_recurrentes_90d=(GastoRecurrenteItem("cafe oficina", 3, 30000, 10000.0),),
    )
    proyectado = ResumenAnaliticoResponse.desde_modelo(resumen)
    assert len(proyectado.tendencia_categorias) == 2
    assert proyectado.tendencia_categorias[0].variacion_pct == 100.0
    assert proyectado.tendencia_categorias[1].variacion_pct == -100.0
    assert len(proyectado.gastos_recurrentes_90d) == 1
    assert proyectado.gastos_recurrentes_90d[0].frecuencia == 3

    with pytest.raises(pydantic.ValidationError):
        TendenciaCategoriaItemResponse.model_validate(
            {
                "categoria": "Alimentación",
                "total_actual_cop": 10000,
                "promedio_3m_cop": 5000.0,
                "variacion_pct": 100.0,
                "extra_no_permitido": 1,
            }
        )


def test_bordes_serializacion_fijo_vs_variable_20() -> None:
    """Valida proyección de total_fijo_cop, conteo_fijo, porcentaje_fijo y variable (#20)."""
    resumen = ResumenAnalitico(
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        dias_periodo=31,
        dias_transcurridos=10,
        total_cop=100000,
        conteo=2,
        ticket_promedio_cop=50000.0,
        gasto_diario_promedio_cop=10000.0,
        total_hormiga_cop=0,
        conteo_hormiga=0,
        porcentaje_hormiga=0.0,
        por_categoria=(),
        por_etiqueta=(),
        por_beneficiario=(),
        por_pagador=(),
        por_metodo_pago=(),
        serie_mensual=(SerieMensualItem("2026-12", 100000, 2, 0, None, 70000, 30000),),
        top_hormiga=(),
        gastos_recurrentes=(),
        top_gastos_individuales=(),
        total_fijo_cop=70000,
        conteo_fijo=1,
        porcentaje_fijo=70.0,
        total_variable_cop=30000,
    )
    proyectado = ResumenAnaliticoResponse.desde_modelo(resumen)
    assert proyectado.total_fijo_cop == 70000
    assert proyectado.conteo_fijo == 1
    assert proyectado.porcentaje_fijo == 70.0
    assert proyectado.total_variable_cop == 30000
    assert proyectado.serie_mensual[0].total_fijo_cop == 70000
    assert proyectado.serie_mensual[0].total_variable_cop == 30000


def test_bordes_serializacion_por_dia_semana_21() -> None:
    """Valida proyección de por_dia_semana en ResumenAnaliticoResponse (#21)."""
    resumen = ResumenAnalitico(
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        dias_periodo=31,
        dias_transcurridos=10,
        total_cop=60000,
        conteo=2,
        ticket_promedio_cop=30000.0,
        gasto_diario_promedio_cop=6000.0,
        total_hormiga_cop=0,
        conteo_hormiga=0,
        porcentaje_hormiga=0.0,
        por_categoria=(),
        por_etiqueta=(),
        por_beneficiario=(),
        por_pagador=(),
        por_metodo_pago=(),
        serie_mensual=(SerieMensualItem("2026-12", 60000, 2, 0, None),),
        top_hormiga=(),
        gastos_recurrentes=(),
        top_gastos_individuales=(),
        por_dia_semana=(
            DesgloseItem("Lunes", 60000, 100.0, 2, 30000.0),
            DesgloseItem("Martes", 0, 0.0, 0, 0.0),
            DesgloseItem("Miércoles", 0, 0.0, 0, 0.0),
            DesgloseItem("Jueves", 0, 0.0, 0, 0.0),
            DesgloseItem("Viernes", 0, 0.0, 0, 0.0),
            DesgloseItem("Sábado", 0, 0.0, 0, 0.0),
            DesgloseItem("Domingo", 0, 0.0, 0, 0.0),
        ),
    )
    proyectado = ResumenAnaliticoResponse.desde_modelo(resumen)
    assert [d.clave for d in proyectado.por_dia_semana] == [
        "Lunes",
        "Martes",
        "Miércoles",
        "Jueves",
        "Viernes",
        "Sábado",
        "Domingo",
    ]
    assert proyectado.por_dia_semana[0].total_cop == 60000
    assert proyectado.por_dia_semana[1].promedio_cop == 0.0
