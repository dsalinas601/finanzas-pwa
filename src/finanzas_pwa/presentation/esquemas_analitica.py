"""Esquemas Pydantic HTTP estrictos para la proyección analítica (GET /api/analitica)."""

from datetime import date
from typing import Self

from pydantic import BaseModel, Field

from finanzas_pwa.domain import (
    MAX_LONGITUD_DESCRIPCION,
    DesgloseItem,
    GastoRecurrenteItem,
    ResumenAnalitico,
    SerieMensualItem,
    TopHormigaItem,
)
from finanzas_pwa.presentation.esquemas import (
    CONFIG_HTTP_ESTRICTO,
    FieldParams,
    construir_parametros_field,
)
from finanzas_pwa.presentation.esquemas_recursos import GastoResponse

ESPECIFICACIONES_FIELD_ANALITICA: dict[str, FieldParams] = {
    "clave": construir_parametros_field(
        min_length=1,
        description="Nombre de la dimensión agregada (categoría, etiqueta, beneficiario, etc.).",
    ),
    "total_cop": construir_parametros_field(
        ge=0,
        description="Monto acumulado en pesos colombianos (COP).",
    ),
    "porcentaje": construir_parametros_field(
        ge=0,
        description="Porcentaje que representa el subtotal respecto al total general.",
    ),
    "conteo": construir_parametros_field(
        ge=0,
        description="Cantidad de movimientos incluidos en la agregación.",
    ),
    "promedio_cop": construir_parametros_field(
        ge=0,
        description="Valor promedio en pesos colombianos (COP).",
    ),
    "mes": construir_parametros_field(
        min_length=7,
        max_length=7,
        description="Mes calendario en formato YYYY-MM.",
    ),
    "variacion_pct": construir_parametros_field(
        default=None,
        description="Variación porcentual respecto al mes inmediatamente anterior, o null.",
    ),
    "descripcion_top": construir_parametros_field(
        min_length=1,
        max_length=MAX_LONGITUD_DESCRIPCION,
        description="Descripción representativa acumulada en el ranking.",
    ),
    "conteo_positivo": construir_parametros_field(
        ge=1,
        description="Número de ocurrencias (>= 1) en el periodo.",
    ),
    "dias_periodo": construir_parametros_field(
        ge=1,
        description="Cantidad inclusiva de días calendario cubiertos por el periodo.",
    ),
    "porcentaje_hormiga": construir_parametros_field(
        ge=0,
        le=100,
        description="Porcentaje de gastos hormiga sobre el total del periodo (0..100).",
    ),
    "periodo_fecha": construir_parametros_field(
        description="Fecha límite del periodo analizado en zona horaria America/Bogota.",
    ),
}


class DesgloseItemResponse(BaseModel):
    """Resumen agregado de una dimensión analítica (categoría, etiqueta, beneficiario, etc.)."""

    model_config = CONFIG_HTTP_ESTRICTO

    clave: str = Field(
        min_length=1,
        description="Nombre de la dimensión agregada.",
    )
    total_cop: int = Field(
        ge=0,
        description="Monto acumulado en pesos colombianos (COP).",
    )
    porcentaje: float = Field(
        ge=0,
        description="Porcentaje respecto al total general del periodo.",
    )
    conteo: int = Field(
        ge=0,
        description="Cantidad de movimientos en la dimensión.",
    )
    promedio_cop: float = Field(
        ge=0,
        description="Ticket promedio en COP dentro de la dimensión.",
    )

    @classmethod
    def desde_modelo(cls, item: DesgloseItem) -> Self:
        """Proyecta un DesgloseItem del dominio hacia la respuesta HTTP."""
        return cls(
            clave=item.clave,
            total_cop=item.total_cop,
            porcentaje=item.porcentaje,
            conteo=item.conteo,
            promedio_cop=item.promedio_cop,
        )


class SerieMensualItemResponse(BaseModel):
    """Totales agregados de un mes calendario dentro del rango analizado."""

    model_config = CONFIG_HTTP_ESTRICTO

    mes: str = Field(
        min_length=7,
        max_length=7,
        description="Mes calendario en formato YYYY-MM.",
    )
    total_cop: int = Field(
        ge=0,
        description="Total gastado en el mes en pesos colombianos (COP).",
    )
    conteo: int = Field(
        ge=0,
        description="Cantidad de movimientos registrados en el mes.",
    )
    total_hormiga_cop: int = Field(
        ge=0,
        description="Total de gastos marcados como hormiga en el mes (COP).",
    )
    variacion_pct: float | None = Field(
        default=None,
        description="Variación porcentual frente al mes anterior o null si no aplica.",
    )

    @classmethod
    def desde_modelo(cls, item: SerieMensualItem) -> Self:
        """Proyecta un SerieMensualItem del dominio hacia la respuesta HTTP."""
        return cls(
            mes=item.mes,
            total_cop=item.total_cop,
            conteo=item.conteo,
            total_hormiga_cop=item.total_hormiga_cop,
            variacion_pct=item.variacion_pct,
        )


class TopHormigaItemResponse(BaseModel):
    """Elemento acumulado del top 10 de gastos hormiga por descripción."""

    model_config = CONFIG_HTTP_ESTRICTO

    descripcion: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_DESCRIPCION,
        description="Descripción representativa del gasto hormiga.",
    )
    monto_acumulado_cop: int = Field(
        ge=0,
        description="Monto acumulado en COP para la descripción hormiga.",
    )
    conteo: int = Field(
        ge=1,
        description="Cantidad de repeticiones del gasto hormiga en el periodo.",
    )

    @classmethod
    def desde_modelo(cls, item: TopHormigaItem) -> Self:
        """Proyecta un TopHormigaItem del dominio hacia la respuesta HTTP."""
        return cls(
            descripcion=item.descripcion,
            monto_acumulado_cop=item.monto_acumulado_cop,
            conteo=item.conteo,
        )


class GastoRecurrenteItemResponse(BaseModel):
    """Descripción normalizada repetida con frecuencia >= 3 en el periodo."""

    model_config = CONFIG_HTTP_ESTRICTO

    descripcion_normalizada: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_DESCRIPCION,
        description="Descripción normalizada sin tildes ni mayúsculas.",
    )
    frecuencia: int = Field(
        ge=1,
        description="Número de apariciones dentro del periodo.",
    )
    monto_acumulado_cop: int = Field(
        ge=0,
        description="Monto acumulado en COP de las apariciones recurrentes.",
    )
    promedio_cop: float = Field(
        ge=0,
        description="Monto promedio por ocurrencia en COP.",
    )

    @classmethod
    def desde_modelo(cls, item: GastoRecurrenteItem) -> Self:
        """Proyecta un GastoRecurrenteItem del dominio hacia la respuesta HTTP."""
        return cls(
            descripcion_normalizada=item.descripcion_normalizada,
            frecuencia=item.frecuencia,
            monto_acumulado_cop=item.monto_acumulado_cop,
            promedio_cop=item.promedio_cop,
        )


class ResumenAnaliticoResponse(BaseModel):
    """Proyección HTTP completa del ResumenAnalitico calculado en dominio."""

    model_config = CONFIG_HTTP_ESTRICTO

    periodo_desde: date = Field(
        description="Fecha inicial inclusiva del periodo analizado (America/Bogota).",
    )
    periodo_hasta: date = Field(
        description="Fecha final inclusiva del periodo analizado (America/Bogota).",
    )
    dias_periodo: int = Field(
        ge=1,
        description="Cantidad inclusiva de días del periodo analizado.",
    )
    total_cop: int = Field(
        ge=0,
        description="Total acumulado en COP de los gastos filtrados.",
    )
    conteo: int = Field(
        ge=0,
        description="Cantidad total de gastos filtrados en el periodo.",
    )
    ticket_promedio_cop: float = Field(
        ge=0,
        description="Promedio por movimiento en COP.",
    )
    gasto_diario_promedio_cop: float = Field(
        ge=0,
        description="Promedio diario en COP respecto a los días del periodo.",
    )
    total_hormiga_cop: int = Field(
        ge=0,
        description="Total acumulado en COP de los gastos marcados como hormiga.",
    )
    conteo_hormiga: int = Field(
        ge=0,
        description="Cantidad de gastos marcados como hormiga.",
    )
    porcentaje_hormiga: float = Field(
        ge=0,
        le=100,
        description="Porcentaje de gastos hormiga respecto al total general.",
    )
    por_categoria: list[DesgloseItemResponse] = Field(
        description="Desglose ordenado por total descendente según categoría.",
    )
    por_etiqueta: list[DesgloseItemResponse] = Field(
        description="Desglose por etiqueta (totales no excluyentes).",
    )
    por_beneficiario: list[DesgloseItemResponse] = Field(
        description="Desglose ordenado por total descendente según beneficiario.",
    )
    por_pagador: list[DesgloseItemResponse] = Field(
        description="Desglose por pagador (insumo para conciliación externa).",
    )
    por_metodo_pago: list[DesgloseItemResponse] = Field(
        description="Desglose ordenado por total descendente según método de pago.",
    )
    serie_mensual: list[SerieMensualItemResponse] = Field(
        description="Serie mensual completa del rango con variación porcentual.",
    )
    top_hormiga: list[TopHormigaItemResponse] = Field(
        description="Top 10 descripciones de gastos hormiga por monto acumulado.",
    )
    gastos_recurrentes: list[GastoRecurrenteItemResponse] = Field(
        description="Descripciones normalizadas repetidas >= 3 veces en el periodo.",
    )
    top_gastos_individuales: list[GastoResponse] = Field(
        description="Top 10 gastos individuales más altos del periodo.",
    )

    @classmethod
    def desde_modelo(cls, resumen: ResumenAnalitico) -> Self:
        """Proyecta un ResumenAnalitico del dominio hacia la respuesta HTTP."""
        return cls(
            periodo_desde=resumen.periodo_desde,
            periodo_hasta=resumen.periodo_hasta,
            dias_periodo=resumen.dias_periodo,
            total_cop=resumen.total_cop,
            conteo=resumen.conteo,
            ticket_promedio_cop=resumen.ticket_promedio_cop,
            gasto_diario_promedio_cop=resumen.gasto_diario_promedio_cop,
            total_hormiga_cop=resumen.total_hormiga_cop,
            conteo_hormiga=resumen.conteo_hormiga,
            porcentaje_hormiga=resumen.porcentaje_hormiga,
            por_categoria=[DesgloseItemResponse.desde_modelo(i) for i in resumen.por_categoria],
            por_etiqueta=[DesgloseItemResponse.desde_modelo(i) for i in resumen.por_etiqueta],
            por_beneficiario=[
                DesgloseItemResponse.desde_modelo(i) for i in resumen.por_beneficiario
            ],
            por_pagador=[DesgloseItemResponse.desde_modelo(i) for i in resumen.por_pagador],
            por_metodo_pago=[DesgloseItemResponse.desde_modelo(i) for i in resumen.por_metodo_pago],
            serie_mensual=[SerieMensualItemResponse.desde_modelo(i) for i in resumen.serie_mensual],
            top_hormiga=[TopHormigaItemResponse.desde_modelo(i) for i in resumen.top_hormiga],
            gastos_recurrentes=[
                GastoRecurrenteItemResponse.desde_modelo(i) for i in resumen.gastos_recurrentes
            ],
            top_gastos_individuales=[
                GastoResponse.desde_entidad(g) for g in resumen.top_gastos_individuales
            ],
        )
