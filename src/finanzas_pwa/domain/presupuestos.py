"""Cálculo puro de estado de presupuestos y siguiente periodo en el núcleo de dominio."""

import calendar
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from finanzas_pwa.domain.catalogos import FasePresupuesto, SemaforoPresupuesto
from finanzas_pwa.domain.entidades import Gasto, Presupuesto
from finanzas_pwa.domain.validaciones import validar_fecha_pura, validar_rango_presupuesto

UMBRAL_RIESGO_PRESUPUESTO_PCT = 80.0


@dataclass(frozen=True)
class EstadoPresupuesto:
    """Proyección pura e inmutable del cumplimiento en tiempo real de un presupuesto."""

    presupuesto: Presupuesto
    gastado_cop: int
    restante_cop: int
    porcentaje_consumido: float
    dias_totales: int
    dias_transcurridos: int
    dias_restantes: int
    porcentaje_tiempo: float
    proyeccion_cierre_cop: int | None
    fase: FasePresupuesto
    semaforo: SemaforoPresupuesto
    conteo_gastos: int


def calcular_estado_presupuesto(
    presupuesto: Presupuesto,
    gastos: Sequence[Gasto],
    *,
    fecha_referencia: date,
) -> EstadoPresupuesto:
    """Calcula consumo, saldo restante, proyección, fase y semáforo de un presupuesto."""
    ref = validar_fecha_pura(fecha_referencia, campo="fecha_referencia")

    gastado_cop = 0
    conteo_gastos = 0
    for gasto in gastos:
        if (
            presupuesto.desde <= gasto.fecha <= presupuesto.hasta
            and presupuesto.etiqueta in gasto.etiquetas
        ):
            gastado_cop += gasto.monto_cop
            conteo_gastos += 1

    restante_cop = presupuesto.monto_cop - gastado_cop
    porcentaje_consumido = round((gastado_cop / presupuesto.monto_cop) * 100.0, 2)

    dias_totales = (presupuesto.hasta - presupuesto.desde).days + 1
    if ref < presupuesto.desde:
        fase = FasePresupuesto.PROGRAMADO
        dias_transcurridos = 0
        dias_restantes = dias_totales
    elif ref > presupuesto.hasta:
        fase = FasePresupuesto.CERRADO
        dias_transcurridos = dias_totales
        dias_restantes = 0
    else:
        fase = FasePresupuesto.EN_CURSO
        dias_transcurridos = (ref - presupuesto.desde).days + 1
        dias_restantes = (presupuesto.hasta - ref).days

    porcentaje_tiempo = round((dias_transcurridos / dias_totales) * 100.0, 2)

    proyeccion_cierre_cop: int | None
    if fase is FasePresupuesto.EN_CURSO:
        proyeccion_cierre_cop = round((gastado_cop / dias_transcurridos) * dias_totales)
    else:
        proyeccion_cierre_cop = None

    if gastado_cop > presupuesto.monto_cop:
        semaforo = SemaforoPresupuesto.EXCEDIDO
    elif fase is not FasePresupuesto.CERRADO and (
        porcentaje_consumido >= UMBRAL_RIESGO_PRESUPUESTO_PCT
        or (fase is FasePresupuesto.EN_CURSO and porcentaje_consumido > porcentaje_tiempo)
    ):
        semaforo = SemaforoPresupuesto.EN_RIESGO
    else:
        semaforo = SemaforoPresupuesto.OK

    return EstadoPresupuesto(
        presupuesto=presupuesto,
        gastado_cop=gastado_cop,
        restante_cop=restante_cop,
        porcentaje_consumido=porcentaje_consumido,
        dias_totales=dias_totales,
        dias_transcurridos=dias_transcurridos,
        dias_restantes=dias_restantes,
        porcentaje_tiempo=porcentaje_tiempo,
        proyeccion_cierre_cop=proyeccion_cierre_cop,
        fase=fase,
        semaforo=semaforo,
        conteo_gastos=conteo_gastos,
    )


def calcular_siguiente_periodo(desde: date, hasta: date) -> tuple[date, date]:
    """Calcula el siguiente periodo (anual, mensual o rango contiguo de igual duración)."""
    desde_valido, hasta_valido = validar_rango_presupuesto(desde, hasta)

    if (
        desde_valido.year == hasta_valido.year
        and desde_valido.month == 1
        and desde_valido.day == 1
        and hasta_valido.month == 12
        and hasta_valido.day == 31
    ):
        siguiente_anio = desde_valido.year + 1
        return date(siguiente_anio, 1, 1), date(siguiente_anio, 12, 31)

    ultimo_dia_mes = calendar.monthrange(desde_valido.year, desde_valido.month)[1]
    if (
        desde_valido.year == hasta_valido.year
        and desde_valido.month == hasta_valido.month
        and desde_valido.day == 1
        and hasta_valido.day == ultimo_dia_mes
    ):
        if desde_valido.month == 12:
            siguiente_anio, siguiente_mes = desde_valido.year + 1, 1
        else:
            siguiente_anio, siguiente_mes = desde_valido.year, desde_valido.month + 1
        ultimo_dia_siguiente = calendar.monthrange(siguiente_anio, siguiente_mes)[1]
        return (
            date(siguiente_anio, siguiente_mes, 1),
            date(siguiente_anio, siguiente_mes, ultimo_dia_siguiente),
        )

    duracion = hasta_valido - desde_valido
    nuevo_desde = hasta_valido + timedelta(days=1)
    nuevo_hasta = nuevo_desde + duracion
    return nuevo_desde, nuevo_hasta
