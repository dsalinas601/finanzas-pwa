"""Motor de agregación analítica pura y determinista en el núcleo de dominio."""

import calendar
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from finanzas_pwa.domain.entidades import Gasto
from finanzas_pwa.domain.excepciones import ValidacionDominioError

MAX_TOP_HORMIGA = 10
MAX_TOP_GASTOS_INDIVIDUALES = 10
MIN_FRECUENCIA_RECURRENTE = 3
DIAS_SEMANA_NOMBRES: tuple[str, ...] = (
    "Lunes",
    "Martes",
    "Miércoles",
    "Jueves",
    "Viernes",
    "Sábado",
    "Domingo",
)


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
    total_fijo_cop: int = 0
    total_variable_cop: int = 0


@dataclass(frozen=True)
class PuntoDiarioAcumulado:
    """Punto diario comparativo de gasto acumulado actual vs periodo anterior equivalente."""

    dia: int
    fecha: date
    acumulado_actual_cop: int | None
    acumulado_anterior_cop: int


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
class TendenciaCategoriaItem:
    """Comparativo de gasto por categoría del periodo actual vs promedio de 3 meses previos."""

    categoria: str
    total_actual_cop: int
    promedio_3m_cop: float
    variacion_pct: float | None


@dataclass(frozen=True)
class ResumenAnalitico:
    """Proyección analítica pura e inmutable calculada sobre gastos filtrados en un periodo."""

    periodo_desde: date
    periodo_hasta: date
    dias_periodo: int
    dias_transcurridos: int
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
    proyeccion_cierre_cop: int | None = None
    total_periodo_anterior_cop: int = 0
    total_anterior_misma_fecha_cop: int = 0
    variacion_vs_anterior_pct: float | None = None
    serie_ultimos_6_meses: tuple[SerieMensualItem, ...] = ()
    serie_diaria_acumulada: tuple[PuntoDiarioAcumulado, ...] = ()
    tendencia_categorias: tuple[TendenciaCategoriaItem, ...] = ()
    gastos_recurrentes_90d: tuple[GastoRecurrenteItem, ...] = ()
    total_fijo_cop: int = 0
    conteo_fijo: int = 0
    porcentaje_fijo: float = 0.0
    total_variable_cop: int = 0
    por_dia_semana: tuple[DesgloseItem, ...] = ()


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


def _resolver_fecha_referencia(fecha_referencia: date | None, *, hasta: date) -> date:
    """Valida fecha_referencia opcional y asume periodo_hasta cuando no se especifica."""
    if fecha_referencia is None:
        return hasta
    if not isinstance(fecha_referencia, date) or isinstance(fecha_referencia, datetime):
        raise ValidacionDominioError(
            "La fecha de referencia debe ser una fecha válida en formato YYYY-MM-DD.",
            campo="fecha_referencia",
        )
    return fecha_referencia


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


def _construir_por_dia_semana(
    gastos_en_periodo: tuple[Gasto, ...],
    total_general_cop: int,
) -> tuple[DesgloseItem, ...]:
    """Construye el desglose cronológico de Lunes a Domingo (0..6) sobre el periodo."""
    if not gastos_en_periodo:
        return ()
    acumulados: list[list[int]] = [[0, 0] for _ in range(7)]
    for gasto in gastos_en_periodo:
        registro = acumulados[gasto.fecha.weekday()]
        registro[0] += gasto.monto_cop
        registro[1] += 1

    items: list[DesgloseItem] = []
    for indice, nombre_dia in enumerate(DIAS_SEMANA_NOMBRES):
        total_dia, conteo_dia = acumulados[indice]
        items.append(
            DesgloseItem(
                clave=nombre_dia,
                total_cop=total_dia,
                porcentaje=round((total_dia / total_general_cop) * 100, 2),
                conteo=conteo_dia,
                promedio_cop=0.0 if conteo_dia == 0 else round(total_dia / conteo_dia, 2),
            )
        )
    return tuple(items)


def _construir_serie_mensual(
    gastos_en_periodo: tuple[Gasto, ...],
    periodo_desde: date,
    periodo_hasta: date,
) -> tuple[SerieMensualItem, ...]:
    """Construye la serie mensual completa del rango con variación porcentual respecto al previo."""
    meses = _meses_en_rango(periodo_desde, periodo_hasta)
    acumulados: dict[str, list[int]] = {mes: [0, 0, 0, 0] for mes in meses}
    for gasto in gastos_en_periodo:
        clave_mes = f"{gasto.fecha.year:04d}-{gasto.fecha.month:02d}"
        registro = acumulados[clave_mes]
        registro[0] += gasto.monto_cop
        registro[1] += 1
        if gasto.es_hormiga:
            registro[2] += gasto.monto_cop
        if gasto.es_fijo:
            registro[3] += gasto.monto_cop

    serie: list[SerieMensualItem] = []
    total_anterior: int | None = None
    for mes in meses:
        total_mes, conteo_mes, total_hormiga_mes, total_fijo_mes = acumulados[mes]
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
                total_fijo_cop=total_fijo_mes,
                total_variable_cop=total_mes - total_fijo_mes,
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


def _es_mes_calendario_completo(desde: date, hasta: date) -> bool:
    """Indica si el rango cubre exactamente del primer al último día de un mismo mes."""
    return (
        desde.year == hasta.year
        and desde.month == hasta.month
        and desde.day == 1
        and hasta.day == calendar.monthrange(desde.year, desde.month)[1]
    )


def _calcular_proyeccion_cierre(
    *,
    total_cop: int,
    desde: date,
    hasta: date,
    dias_periodo: int,
    dias_transcurridos: int,
) -> int | None:
    """Proyecta el cierre mensual linealmente si el rango es un mes calendario en curso."""
    if not _es_mes_calendario_completo(desde, hasta):
        return None
    if not 0 < dias_transcurridos < dias_periodo:
        return None
    return round((total_cop / dias_transcurridos) * dias_periodo)


def _rango_ultimos_6_meses(periodo_hasta: date) -> tuple[date, date]:
    """Calcula el rango de los últimos 6 meses calendario terminando en el mes de periodo_hasta."""
    indice_fin = periodo_hasta.year * 12 + (periodo_hasta.month - 1)
    indice_inicio = indice_fin - 5
    anio_inicio, mes_inicio_cero = divmod(indice_inicio, 12)
    primer_dia = date(anio_inicio, mes_inicio_cero + 1, 1)
    ultimo_dia = date(
        periodo_hasta.year,
        periodo_hasta.month,
        calendar.monthrange(periodo_hasta.year, periodo_hasta.month)[1],
    )
    return primer_dia, ultimo_dia


def _meses_3_previos(periodo_hasta: date) -> frozenset[str]:
    """Retorna los 3 meses calendario YYYY-MM inmediatamente anteriores al mes de periodo_hasta."""
    indice_fin = periodo_hasta.year * 12 + (periodo_hasta.month - 1)
    meses: list[str] = []
    for offset in (3, 2, 1):
        anio, mes_cero = divmod(indice_fin - offset, 12)
        meses.append(f"{anio:04d}-{mes_cero + 1:02d}")
    return frozenset(meses)


def _construir_tendencia_categorias(
    *,
    por_categoria_acc: dict[str, list[int]],
    gastos_6m: tuple[Gasto, ...],
    periodo_hasta: date,
) -> tuple[TendenciaCategoriaItem, ...]:
    """Compara cada categoría en el periodo actual contra su promedio de los 3 meses previos."""
    meses_previos = _meses_3_previos(periodo_hasta)
    totales_3m: dict[str, int] = {}
    for gasto in gastos_6m:
        clave_mes = f"{gasto.fecha.year:04d}-{gasto.fecha.month:02d}"
        if clave_mes in meses_previos:
            clave_cat = gasto.categoria.value
            totales_3m[clave_cat] = totales_3m.get(clave_cat, 0) + gasto.monto_cop

    categorias = sorted(set(por_categoria_acc.keys()) | set(totales_3m.keys()))
    items: list[TendenciaCategoriaItem] = []
    for categoria in categorias:
        registro_actual = por_categoria_acc.get(categoria)
        total_actual = 0 if registro_actual is None else registro_actual[0]
        total_3m = totales_3m.get(categoria, 0)
        promedio_3m = round(total_3m / 3, 2)
        variacion_pct = (
            None
            if promedio_3m == 0
            else round(((total_actual - promedio_3m) / promedio_3m) * 100, 2)
        )
        items.append(
            TendenciaCategoriaItem(
                categoria=categoria,
                total_actual_cop=total_actual,
                promedio_3m_cop=promedio_3m,
                variacion_pct=variacion_pct,
            )
        )
    items.sort(key=lambda item: (-item.total_actual_cop, -item.promedio_3m_cop, item.categoria))
    return tuple(items)


def _calcular_comparativo_anterior(
    *,
    total_actual_cop: int,
    dias_transcurridos: int,
    gastos_periodo_anterior: Sequence[Gasto],
    periodo_anterior_desde: date | None,
    periodo_anterior_hasta: date | None,
) -> tuple[tuple[date, date] | None, tuple[Gasto, ...], int, int, float | None]:
    """Calcula rango filtrado del periodo anterior equivalente, totales y variación."""
    if periodo_anterior_desde is None and periodo_anterior_hasta is None:
        return None, (), 0, 0, None
    if periodo_anterior_desde is None:
        raise ValidacionDominioError(
            "Debe especificar la fecha inicial del periodo anterior.",
            campo="periodo_anterior_desde",
        )
    if periodo_anterior_hasta is None:
        raise ValidacionDominioError(
            "Debe especificar la fecha final del periodo anterior.",
            campo="periodo_anterior_hasta",
        )
    ant_desde, ant_hasta = _validar_rango_periodo(periodo_anterior_desde, periodo_anterior_hasta)
    gastos_ant = tuple(
        gasto for gasto in gastos_periodo_anterior if ant_desde <= gasto.fecha <= ant_hasta
    )
    total_anterior_cop = sum(gasto.monto_cop for gasto in gastos_ant)
    if dias_transcurridos == 0:
        total_misma_fecha_cop = 0
    else:
        fecha_corte = min(ant_hasta, ant_desde + timedelta(days=dias_transcurridos - 1))
        total_misma_fecha_cop = sum(
            gasto.monto_cop for gasto in gastos_ant if gasto.fecha <= fecha_corte
        )
    variacion_pct = (
        None
        if total_misma_fecha_cop == 0
        else round(
            ((total_actual_cop - total_misma_fecha_cop) / total_misma_fecha_cop) * 100,
            2,
        )
    )
    return (
        (ant_desde, ant_hasta),
        gastos_ant,
        total_anterior_cop,
        total_misma_fecha_cop,
        variacion_pct,
    )


def _construir_serie_diaria_acumulada(
    *,
    desde: date,
    dias_periodo: int,
    fecha_ref: date,
    gastos_en_periodo: tuple[Gasto, ...],
    gastos_anterior: tuple[Gasto, ...],
    periodo_anterior_rango: tuple[date, date] | None,
) -> tuple[PuntoDiarioAcumulado, ...]:
    """Construye la serie diaria 1..N con acumulados actual (hasta fecha_ref) y anterior."""
    diario_actual: dict[date, int] = {}
    for gasto in gastos_en_periodo:
        diario_actual[gasto.fecha] = diario_actual.get(gasto.fecha, 0) + gasto.monto_cop

    diario_anterior: dict[date, int] = {}
    for gasto in gastos_anterior:
        diario_anterior[gasto.fecha] = diario_anterior.get(gasto.fecha, 0) + gasto.monto_cop

    acumulado_actual = 0
    acumulado_anterior = 0
    puntos: list[PuntoDiarioAcumulado] = []
    for dia in range(1, dias_periodo + 1):
        fecha_dia = desde + timedelta(days=dia - 1)
        acumulado_actual += diario_actual.get(fecha_dia, 0)
        if periodo_anterior_rango is not None:
            ant_desde, ant_hasta = periodo_anterior_rango
            fecha_ant = ant_desde + timedelta(days=dia - 1)
            if fecha_ant <= ant_hasta:
                acumulado_anterior += diario_anterior.get(fecha_ant, 0)
        puntos.append(
            PuntoDiarioAcumulado(
                dia=dia,
                fecha=fecha_dia,
                acumulado_actual_cop=None if fecha_dia > fecha_ref else acumulado_actual,
                acumulado_anterior_cop=acumulado_anterior,
            )
        )
    return tuple(puntos)


def calcular_resumen_analitico(
    gastos: Sequence[Gasto],
    *,
    periodo_desde: date,
    periodo_hasta: date,
    fecha_referencia: date | None = None,
    gastos_periodo_anterior: Sequence[Gasto] = (),
    periodo_anterior_desde: date | None = None,
    periodo_anterior_hasta: date | None = None,
    gastos_ventana_6_meses: Sequence[Gasto] | None = None,
) -> ResumenAnalitico:
    """Calcula de forma pura y determinista ResumenAnalitico sobre los gastos del periodo."""
    desde, hasta = _validar_rango_periodo(periodo_desde, periodo_hasta)
    fecha_ref = _resolver_fecha_referencia(fecha_referencia, hasta=hasta)
    dias_periodo = (hasta - desde).days + 1
    dias_transcurridos = 0 if fecha_ref < desde else (min(hasta, fecha_ref) - desde).days + 1
    gastos_en_periodo = tuple(gasto for gasto in gastos if desde <= gasto.fecha <= hasta)

    total_cop = 0
    conteo = len(gastos_en_periodo)
    total_hormiga_cop = 0
    conteo_hormiga = 0
    total_fijo_cop = 0
    conteo_fijo = 0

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
        if gasto.es_fijo:
            total_fijo_cop += monto
            conteo_fijo += 1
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
        porcentaje_fijo = 0.0
    else:
        ticket_promedio_cop = round(total_cop / conteo, 2)
        gasto_diario_promedio_cop = (
            0.0 if dias_transcurridos == 0 else round(total_cop / dias_transcurridos, 2)
        )
        porcentaje_hormiga = round((total_hormiga_cop / total_cop) * 100, 2)
        porcentaje_fijo = round((total_fijo_cop / total_cop) * 100, 2)
    total_variable_cop = total_cop - total_fijo_cop

    proyeccion_cierre_cop = _calcular_proyeccion_cierre(
        total_cop=total_cop,
        desde=desde,
        hasta=hasta,
        dias_periodo=dias_periodo,
        dias_transcurridos=dias_transcurridos,
    )
    (
        ant_rango,
        gastos_ant,
        total_periodo_anterior_cop,
        total_anterior_misma_fecha_cop,
        variacion_vs_anterior_pct,
    ) = _calcular_comparativo_anterior(
        total_actual_cop=total_cop,
        dias_transcurridos=dias_transcurridos,
        gastos_periodo_anterior=gastos_periodo_anterior,
        periodo_anterior_desde=periodo_anterior_desde,
        periodo_anterior_hasta=periodo_anterior_hasta,
    )

    primer_dia_6m, ultimo_dia_6m = _rango_ultimos_6_meses(hasta)
    fuente_6m = gastos if gastos_ventana_6_meses is None else gastos_ventana_6_meses
    gastos_6m = tuple(gasto for gasto in fuente_6m if primer_dia_6m <= gasto.fecha <= ultimo_dia_6m)
    serie_ultimos_6_meses = _construir_serie_mensual(gastos_6m, primer_dia_6m, ultimo_dia_6m)
    serie_diaria_acumulada = _construir_serie_diaria_acumulada(
        desde=desde,
        dias_periodo=dias_periodo,
        fecha_ref=fecha_ref,
        gastos_en_periodo=gastos_en_periodo,
        gastos_anterior=gastos_ant,
        periodo_anterior_rango=ant_rango,
    )
    tendencia_categorias = _construir_tendencia_categorias(
        por_categoria_acc=por_categoria_acc,
        gastos_6m=gastos_6m,
        periodo_hasta=hasta,
    )
    inicio_90d = hasta - timedelta(days=89)
    gastos_90d = tuple(gasto for gasto in fuente_6m if inicio_90d <= gasto.fecha <= hasta)
    gastos_recurrentes_90d = _construir_gastos_recurrentes(gastos_90d)

    return ResumenAnalitico(
        periodo_desde=desde,
        periodo_hasta=hasta,
        dias_periodo=dias_periodo,
        dias_transcurridos=dias_transcurridos,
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
        proyeccion_cierre_cop=proyeccion_cierre_cop,
        total_periodo_anterior_cop=total_periodo_anterior_cop,
        total_anterior_misma_fecha_cop=total_anterior_misma_fecha_cop,
        variacion_vs_anterior_pct=variacion_vs_anterior_pct,
        serie_ultimos_6_meses=serie_ultimos_6_meses,
        serie_diaria_acumulada=serie_diaria_acumulada,
        tendencia_categorias=tendencia_categorias,
        gastos_recurrentes_90d=gastos_recurrentes_90d,
        total_fijo_cop=total_fijo_cop,
        conteo_fijo=conteo_fijo,
        porcentaje_fijo=porcentaje_fijo,
        total_variable_cop=total_variable_cop,
        por_dia_semana=_construir_por_dia_semana(gastos_en_periodo, total_cop),
    )
