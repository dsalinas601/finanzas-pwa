"""Pruebas unitarias puras del dominio de presupuestos (#22)."""

from datetime import UTC, date, datetime

import pytest

from finanzas_pwa.domain import (
    MAX_DIAS_PRESUPUESTO,
    MAX_LONGITUD_NOMBRE_PRESUPUESTO,
    Beneficiario,
    Categoria,
    EstadoPresupuesto,
    FasePresupuesto,
    Gasto,
    MetodoPago,
    Pagador,
    Presupuesto,
    SemaforoPresupuesto,
    ValidacionDominioError,
    calcular_estado_presupuesto,
    calcular_siguiente_periodo,
)


def _crear_gasto(
    *,
    fecha: date,
    monto_cop: int,
    etiquetas: tuple[str, ...] = ("mercado",),
    descripcion: str = "Compra",
) -> Gasto:
    """Construye un gasto válido mínimo para pruebas de presupuestos."""
    return Gasto(
        fecha=fecha,
        descripcion=descripcion,
        monto_cop=monto_cop,
        categoria=Categoria.ALIMENTACION,
        beneficiario=Beneficiario.HOGAR,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.DEBITO,
        etiquetas=etiquetas,
    )


def test_presupuesto_valido_recorta_nombre_normaliza_etiqueta_y_permite_futuro_22() -> None:
    """Presupuesto recorta nombre, normaliza etiqueta y admite fechas futuras y 366 días (#22)."""
    creado = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
    presupuesto = Presupuesto(
        id=7,
        nombre="  Mercado   Año Bisiesto  ",
        etiqueta="  Mercado & Aseo! ",
        monto_cop=700_000,
        desde=date(2028, 1, 1),
        hasta=date(2028, 12, 31),
        created_at=creado,
        updated_at=creado,
    )

    assert presupuesto.id == 7
    assert presupuesto.nombre == "Mercado   Año Bisiesto"
    assert presupuesto.etiqueta == "mercado-aseo"
    assert presupuesto.monto_cop == 700_000
    assert presupuesto.desde == date(2028, 1, 1)
    assert presupuesto.hasta == date(2028, 12, 31)
    assert (presupuesto.hasta - presupuesto.desde).days + 1 == MAX_DIAS_PRESUPUESTO
    assert presupuesto.created_at == creado
    assert presupuesto.updated_at == creado


def test_presupuesto_acepta_mismo_dia_y_limites_extremos_22() -> None:
    """Presupuesto acepta desde == hasta, nombre de 80 caracteres y montos 1 y 100M (#22)."""
    p_min = Presupuesto(
        nombre="A" * MAX_LONGITUD_NOMBRE_PRESUPUESTO,
        etiqueta="cafe",
        monto_cop=1,
        desde=date(2026, 12, 15),
        hasta=date(2026, 12, 15),
    )
    p_max = Presupuesto(
        nombre="Anual máximo",
        etiqueta="hogar",
        monto_cop=100_000_000,
        desde=date(2026, 1, 1),
        hasta=date(2026, 12, 31),
    )

    assert len(p_min.nombre) == 80
    assert p_min.monto_cop == 1
    assert p_max.monto_cop == 100_000_000


@pytest.mark.parametrize(
    ("kwargs", "campo_esperado"),
    [
        ({"nombre": "   "}, "nombre"),
        ({"nombre": "X" * 81}, "nombre"),
        ({"etiqueta": "   !!!   "}, "etiqueta"),
        ({"etiqueta": "a" * 41}, "etiqueta"),
        ({"monto_cop": 0}, "monto_cop"),
        ({"monto_cop": -100}, "monto_cop"),
        ({"monto_cop": 100_000_001}, "monto_cop"),
        ({"monto_cop": True}, "monto_cop"),
        ({"monto_cop": 1500.5}, "monto_cop"),
        ({"desde": datetime(2026, 12, 5, 10, 0, tzinfo=UTC)}, "desde"),
        ({"desde": "2026-12-05"}, "desde"),
        ({"hasta": datetime(2026, 12, 20, 10, 0, tzinfo=UTC)}, "hasta"),
        ({"hasta": "2026-12-20"}, "hasta"),
        ({"desde": date(2026, 12, 20), "hasta": date(2026, 12, 19)}, "hasta"),
        ({"desde": date(2026, 1, 1), "hasta": date(2027, 1, 2)}, "hasta"),
        ({"id": 0}, "id"),
        ({"created_at": datetime(2026, 12, 10, 10, 0)}, "created_at"),
        ({"updated_at": datetime(2026, 12, 10, 10, 0)}, "updated_at"),
    ],
)
def test_presupuesto_rechaza_invariantes_con_campo_y_mensaje_en_espanol_22(
    kwargs: dict[str, object],
    campo_esperado: str,
) -> None:
    """Violaciones de invariantes de Presupuesto lanzan ValidacionDominioError (#22)."""
    base: dict[str, object] = {
        "nombre": "Mercado dic",
        "etiqueta": "mercado",
        "monto_cop": 700_000,
        "desde": date(2026, 12, 5),
        "hasta": date(2026, 12, 20),
    }
    base.update(kwargs)

    with pytest.raises(ValidacionDominioError) as exc_info:
        Presupuesto(**base)  # type: ignore[arg-type]

    assert exc_info.value.campo == campo_esperado
    assert exc_info.value.detalle


def test_calcular_estado_presupuesto_filtra_rango_inclusive_y_etiqueta_sin_duplicar_22() -> None:
    """Suma solo gastos en [desde, hasta] con la etiqueta sin duplicar por etiquetas extra (#22)."""
    presupuesto = Presupuesto(
        nombre="Mercado 5-20 dic",
        etiqueta="mercado",
        monto_cop=700_000,
        desde=date(2026, 12, 5),
        hasta=date(2026, 12, 20),
    )
    gastos = [
        _crear_gasto(fecha=date(2026, 12, 4), monto_cop=50_000, etiquetas=("mercado",)),
        _crear_gasto(fecha=date(2026, 12, 5), monto_cop=100_000, etiquetas=("mercado", "aseo")),
        _crear_gasto(fecha=date(2026, 12, 10), monto_cop=150_000, etiquetas=("transporte",)),
        _crear_gasto(fecha=date(2026, 12, 12), monto_cop=200_000, etiquetas=("hogar", "mercado")),
        _crear_gasto(fecha=date(2026, 12, 20), monto_cop=50_000, etiquetas=("mercado",)),
        _crear_gasto(fecha=date(2026, 12, 21), monto_cop=80_000, etiquetas=("mercado",)),
    ]

    estado = calcular_estado_presupuesto(
        presupuesto,
        gastos,
        fecha_referencia=date(2026, 12, 12),
    )

    assert isinstance(estado, EstadoPresupuesto)
    assert estado.presupuesto == presupuesto
    assert estado.gastado_cop == 350_000
    assert estado.restante_cop == 350_000
    assert estado.porcentaje_consumido == 50.0
    assert estado.dias_totales == 16
    assert estado.dias_transcurridos == 8
    assert estado.dias_restantes == 8
    assert estado.porcentaje_tiempo == 50.0
    assert estado.proyeccion_cierre_cop == 700_000
    assert estado.fase is FasePresupuesto.EN_CURSO
    assert estado.semaforo is SemaforoPresupuesto.OK
    assert estado.conteo_gastos == 3


def test_calcular_estado_presupuesto_fases_y_semaforos_completos_22() -> None:
    """Verifica FasePresupuesto (programado/en_curso/cerrado) y SemaforoPresupuesto (#22)."""
    presupuesto = Presupuesto(
        nombre="Mercado 1-10 dic",
        etiqueta="mercado",
        monto_cop=100_000,
        desde=date(2026, 12, 1),
        hasta=date(2026, 12, 10),
    )

    # 1) Programado sin gastos -> ok, proyeccion None
    est_prog_ok = calcular_estado_presupuesto(
        presupuesto,
        [],
        fecha_referencia=date(2026, 11, 25),
    )
    assert est_prog_ok.fase is FasePresupuesto.PROGRAMADO
    assert est_prog_ok.semaforo is SemaforoPresupuesto.OK
    assert est_prog_ok.dias_totales == 10
    assert est_prog_ok.dias_transcurridos == 0
    assert est_prog_ok.dias_restantes == 10
    assert est_prog_ok.porcentaje_tiempo == 0.0
    assert est_prog_ok.proyeccion_cierre_cop is None
    assert est_prog_ok.conteo_gastos == 0

    # 2) Programado con gasto anticipado de 80% -> en_riesgo
    est_prog_riesgo = calcular_estado_presupuesto(
        presupuesto,
        [_crear_gasto(fecha=date(2026, 12, 1), monto_cop=80_000)],
        fecha_referencia=date(2026, 11, 30),
    )
    assert est_prog_riesgo.fase is FasePresupuesto.PROGRAMADO
    assert est_prog_riesgo.semaforo is SemaforoPresupuesto.EN_RIESGO
    assert est_prog_riesgo.proyeccion_cierre_cop is None

    # 3) En curso con porcentaje_consumido > porcentaje_tiempo (< 80%) -> en_riesgo
    est_ritmo_alto = calcular_estado_presupuesto(
        presupuesto,
        [_crear_gasto(fecha=date(2026, 12, 2), monto_cop=50_000)],
        fecha_referencia=date(2026, 12, 4),  # 40% tiempo vs 50% consumido
    )
    assert est_ritmo_alto.fase is FasePresupuesto.EN_CURSO
    assert est_ritmo_alto.porcentaje_tiempo == 40.0
    assert est_ritmo_alto.porcentaje_consumido == 50.0
    assert est_ritmo_alto.semaforo is SemaforoPresupuesto.EN_RIESGO
    assert est_ritmo_alto.proyeccion_cierre_cop == 125_000

    # 4) En curso con >= 80% consumido aunque tiempo sea mayor (90%) -> en_riesgo
    est_umbral_80 = calcular_estado_presupuesto(
        presupuesto,
        [_crear_gasto(fecha=date(2026, 12, 5), monto_cop=80_000)],
        fecha_referencia=date(2026, 12, 9),  # 90% tiempo vs 80% consumido
    )
    assert est_umbral_80.fase is FasePresupuesto.EN_CURSO
    assert est_umbral_80.semaforo is SemaforoPresupuesto.EN_RIESGO
    assert est_umbral_80.dias_restantes == 1

    # 5) En curso excedido -> excedido con restante negativo
    est_excedido = calcular_estado_presupuesto(
        presupuesto,
        [_crear_gasto(fecha=date(2026, 12, 3), monto_cop=125_000)],
        fecha_referencia=date(2026, 12, 5),
    )
    assert est_excedido.fase is FasePresupuesto.EN_CURSO
    assert est_excedido.semaforo is SemaforoPresupuesto.EXCEDIDO
    assert est_excedido.restante_cop == -25_000
    assert est_excedido.porcentaje_consumido == 125.0

    # 6) Cerrado exactamente en 100% -> ok, proyeccion None
    est_cerrado_ok = calcular_estado_presupuesto(
        presupuesto,
        [_crear_gasto(fecha=date(2026, 12, 10), monto_cop=100_000)],
        fecha_referencia=date(2026, 12, 11),
    )
    assert est_cerrado_ok.fase is FasePresupuesto.CERRADO
    assert est_cerrado_ok.semaforo is SemaforoPresupuesto.OK
    assert est_cerrado_ok.dias_transcurridos == 10
    assert est_cerrado_ok.dias_restantes == 0
    assert est_cerrado_ok.porcentaje_tiempo == 100.0
    assert est_cerrado_ok.proyeccion_cierre_cop is None

    # 7) Cerrado excedido -> excedido
    est_cerrado_exc = calcular_estado_presupuesto(
        presupuesto,
        [_crear_gasto(fecha=date(2026, 12, 10), monto_cop=100_001)],
        fecha_referencia=date(2026, 12, 11),
    )
    assert est_cerrado_exc.fase is FasePresupuesto.CERRADO
    assert est_cerrado_exc.semaforo is SemaforoPresupuesto.EXCEDIDO
    assert est_cerrado_exc.restante_cop == -1


def test_calcular_estado_presupuesto_rechaza_fecha_referencia_invalida_22() -> None:
    """calcular_estado_presupuesto exige fecha_referencia como date puro (#22)."""
    presupuesto = Presupuesto(
        nombre="Mercado",
        etiqueta="mercado",
        monto_cop=100_000,
        desde=date(2026, 12, 1),
        hasta=date(2026, 12, 31),
    )

    with pytest.raises(ValidacionDominioError) as exc_info:
        calcular_estado_presupuesto(
            presupuesto,
            [],
            fecha_referencia=datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
        )

    assert exc_info.value.campo == "fecha_referencia"


@pytest.mark.parametrize(
    ("desde", "hasta", "esperado_desde", "esperado_hasta"),
    [
        # Año calendario completo (normal y hacia bisiesto)
        (date(2026, 1, 1), date(2026, 12, 31), date(2027, 1, 1), date(2027, 12, 31)),
        (date(2027, 1, 1), date(2027, 12, 31), date(2028, 1, 1), date(2028, 12, 31)),
        # Mes calendario completo (incluyendo febrero no bisiesto, bisiesto y cambio de año)
        (date(2026, 1, 1), date(2026, 1, 31), date(2026, 2, 1), date(2026, 2, 28)),
        (date(2028, 1, 1), date(2028, 1, 31), date(2028, 2, 1), date(2028, 2, 29)),
        (date(2026, 12, 1), date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 31)),
        (date(2026, 3, 1), date(2026, 3, 31), date(2026, 4, 1), date(2026, 4, 30)),
        # Quincenas y rangos personalizados (igual duración contigua)
        (date(2026, 12, 5), date(2026, 12, 20), date(2026, 12, 21), date(2027, 1, 5)),
        (date(2026, 12, 1), date(2026, 12, 15), date(2026, 12, 16), date(2026, 12, 30)),
        (date(2026, 12, 10), date(2026, 12, 10), date(2026, 12, 11), date(2026, 12, 11)),
        # Rango multi-mes que empieza el día 1 pero no es año completo -> desplazamiento contiguo
        (date(2026, 1, 1), date(2026, 3, 31), date(2026, 4, 1), date(2026, 6, 29)),
    ],
)
def test_calcular_siguiente_periodo_anual_mensual_y_personalizado_22(
    desde: date,
    hasta: date,
    esperado_desde: date,
    esperado_hasta: date,
) -> None:
    """calcular_siguiente_periodo maneja año, mes (con bisiesto) y rangos personalizados (#22)."""
    nuevo_desde, nuevo_hasta = calcular_siguiente_periodo(desde, hasta)
    assert (nuevo_desde, nuevo_hasta) == (esperado_desde, esperado_hasta)


def test_calcular_siguiente_periodo_valida_rango_22() -> None:
    """calcular_siguiente_periodo rechaza rangos inválidos (#22)."""
    with pytest.raises(ValidacionDominioError) as exc_info:
        calcular_siguiente_periodo(date(2026, 12, 20), date(2026, 12, 5))

    assert exc_info.value.campo == "hasta"
