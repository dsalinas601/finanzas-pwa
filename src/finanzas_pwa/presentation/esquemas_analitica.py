"""Esquemas Pydantic HTTP estrictos para la proyección analítica (GET /api/analitica)."""

from datetime import date
from typing import Self

from pydantic import BaseModel, Field

from finanzas_pwa.domain import (
    MAX_LONGITUD_DESCRIPCION,
    DesgloseItem,
    GastoRecurrenteItem,
    PuntoDiarioAcumulado,
    ResumenAnalitico,
    SerieMensualItem,
    TendenciaCategoriaItem,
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
    "dias_transcurridos": construir_parametros_field(
        ge=0,
        description="Cantidad de días transcurridos del periodo hasta la fecha de referencia.",
    ),
    "porcentaje_hormiga": construir_parametros_field(
        ge=0,
        le=100,
        description="Porcentaje de gastos hormiga sobre el total del periodo (0..100).",
    ),
    "periodo_fecha": construir_parametros_field(
        description="Fecha límite del periodo analizado en zona horaria America/Bogota.",
    ),
    "proyeccion_cierre_cop": construir_parametros_field(
        default=None,
        ge=0,
        description="Proyección lineal de cierre del mes calendario en curso en COP, o null.",
    ),
    "total_periodo_anterior_cop": construir_parametros_field(
        default=0,
        ge=0,
        description="Total acumulado en COP durante el periodo anterior equivalente.",
    ),
    "total_anterior_misma_fecha_cop": construir_parametros_field(
        default=0,
        ge=0,
        description="Total acumulado en COP del periodo anterior equivalente hasta el mismo corte.",
    ),
    "variacion_vs_anterior_pct": construir_parametros_field(
        default=None,
        description=(
            "Variación porcentual frente al acumulado equivalente del periodo anterior, o null."
        ),
    ),
    "dia_periodo": construir_parametros_field(
        ge=1,
        description="Número de día dentro del periodo analizado (1..N).",
    ),
    "fecha_punto": construir_parametros_field(
        description="Fecha calendario del punto diario en formato YYYY-MM-DD.",
    ),
    "acumulado_actual_cop": construir_parametros_field(
        default=None,
        ge=0,
        description="Gasto acumulado en COP del periodo actual hasta el día, o null si es futuro.",
    ),
    "acumulado_anterior_cop": construir_parametros_field(
        ge=0,
        description="Gasto acumulado en COP del periodo anterior equivalente hasta el día.",
    ),
    "serie_ultimos_6_meses": construir_parametros_field(
        default_factory=list,
        description="Serie fija de los últimos 6 meses calendario hasta el mes de periodo_hasta.",
    ),
    "serie_diaria_acumulada": construir_parametros_field(
        default_factory=list,
        description="Serie diaria acumulada comparativa del periodo actual vs periodo anterior.",
    ),
    "categoria_tendencia": construir_parametros_field(
        min_length=1,
        description="Nombre de la categoría analizada en el comparativo histórico.",
    ),
    "total_actual_cop": construir_parametros_field(
        ge=0,
        description="Total gastado en la categoría durante el periodo actual (COP).",
    ),
    "promedio_3m_cop": construir_parametros_field(
        ge=0,
        description="Promedio mensual en COP de los 3 meses calendario inmediatamente previos.",
    ),
    "tendencia_categorias": construir_parametros_field(
        default_factory=list,
        description="Comparativo por categoría del periodo actual vs promedio de 3 meses previos.",
    ),
    "gastos_recurrentes_90d": construir_parametros_field(
        default_factory=list,
        description="Descripciones normalizadas repetidas >= 3 veces en los últimos 90 días.",
    ),
    "total_fijo_cop": construir_parametros_field(
        default=0,
        ge=0,
        description="Total acumulado en COP de los gastos marcados como fijos.",
    ),
    "conteo_fijo": construir_parametros_field(
        default=0,
        ge=0,
        description="Cantidad de gastos marcados como fijos en el periodo.",
    ),
    "porcentaje_fijo": construir_parametros_field(
        default=0.0,
        ge=0,
        le=100,
        description="Porcentaje de gastos fijos sobre el total del periodo (0..100).",
    ),
    "total_variable_cop": construir_parametros_field(
        default=0,
        ge=0,
        description="Total acumulado en COP de los gastos variables (no fijos).",
    ),
    "por_dia_semana": construir_parametros_field(
        default_factory=list,
        description="Desglose ordenado de Lunes a Domingo según día de la semana.",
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
    total_fijo_cop: int = Field(
        default=0,
        ge=0,
        description="Total de gastos fijos en el mes (COP).",
    )
    total_variable_cop: int = Field(
        default=0,
        ge=0,
        description="Total de gastos variables en el mes (COP).",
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
            total_fijo_cop=item.total_fijo_cop,
            total_variable_cop=item.total_variable_cop,
        )


class PuntoDiarioAcumuladoResponse(BaseModel):
    """Punto diario comparativo de ritmo acumulado actual vs periodo anterior."""

    model_config = CONFIG_HTTP_ESTRICTO

    dia: int = Field(
        ge=1,
        description="Número de día dentro del periodo analizado (1..N).",
    )
    fecha: date = Field(
        description="Fecha calendario del punto diario en formato YYYY-MM-DD.",
    )
    acumulado_actual_cop: int | None = Field(
        default=None,
        ge=0,
        description="Gasto acumulado en COP del periodo actual hasta el día, o null si es futuro.",
    )
    acumulado_anterior_cop: int = Field(
        ge=0,
        description="Gasto acumulado en COP del periodo anterior equivalente hasta el día.",
    )

    @classmethod
    def desde_modelo(cls, item: PuntoDiarioAcumulado) -> Self:
        """Proyecta un PuntoDiarioAcumulado del dominio hacia la respuesta HTTP."""
        return cls(
            dia=item.dia,
            fecha=item.fecha,
            acumulado_actual_cop=item.acumulado_actual_cop,
            acumulado_anterior_cop=item.acumulado_anterior_cop,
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


class TendenciaCategoriaItemResponse(BaseModel):
    """Comparativo de gasto por categoría del periodo actual vs promedio de 3 meses previos."""

    model_config = CONFIG_HTTP_ESTRICTO

    categoria: str = Field(
        min_length=1,
        description="Nombre de la categoría analizada.",
    )
    total_actual_cop: int = Field(
        ge=0,
        description="Total gastado en la categoría durante el periodo actual (COP).",
    )
    promedio_3m_cop: float = Field(
        ge=0,
        description="Promedio mensual en COP de los 3 meses calendario inmediatamente previos.",
    )
    variacion_pct: float | None = Field(
        default=None,
        description="Variación porcentual frente al promedio de 3 meses previos, o null.",
    )

    @classmethod
    def desde_modelo(cls, item: TendenciaCategoriaItem) -> Self:
        """Proyecta un TendenciaCategoriaItem del dominio hacia la respuesta HTTP."""
        return cls(
            categoria=item.categoria,
            total_actual_cop=item.total_actual_cop,
            promedio_3m_cop=item.promedio_3m_cop,
            variacion_pct=item.variacion_pct,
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
    dias_transcurridos: int = Field(
        ge=0,
        description="Cantidad de días transcurridos del periodo hasta la fecha de referencia.",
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
        description="Promedio diario en COP respecto a los días transcurridos del periodo.",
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
    proyeccion_cierre_cop: int | None = Field(
        default=None,
        ge=0,
        description="Proyección lineal de cierre del mes calendario en curso en COP, o null.",
    )
    total_periodo_anterior_cop: int = Field(
        default=0,
        ge=0,
        description="Total acumulado en COP durante el periodo anterior equivalente.",
    )
    total_anterior_misma_fecha_cop: int = Field(
        default=0,
        ge=0,
        description="Total acumulado en COP del periodo anterior equivalente hasta el mismo corte.",
    )
    variacion_vs_anterior_pct: float | None = Field(
        default=None,
        description=(
            "Variación porcentual frente al acumulado equivalente del periodo anterior, o null."
        ),
    )
    serie_ultimos_6_meses: list[SerieMensualItemResponse] = Field(
        default_factory=list,
        description="Serie fija de los últimos 6 meses calendario hasta el mes de periodo_hasta.",
    )
    serie_diaria_acumulada: list[PuntoDiarioAcumuladoResponse] = Field(
        default_factory=list,
        description="Serie diaria acumulada comparativa del periodo actual vs periodo anterior.",
    )
    tendencia_categorias: list[TendenciaCategoriaItemResponse] = Field(
        default_factory=list,
        description="Comparativo por categoría del periodo actual vs promedio de 3 meses previos.",
    )
    gastos_recurrentes_90d: list[GastoRecurrenteItemResponse] = Field(
        default_factory=list,
        description="Descripciones normalizadas repetidas >= 3 veces en los últimos 90 días.",
    )
    total_fijo_cop: int = Field(
        default=0,
        ge=0,
        description="Total acumulado en COP de los gastos marcados como fijos.",
    )
    conteo_fijo: int = Field(
        default=0,
        ge=0,
        description="Cantidad de gastos marcados como fijos en el periodo.",
    )
    porcentaje_fijo: float = Field(
        default=0.0,
        ge=0,
        le=100,
        description="Porcentaje de gastos fijos respecto al total del periodo.",
    )
    total_variable_cop: int = Field(
        default=0,
        ge=0,
        description="Total acumulado en COP de los gastos variables (no fijos).",
    )
    por_dia_semana: list[DesgloseItemResponse] = Field(
        default_factory=list,
        description="Desglose ordenado de Lunes a Domingo según día de la semana.",
    )

    @classmethod
    def desde_modelo(cls, resumen: ResumenAnalitico) -> Self:
        """Proyecta un ResumenAnalitico del dominio hacia la respuesta HTTP."""
        return cls(
            periodo_desde=resumen.periodo_desde,
            periodo_hasta=resumen.periodo_hasta,
            dias_periodo=resumen.dias_periodo,
            dias_transcurridos=resumen.dias_transcurridos,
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
            proyeccion_cierre_cop=resumen.proyeccion_cierre_cop,
            total_periodo_anterior_cop=resumen.total_periodo_anterior_cop,
            total_anterior_misma_fecha_cop=resumen.total_anterior_misma_fecha_cop,
            variacion_vs_anterior_pct=resumen.variacion_vs_anterior_pct,
            serie_ultimos_6_meses=[
                SerieMensualItemResponse.desde_modelo(i) for i in resumen.serie_ultimos_6_meses
            ],
            serie_diaria_acumulada=[
                PuntoDiarioAcumuladoResponse.desde_modelo(i) for i in resumen.serie_diaria_acumulada
            ],
            tendencia_categorias=[
                TendenciaCategoriaItemResponse.desde_modelo(i) for i in resumen.tendencia_categorias
            ],
            gastos_recurrentes_90d=[
                GastoRecurrenteItemResponse.desde_modelo(i) for i in resumen.gastos_recurrentes_90d
            ],
            total_fijo_cop=resumen.total_fijo_cop,
            conteo_fijo=resumen.conteo_fijo,
            porcentaje_fijo=resumen.porcentaje_fijo,
            total_variable_cop=resumen.total_variable_cop,
            por_dia_semana=[DesgloseItemResponse.desde_modelo(i) for i in resumen.por_dia_semana],
        )
