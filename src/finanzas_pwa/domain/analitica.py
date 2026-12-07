"""Motor de agregación analítica pura y determinista en el núcleo de dominio."""

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from finanzas_pwa.domain.entidades import Gasto
from finanzas_pwa.domain.excepciones import ValidacionDominioError

MAX_TOP_HORMIGA = 10
MAX_TOP_GASTOS_INDIVIDUALES = 10
MIN_FRECUENCIA_RECURRENTE = 3


@dataclass(frozen=True)
class DesgloseItem:
    """Resumen agregado de una dimensión (categoría, etiqueta, beneficiario, pagador o método)."""

    clave: str
    total_cop: int
    porcentaje: float
    conteo: int
    promedio_cop: float


@dataclass(frozen=True)
class SerieMensualItem:
    """Totales agregados de un mes calendario dentro del rango analizado."""

    mes: str
    total_cop: int
    conteo: int
    total_hormiga_cop: int
    variacion_pct: float | None


@dataclass(frozen=True)
class TopHormigaItem:
    """Elemento acumulado del ranking de gastos hormiga por descripción."""

    descripcion: str
    monto_acumulado_cop: int
    conteo: int


@dataclass(frozen=True)
class GastoRecurrenteItem:
    """Descripción normalizada repetida con frecuencia mayor o igual al umbral mínimo."""

    descripcion_normalizada: str
    frecuencia: int
    monto_acumulado_cop: int
    promedio_cop: float


@dataclass(frozen=True)
class ResumenAnalitico:
    """Proyección analítica pura e inmutable calculada sobre gastos filtrados en un periodo."""

    periodo_desde: date
    periodo_hasta: date
    dias_periodo: int
    total_cop: int
    conteo: int
    ticket_promedio_cop: float
    gasto_diario_promedio_cop: float
    total_hormiga_cop: int
    conteo_hormiga: int
    porcentaje_hormiga: float
    por_categoria: tuple[DesgloseItem, ...]
    por_etiqueta: tuple[DesgloseItem, ...]
    por_beneficiario: tuple[DesgloseItem, ...]
    por_pagador: tuple[DesgloseItem, ...]
    por_metodo_pago: tuple[DesgloseItem, ...]
    serie_mensual: tuple[SerieMensualItem, ...]
    top_hormiga: tuple[TopHormigaItem, ...]
    gastos_recurrentes: tuple[GastoRecurrenteItem, ...]
    top_gastos_individuales: tuple[Gasto, ...]


def normalizar_descripcion(texto: str) -> str:
    """Normaliza una descripción en minúsculas, sin diacríticos y con espacios colapsados."""
    sin_tildes = "".join(
        caracter
        for caracter in unicodedata.normalize("NFKD", texto.strip().lower())
        if not unicodedata.combining(caracter)
    )
    return " ".join(sin_tildes.split())


def _validar_rango_periodo(periodo_desde: date, periodo_hasta: date) -> tuple[date, date]:
    """Valida que ambos extremos sean fechas válidas y cumplan periodo_desde <= periodo_hasta."""
    if not isinstance(periodo_desde, date) or isinstance(periodo_desde, datetime):
        raise ValidacionDominioError(
            "La fecha inicial del periodo debe ser una fecha válida en formato YYYY-MM-DD.",
            campo="periodo_desde",
        )
    if not isinstance(periodo_hasta, date) or isinstance(periodo_hasta, datetime):
        raise ValidacionDominioError(
            "La fecha final del periodo debe ser una fecha válida en formato YYYY-MM-DD.",
            campo="periodo_hasta",
        )
    if periodo_desde > periodo_hasta:
        raise ValidacionDominioError(
            "La fecha inicial del periodo no puede ser posterior a la fecha final.",
            campo="periodo_desde",
        )
    return periodo_desde, periodo_hasta


def _meses_en_rango(periodo_desde: date, periodo_hasta: date) -> tuple[str, ...]:
    """Genera en orden cronológico todos los meses YYYY-MM cubiertos por el rango."""
    meses: list[str] = []
    anio = periodo_desde.year
    mes = periodo_desde.month
    fin = (periodo_hasta.year, periodo_hasta.month)
    while (anio, mes) <= fin:
        meses.append(f"{anio:04d}-{mes:02d}")
        if mes == 12:
            anio += 1
            mes = 1
        else:
            mes += 1
    return tuple(meses)


def _acumular_dimension(acumulados: dict[str, list[int]], clave: str, monto_cop: int) -> None:
    """Suma monto y conteo para una clave de dimensión."""
    registro = acumulados.setdefault(clave, [0, 0])
    registro[0] += monto_cop
    registro[1] += 1


def _construir_desglose(
    acumulados: dict[str, list[int]],
    total_general_cop: int,
) -> tuple[DesgloseItem, ...]:
    """Construye un desglose ordenado por total descendente con desempate determinista."""
    items = [
        DesgloseItem(
            clave=clave,
            total_cop=total_dim,
            porcentaje=round((total_dim / total_general_cop) * 100, 2),
            conteo=conteo_dim,
            promedio_cop=round(total_dim / conteo_dim, 2),
        )
        for clave, (total_dim, conteo_dim) in acumulados.items()
    ]
    items.sort(key=lambda item: (-item.total_cop, -item.conteo, item.clave))
    return tuple(items)


def _construir_serie_mensual(
    gastos_en_periodo: tuple[Gasto, ...],
    periodo_desde: date,
    periodo_hasta: date,
) -> tuple[SerieMensualItem, ...]:
    """Construye la serie mensual completa del rango con variación porcentual respecto al previo."""
    meses = _meses_en_rango(periodo_desde, periodo_hasta)
    acumulados: dict[str, list[int]] = {mes: [0, 0, 0] for mes in meses}
    for gasto in gastos_en_periodo:
        clave_mes = f"{gasto.fecha.year:04d}-{gasto.fecha.month:02d}"
        registro = acumulados[clave_mes]
        registro[0] += gasto.monto_cop
        registro[1] += 1
        if gasto.es_hormiga:
            registro[2] += gasto.monto_cop

    serie: list[SerieMensualItem] = []
    total_anterior: int | None = None
    for mes in meses:
        total_mes, conteo_mes, total_hormiga_mes = acumulados[mes]
        if total_anterior is None or total_anterior == 0:
            variacion_pct: float | None = None
        else:
            variacion_pct = round(((total_mes - total_anterior) / total_anterior) * 100, 2)
        serie.append(
            SerieMensualItem(
                mes=mes,
                total_cop=total_mes,
                conteo=conteo_mes,
                total_hormiga_cop=total_hormiga_mes,
                variacion_pct=variacion_pct,
            )
        )
        total_anterior = total_mes
    return tuple(serie)


def _construir_top_hormiga(gastos_en_periodo: tuple[Gasto, ...]) -> tuple[TopHormigaItem, ...]:
    """Agrupa gastos hormiga por descripción normalizada y retorna el top 10 por monto acumulado."""
    acumulados: dict[str, list[int]] = {}
    variantes: dict[str, dict[str, int]] = {}
    for gasto in gastos_en_periodo:
        if not gasto.es_hormiga:
            continue
        clave = normalizar_descripcion(gasto.descripcion)
        _acumular_dimension(acumulados, clave, gasto.monto_cop)
        descripcion_visible = " ".join(gasto.descripcion.split())
        conteo_desc = variantes.setdefault(clave, {})
        conteo_desc[descripcion_visible] = conteo_desc.get(descripcion_visible, 0) + 1

    items = [
        TopHormigaItem(
            descripcion=min(variantes[clave].items(), key=lambda par: (-par[1], par[0]))[0],
            monto_acumulado_cop=monto_acumulado,
            conteo=conteo,
        )
        for clave, (monto_acumulado, conteo) in acumulados.items()
    ]
    items.sort(key=lambda item: (-item.monto_acumulado_cop, -item.conteo, item.descripcion))
    return tuple(items[:MAX_TOP_HORMIGA])


def _construir_gastos_recurrentes(
    gastos_en_periodo: tuple[Gasto, ...],
) -> tuple[GastoRecurrenteItem, ...]:
    """Identifica descripciones normalizadas repetidas >= 3 veces con frecuencia y monto total."""
    acumulados: dict[str, list[int]] = {}
    for gasto in gastos_en_periodo:
        clave = normalizar_descripcion(gasto.descripcion)
        _acumular_dimension(acumulados, clave, gasto.monto_cop)

    items = [
        GastoRecurrenteItem(
            descripcion_normalizada=clave,
            frecuencia=frecuencia,
            monto_acumulado_cop=monto_acumulado,
            promedio_cop=round(monto_acumulado / frecuencia, 2),
        )
        for clave, (monto_acumulado, frecuencia) in acumulados.items()
        if frecuencia >= MIN_FRECUENCIA_RECURRENTE
    ]
    items.sort(
        key=lambda item: (
            -item.monto_acumulado_cop,
            -item.frecuencia,
            item.descripcion_normalizada,
        )
    )
    return tuple(items)


def _clave_orden_gasto_individual(gasto: Gasto) -> tuple[int, int, str, int, str]:
    """Clave de ordenamiento determinista para el ranking de gastos individuales."""
    return (
        -gasto.monto_cop,
        -gasto.fecha.toordinal(),
        gasto.descripcion.lower(),
        gasto.id if gasto.id is not None else 0,
        gasto.categoria.value,
    )


def _construir_top_gastos_individuales(gastos_en_periodo: tuple[Gasto, ...]) -> tuple[Gasto, ...]:
    """Retorna hasta los 10 gastos individuales de mayor monto_cop con desempate determinista."""
    ordenados = sorted(gastos_en_periodo, key=_clave_orden_gasto_individual)
    return tuple(ordenados[:MAX_TOP_GASTOS_INDIVIDUALES])


def calcular_resumen_analitico(
    gastos: Sequence[Gasto],
    *,
    periodo_desde: date,
    periodo_hasta: date,
) -> ResumenAnalitico:
    """Calcula de forma pura y determinista ResumenAnalitico sobre los gastos del periodo."""
    desde, hasta = _validar_rango_periodo(periodo_desde, periodo_hasta)
    dias_periodo = (hasta - desde).days + 1
    gastos_en_periodo = tuple(gasto for gasto in gastos if desde <= gasto.fecha <= hasta)

    total_cop = 0
    conteo = len(gastos_en_periodo)
    total_hormiga_cop = 0
    conteo_hormiga = 0

    por_categoria_acc: dict[str, list[int]] = {}
    por_etiqueta_acc: dict[str, list[int]] = {}
    por_beneficiario_acc: dict[str, list[int]] = {}
    por_pagador_acc: dict[str, list[int]] = {}
    por_metodo_pago_acc: dict[str, list[int]] = {}

    for gasto in gastos_en_periodo:
        monto = gasto.monto_cop
        total_cop += monto
        if gasto.es_hormiga:
            total_hormiga_cop += monto
            conteo_hormiga += 1
        _acumular_dimension(por_categoria_acc, gasto.categoria.value, monto)
        _acumular_dimension(por_beneficiario_acc, gasto.beneficiario.value, monto)
        _acumular_dimension(por_pagador_acc, gasto.pagado_por.value, monto)
        _acumular_dimension(por_metodo_pago_acc, gasto.metodo_pago.value, monto)
        for etiqueta in gasto.etiquetas:
            _acumular_dimension(por_etiqueta_acc, etiqueta, monto)

    if conteo == 0:
        ticket_promedio_cop = 0.0
        gasto_diario_promedio_cop = 0.0
        porcentaje_hormiga = 0.0
    else:
        ticket_promedio_cop = round(total_cop / conteo, 2)
        gasto_diario_promedio_cop = round(total_cop / dias_periodo, 2)
        porcentaje_hormiga = round((total_hormiga_cop / total_cop) * 100, 2)

    return ResumenAnalitico(
        periodo_desde=desde,
        periodo_hasta=hasta,
        dias_periodo=dias_periodo,
        total_cop=total_cop,
        conteo=conteo,
        ticket_promedio_cop=ticket_promedio_cop,
        gasto_diario_promedio_cop=gasto_diario_promedio_cop,
        total_hormiga_cop=total_hormiga_cop,
        conteo_hormiga=conteo_hormiga,
        porcentaje_hormiga=porcentaje_hormiga,
        por_categoria=_construir_desglose(por_categoria_acc, total_cop),
        por_etiqueta=_construir_desglose(por_etiqueta_acc, total_cop),
        por_beneficiario=_construir_desglose(por_beneficiario_acc, total_cop),
        por_pagador=_construir_desglose(por_pagador_acc, total_cop),
        por_metodo_pago=_construir_desglose(por_metodo_pago_acc, total_cop),
        serie_mensual=_construir_serie_mensual(gastos_en_periodo, desde, hasta),
        top_hormiga=_construir_top_hormiga(gastos_en_periodo),
        gastos_recurrentes=_construir_gastos_recurrentes(gastos_en_periodo),
        top_gastos_individuales=_construir_top_gastos_individuales(gastos_en_periodo),
    )
