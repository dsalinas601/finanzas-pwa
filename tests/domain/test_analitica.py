"""Pruebas unitarias puras del motor de agregación ResumenAnalitico (#2)."""

from datetime import date, datetime

import pytest

from finanzas_pwa.domain import (
    MAX_TOP_GASTOS_INDIVIDUALES,
    MAX_TOP_HORMIGA,
    MIN_FRECUENCIA_RECURRENTE,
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
    ValidacionDominioError,
    calcular_resumen_analitico,
    normalizar_descripcion,
)


def _crear_gasto(
    *,
    fecha: date,
    descripcion: str,
    monto_cop: int,
    categoria: Categoria = Categoria.ALIMENTACION,
    beneficiario: Beneficiario = Beneficiario.DANIEL,
    pagado_por: Pagador = Pagador.COMPARTIDO,
    metodo_pago: MetodoPago = MetodoPago.EFECTIVO,
    etiquetas: tuple[str, ...] = (),
    es_hormiga: bool = False,
    es_fijo: bool = False,
    gasto_id: int | None = None,
) -> Gasto:
    """Construye un gasto válido para pruebas de analítica."""
    return Gasto(
        id=gasto_id,
        fecha=fecha,
        descripcion=descripcion,
        monto_cop=monto_cop,
        categoria=categoria,
        beneficiario=beneficiario,
        pagado_por=pagado_por,
        metodo_pago=metodo_pago,
        etiquetas=etiquetas,
        es_hormiga=es_hormiga,
        es_fijo=es_fijo,
    )


def test_resumen_totales_generales_y_hormiga_2() -> None:
    """Calcula totales generales, promedios y métricas hormiga sobre gastos en el rango (#2)."""
    gastos = [
        _crear_gasto(
            gasto_id=1,
            fecha=date(2026, 10, 1),
            descripcion="Mercado semanal",
            monto_cop=200_000,
            categoria=Categoria.HOGAR,
            es_hormiga=False,
        ),
        _crear_gasto(
            gasto_id=2,
            fecha=date(2026, 10, 5),
            descripcion="Café oficina",
            monto_cop=15_000,
            categoria=Categoria.ALIMENTACION,
            es_hormiga=True,
        ),
        _crear_gasto(
            gasto_id=3,
            fecha=date(2026, 10, 10),
            descripcion="Empanada",
            monto_cop=10_000,
            categoria=Categoria.ALIMENTACION,
            es_hormiga=True,
        ),
        # Gastos fuera del periodo deben excluirse para mantener coherencia con serie_mensual
        _crear_gasto(
            gasto_id=4,
            fecha=date(2026, 9, 30),
            descripcion="Fuera anterior",
            monto_cop=999_000,
        ),
        _crear_gasto(
            gasto_id=5,
            fecha=date(2026, 10, 11),
            descripcion="Fuera posterior",
            monto_cop=888_000,
        ),
    ]

    resumen = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 10, 1),
        periodo_hasta=date(2026, 10, 10),
    )

    assert isinstance(resumen, ResumenAnalitico)
    assert resumen.periodo_desde == date(2026, 10, 1)
    assert resumen.periodo_hasta == date(2026, 10, 10)
    assert resumen.dias_periodo == 10
    assert resumen.total_cop == 225_000
    assert resumen.conteo == 3
    assert resumen.ticket_promedio_cop == 75_000.0
    assert resumen.gasto_diario_promedio_cop == 22_500.0
    assert resumen.total_hormiga_cop == 25_000
    assert resumen.conteo_hormiga == 2
    assert resumen.porcentaje_hormiga == 11.11


def test_resumen_desgloses_cinco_dimensiones_y_multiples_etiquetas_2() -> None:
    """Genera 5 desgloses ordenados desc sin duplicar total general por multi-etiquetas (#2)."""
    gastos = [
        _crear_gasto(
            gasto_id=1,
            fecha=date(2026, 10, 2),
            descripcion="Café en oficina",
            monto_cop=20_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.DANIEL,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("oficina", "cafe"),
            es_hormiga=True,
        ),
        _crear_gasto(
            gasto_id=2,
            fecha=date(2026, 10, 3),
            descripcion="Almuerzo oficina",
            monto_cop=30_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("oficina",),
        ),
        _crear_gasto(
            gasto_id=3,
            fecha=date(2026, 10, 4),
            descripcion="Taxi",
            monto_cop=50_000,
            categoria=Categoria.TRANSPORTE,
            beneficiario=Beneficiario.LINA,
            pagado_por=Pagador.LINA,
            metodo_pago=MetodoPago.CREDITO,
            etiquetas=(),
        ),
    ]

    resumen = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 10, 1),
        periodo_hasta=date(2026, 10, 31),
    )

    assert resumen.total_cop == 100_000

    # Empate en total (50_000): desempate por conteo descendente (Alimentación=2, Transporte=1)
    assert resumen.por_categoria == (
        DesgloseItem(
            clave="Alimentación",
            total_cop=50_000,
            porcentaje=50.0,
            conteo=2,
            promedio_cop=25_000.0,
        ),
        DesgloseItem(
            clave="Transporte",
            total_cop=50_000,
            porcentaje=50.0,
            conteo=1,
            promedio_cop=50_000.0,
        ),
    )

    # Multi-etiquetas: el gasto de 20_000 suma en 'oficina' (50_000) y en 'cafe' (20_000)
    assert resumen.por_etiqueta == (
        DesgloseItem(
            clave="oficina",
            total_cop=50_000,
            porcentaje=50.0,
            conteo=2,
            promedio_cop=25_000.0,
        ),
        DesgloseItem(
            clave="cafe",
            total_cop=20_000,
            porcentaje=20.0,
            conteo=1,
            promedio_cop=20_000.0,
        ),
    )

    assert resumen.por_beneficiario == (
        DesgloseItem(
            clave="Daniel",
            total_cop=50_000,
            porcentaje=50.0,
            conteo=2,
            promedio_cop=25_000.0,
        ),
        DesgloseItem(
            clave="Lina",
            total_cop=50_000,
            porcentaje=50.0,
            conteo=1,
            promedio_cop=50_000.0,
        ),
    )

    assert resumen.por_pagador == (
        DesgloseItem(
            clave="Lina",
            total_cop=50_000,
            porcentaje=50.0,
            conteo=1,
            promedio_cop=50_000.0,
        ),
        DesgloseItem(
            clave="Compartido",
            total_cop=30_000,
            porcentaje=30.0,
            conteo=1,
            promedio_cop=30_000.0,
        ),
        DesgloseItem(
            clave="Daniel",
            total_cop=20_000,
            porcentaje=20.0,
            conteo=1,
            promedio_cop=20_000.0,
        ),
    )

    assert resumen.por_metodo_pago == (
        DesgloseItem(
            clave="Crédito",
            total_cop=50_000,
            porcentaje=50.0,
            conteo=1,
            promedio_cop=50_000.0,
        ),
        DesgloseItem(
            clave="Débito",
            total_cop=30_000,
            porcentaje=30.0,
            conteo=1,
            promedio_cop=30_000.0,
        ),
        DesgloseItem(
            clave="Efectivo",
            total_cop=20_000,
            porcentaje=20.0,
            conteo=1,
            promedio_cop=20_000.0,
        ),
    )


def test_resumen_serie_mensual_todos_los_meses_cruce_anio_y_variacion_pct_2() -> None:
    """Incluye todos los meses del rango, cruce de año y variacion_pct nula tras cero (#2)."""
    gastos = [
        _crear_gasto(
            gasto_id=1,
            fecha=date(2026, 10, 15),
            descripcion="Gasto octubre",
            monto_cop=100_000,
            es_hormiga=False,
        ),
        _crear_gasto(
            gasto_id=2,
            fecha=date(2026, 11, 3),
            descripcion="Gasto noviembre 1",
            monto_cop=120_000,
            es_hormiga=False,
        ),
        _crear_gasto(
            gasto_id=3,
            fecha=date(2026, 11, 20),
            descripcion="Café noviembre",
            monto_cop=30_000,
            es_hormiga=True,
        ),
        # Diciembre 2026 sin gastos (total 0)
        _crear_gasto(
            gasto_id=4,
            fecha=date(2027, 1, 5),
            descripcion="Gasto enero",
            monto_cop=80_000,
            es_hormiga=True,
        ),
    ]

    resumen = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 10, 1),
        periodo_hasta=date(2027, 1, 31),
    )

    assert resumen.serie_mensual == (
        SerieMensualItem(
            mes="2026-10",
            total_cop=100_000,
            conteo=1,
            total_hormiga_cop=0,
            variacion_pct=None,
            total_fijo_cop=0,
            total_variable_cop=100_000,
        ),
        SerieMensualItem(
            mes="2026-11",
            total_cop=150_000,
            conteo=2,
            total_hormiga_cop=30_000,
            variacion_pct=50.0,
            total_fijo_cop=0,
            total_variable_cop=150_000,
        ),
        SerieMensualItem(
            mes="2026-12",
            total_cop=0,
            conteo=0,
            total_hormiga_cop=0,
            variacion_pct=-100.0,
            total_fijo_cop=0,
            total_variable_cop=0,
        ),
        SerieMensualItem(
            mes="2027-01",
            total_cop=80_000,
            conteo=1,
            total_hormiga_cop=80_000,
            variacion_pct=None,
            total_fijo_cop=0,
            total_variable_cop=80_000,
        ),
    )
    assert sum(item.total_cop for item in resumen.serie_mensual) == resumen.total_cop


def test_resumen_top_hormiga_recurrentes_y_top_individuales_2() -> None:
    """Genera top 10 hormiga, recurrentes (>= 3 normalizados) y top 10 individuales (#2)."""
    gastos: list[Gasto] = []

    # 12 descripciones hormiga distintas para comprobar tope de 10 y orden descendente
    for idx in range(1, 13):
        gastos.append(
            _crear_gasto(
                gasto_id=idx,
                fecha=date(2026, 11, idx),
                descripcion=f"Hormiga {idx:02d}",
                monto_cop=idx * 1_000,
                es_hormiga=True,
            )
        )

    # Recurrente 1 (3 veces con variantes de tildes, mayúsculas y espacios, también hormiga)
    gastos.extend(
        [
            _crear_gasto(
                gasto_id=101,
                fecha=date(2026, 11, 1),
                descripcion="  Café   oficina ",
                monto_cop=10_000,
                es_hormiga=True,
            ),
            _crear_gasto(
                gasto_id=102,
                fecha=date(2026, 11, 2),
                descripcion="cafe oficina",
                monto_cop=10_000,
                es_hormiga=True,
            ),
            _crear_gasto(
                gasto_id=103,
                fecha=date(2026, 11, 3),
                descripcion="Café oficina",
                monto_cop=10_000,
                es_hormiga=True,
            ),
        ]
    )

    # Recurrente 2 (4 veces, no hormiga)
    for dia in range(1, 5):
        gastos.append(
            _crear_gasto(
                gasto_id=200 + dia,
                fecha=date(2026, 11, dia),
                descripcion="Parqueadero",
                monto_cop=25_000,
                es_hormiga=False,
            )
        )

    # Repetida solo 2 veces: NO debe aparecer en gastos_recurrentes
    gastos.extend(
        [
            _crear_gasto(
                gasto_id=301,
                fecha=date(2026, 11, 15),
                descripcion="Panadería",
                monto_cop=15_000,
            ),
            _crear_gasto(
                gasto_id=302,
                fecha=date(2026, 11, 16),
                descripcion="panaderia",
                monto_cop=15_000,
            ),
        ]
    )

    # Un gasto grande sin id para cubrir desempate con id=None
    gasto_mayor = _crear_gasto(
        gasto_id=None,
        fecha=date(2026, 11, 25),
        descripcion="Arriendo",
        monto_cop=1_500_000,
        categoria=Categoria.HOGAR,
    )
    gastos.append(gasto_mayor)

    resumen = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 11, 1),
        periodo_hasta=date(2026, 11, 30),
    )

    assert len(resumen.top_hormiga) == MAX_TOP_HORMIGA == 10
    assert resumen.top_hormiga[0] == TopHormigaItem(
        descripcion="Café oficina",
        monto_acumulado_cop=30_000,
        conteo=3,
    )
    assert resumen.top_hormiga[1] == TopHormigaItem(
        descripcion="Hormiga 12",
        monto_acumulado_cop=12_000,
        conteo=1,
    )
    assert resumen.top_hormiga[-1] == TopHormigaItem(
        descripcion="Hormiga 04",
        monto_acumulado_cop=4_000,
        conteo=1,
    )

    assert MIN_FRECUENCIA_RECURRENTE == 3
    assert resumen.gastos_recurrentes == (
        GastoRecurrenteItem(
            descripcion_normalizada="parqueadero",
            frecuencia=4,
            monto_acumulado_cop=100_000,
            promedio_cop=25_000.0,
        ),
        GastoRecurrenteItem(
            descripcion_normalizada="cafe oficina",
            frecuencia=3,
            monto_acumulado_cop=30_000,
            promedio_cop=10_000.0,
        ),
    )

    assert len(resumen.top_gastos_individuales) == MAX_TOP_GASTOS_INDIVIDUALES == 10
    assert resumen.top_gastos_individuales[0] == gasto_mayor
    montos_top = [g.monto_cop for g in resumen.top_gastos_individuales]
    assert montos_top == sorted(montos_top, reverse=True)


def test_resumen_determinismo_en_invocaciones_y_permutaciones_2() -> None:
    """Invocar repetidas veces o permutar la entrada produce el mismo ResumenAnalitico (#2)."""
    gastos = [
        _crear_gasto(
            gasto_id=1,
            fecha=date(2026, 10, 10),
            descripcion="Café",
            monto_cop=12_000,
            etiquetas=("cafe", "oficina"),
            es_hormiga=True,
        ),
        _crear_gasto(
            gasto_id=2,
            fecha=date(2026, 10, 10),
            descripcion="cafe",
            monto_cop=12_000,
            etiquetas=("oficina",),
            es_hormiga=True,
        ),
        _crear_gasto(
            gasto_id=3,
            fecha=date(2026, 11, 2),
            descripcion="Café",
            monto_cop=12_000,
            etiquetas=("cafe",),
            es_hormiga=True,
        ),
        _crear_gasto(
            gasto_id=4,
            fecha=date(2026, 11, 2),
            descripcion="Almuerzo",
            monto_cop=12_000,
            categoria=Categoria.OTROS,
            beneficiario=Beneficiario.LINA,
            pagado_por=Pagador.LINA,
            metodo_pago=MetodoPago.TRANSFERENCIA,
        ),
    ]

    r1 = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 10, 1),
        periodo_hasta=date(2026, 11, 30),
    )
    r2 = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 10, 1),
        periodo_hasta=date(2026, 11, 30),
    )
    r3 = calcular_resumen_analitico(
        list(reversed(gastos)),
        periodo_desde=date(2026, 10, 1),
        periodo_hasta=date(2026, 11, 30),
    )

    assert r1 == r2
    assert r1 == r3


def test_resumen_lista_vacia_sin_division_por_cero_2() -> None:
    """Lista vacía retorna ceros, tuplas vacías y serie_mensual con variacion_pct nula (#2)."""
    resumen = calcular_resumen_analitico(
        [],
        periodo_desde=date(2026, 10, 1),
        periodo_hasta=date(2026, 12, 31),
    )

    assert resumen.dias_periodo == 92
    assert resumen.total_cop == 0
    assert resumen.conteo == 0
    assert resumen.ticket_promedio_cop == 0.0
    assert resumen.gasto_diario_promedio_cop == 0.0
    assert resumen.total_hormiga_cop == 0
    assert resumen.conteo_hormiga == 0
    assert resumen.porcentaje_hormiga == 0.0
    assert resumen.por_categoria == ()
    assert resumen.por_etiqueta == ()
    assert resumen.por_beneficiario == ()
    assert resumen.por_pagador == ()
    assert resumen.por_metodo_pago == ()
    assert resumen.top_hormiga == ()
    assert resumen.gastos_recurrentes == ()
    assert resumen.top_gastos_individuales == ()
    assert resumen.serie_mensual == (
        SerieMensualItem(
            mes="2026-10",
            total_cop=0,
            conteo=0,
            total_hormiga_cop=0,
            variacion_pct=None,
        ),
        SerieMensualItem(
            mes="2026-11",
            total_cop=0,
            conteo=0,
            total_hormiga_cop=0,
            variacion_pct=None,
        ),
        SerieMensualItem(
            mes="2026-12",
            total_cop=0,
            conteo=0,
            total_hormiga_cop=0,
            variacion_pct=None,
        ),
    )


def test_resumen_validacion_rango_fechas_y_normalizar_descripcion_2() -> None:
    """Valida rango periodo_desde <= periodo_hasta, tipos date y normalizar_descripcion (#2)."""
    with pytest.raises(ValidacionDominioError) as err_invertido:
        calcular_resumen_analitico(
            [],
            periodo_desde=date(2026, 12, 10),
            periodo_hasta=date(2026, 12, 1),
        )
    assert err_invertido.value.campo == "periodo_desde"

    with pytest.raises(ValidacionDominioError) as err_desde_dt:
        calcular_resumen_analitico(
            [],
            periodo_desde=datetime(2026, 12, 1, 10, 0),
            periodo_hasta=date(2026, 12, 31),
        )
    assert err_desde_dt.value.campo == "periodo_desde"

    with pytest.raises(ValidacionDominioError) as err_hasta_dt:
        calcular_resumen_analitico(
            [],
            periodo_desde=date(2026, 12, 1),
            periodo_hasta=datetime(2026, 12, 31, 10, 0),
        )
    assert err_hasta_dt.value.campo == "periodo_hasta"

    resumen_un_dia = calcular_resumen_analitico(
        [
            _crear_gasto(
                fecha=date(2026, 12, 7),
                descripcion="Almuerzo",
                monto_cop=25_000,
            )
        ],
        periodo_desde=date(2026, 12, 7),
        periodo_hasta=date(2026, 12, 7),
    )
    assert resumen_un_dia.dias_periodo == 1
    assert resumen_un_dia.gasto_diario_promedio_cop == 25_000.0
    assert len(resumen_un_dia.serie_mensual) == 1
    assert resumen_un_dia.serie_mensual[0].mes == "2026-12"

    assert normalizar_descripcion("  Café   para  Niños  ") == "cafe para ninos"


def test_resumen_desempates_explicitos_y_etiquetas_no_excluyentes_2() -> None:
    """Verifica desempate alfabético y suma no excluyente de etiquetas (>100% combinado) (#2)."""
    gastos = [
        _crear_gasto(
            gasto_id=10,
            fecha=date(2026, 10, 5),
            descripcion="Compra Z",
            monto_cop=50_000,
            categoria=Categoria.TRANSPORTE,
            beneficiario=Beneficiario.LINA,
            pagado_por=Pagador.LINA,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("transporte", "oficina"),
        ),
        _crear_gasto(
            gasto_id=11,
            fecha=date(2026, 10, 5),
            descripcion="Compra A",
            monto_cop=50_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.DANIEL,
            metodo_pago=MetodoPago.CREDITO,
            etiquetas=("cafe", "oficina"),
        ),
    ]

    resumen = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 10, 1),
        periodo_hasta=date(2026, 10, 31),
    )

    assert resumen.total_cop == 100_000
    # Mismo total y mismo conteo: desempate alfabético ascendente por clave
    assert [d.clave for d in resumen.por_categoria] == ["Alimentación", "Transporte"]
    assert [d.clave for d in resumen.por_beneficiario] == ["Daniel", "Lina"]
    assert [d.clave for d in resumen.por_pagador] == ["Daniel", "Lina"]
    assert [d.clave for d in resumen.por_metodo_pago] == ["Crédito", "Efectivo"]
    # Etiquetas no excluyentes: oficina=100% (100k), cafe=50% (50k), transporte=50% (50k) => 200%
    assert resumen.por_etiqueta == (
        DesgloseItem(
            clave="oficina",
            total_cop=100_000,
            porcentaje=100.0,
            conteo=2,
            promedio_cop=50_000.0,
        ),
        DesgloseItem(
            clave="cafe",
            total_cop=50_000,
            porcentaje=50.0,
            conteo=1,
            promedio_cop=50_000.0,
        ),
        DesgloseItem(
            clave="transporte",
            total_cop=50_000,
            porcentaje=50.0,
            conteo=1,
            promedio_cop=50_000.0,
        ),
    )
    assert sum(d.porcentaje for d in resumen.por_etiqueta) == 200.0
    # Mismo monto y misma fecha: desempate alfabético por descripción en top_gastos_individuales
    assert [g.descripcion for g in resumen.top_gastos_individuales] == ["Compra A", "Compra Z"]


def test_resumen_gasto_diario_promedio_usa_dias_transcurridos_mes_en_curso_16() -> None:
    """Reproduce #16: en mes en curso divide entre dias_transcurridos y no dias_periodo."""
    gastos = [
        _crear_gasto(
            gasto_id=1,
            fecha=date(2026, 12, 2),
            descripcion="Mercado diciembre",
            monto_cop=200_000,
        ),
        _crear_gasto(
            gasto_id=2,
            fecha=date(2026, 12, 10),
            descripcion="Transporte",
            monto_cop=50_000,
        ),
    ]

    resumen = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        fecha_referencia=date(2026, 12, 10),
    )

    assert resumen.dias_periodo == 31
    assert resumen.dias_transcurridos == 10
    assert resumen.gasto_diario_promedio_cop == round(250_000 / 10, 2)


def test_resumen_dias_transcurridos_casos_borde_y_validacion_16() -> None:
    """Verifica dias_transcurridos en periodo cerrado, futuro, None y validación de tipo (#16)."""
    gasto_dic = _crear_gasto(
        gasto_id=10,
        fecha=date(2026, 12, 11),
        descripcion="Reserva futura",
        monto_cop=90_000,
    )

    # Periodo futuro (fecha_referencia < periodo_desde) con gasto existente -> promedio 0.0
    resumen_futuro = calcular_resumen_analitico(
        [gasto_dic],
        periodo_desde=date(2026, 12, 11),
        periodo_hasta=date(2026, 12, 31),
        fecha_referencia=date(2026, 12, 10),
    )
    assert resumen_futuro.dias_periodo == 21
    assert resumen_futuro.dias_transcurridos == 0
    assert resumen_futuro.conteo == 1
    assert resumen_futuro.gasto_diario_promedio_cop == 0.0

    # Periodo cerrado (fecha_referencia > periodo_hasta) -> acota a dias_periodo
    resumen_pasado = calcular_resumen_analitico(
        [_crear_gasto(gasto_id=11, fecha=date(2026, 11, 15), descripcion="Bus", monto_cop=60_000)],
        periodo_desde=date(2026, 11, 1),
        periodo_hasta=date(2026, 11, 30),
        fecha_referencia=date(2026, 12, 10),
    )
    assert resumen_pasado.dias_periodo == 30
    assert resumen_pasado.dias_transcurridos == 30
    assert resumen_pasado.gasto_diario_promedio_cop == 2_000.0

    # fecha_referencia=None conserva compatibilidad asumiendo periodo_hasta
    resumen_sin_ref = calcular_resumen_analitico(
        [_crear_gasto(gasto_id=12, fecha=date(2026, 12, 1), descripcion="Pan", monto_cop=31_000)],
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
    )
    assert resumen_sin_ref.dias_transcurridos == 31
    assert resumen_sin_ref.gasto_diario_promedio_cop == 1_000.0

    # Validación estricta de fecha_referencia (rechaza datetime y no-date)
    with pytest.raises(ValidacionDominioError) as err_dt:
        calcular_resumen_analitico(
            [],
            periodo_desde=date(2026, 12, 1),
            periodo_hasta=date(2026, 12, 31),
            fecha_referencia=datetime(2026, 12, 10, 9, 0),
        )
    assert err_dt.value.campo == "fecha_referencia"

    with pytest.raises(ValidacionDominioError) as err_tipo:
        calcular_resumen_analitico(
            [],
            periodo_desde=date(2026, 12, 1),
            periodo_hasta=date(2026, 12, 31),
            fecha_referencia="2026-12-10",  # type: ignore[arg-type]
        )
    assert err_tipo.value.campo == "fecha_referencia"


def test_resumen_proyeccion_cierre_mes_en_curso_y_casos_nulos_17() -> None:
    """Calcula proyeccion_cierre_cop solo en mes calendario completo en curso (#17)."""
    gasto_dic = _crear_gasto(
        gasto_id=1,
        fecha=date(2026, 12, 4),
        descripcion="Mercado",
        monto_cop=250_000,
    )

    # Mes calendario completo en curso (día 10 de 31) -> proyecta linealmente
    res_en_curso = calcular_resumen_analitico(
        [gasto_dic],
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        fecha_referencia=date(2026, 12, 10),
    )
    assert res_en_curso.proyeccion_cierre_cop == round((250_000 / 10) * 31)

    # Mes en curso sin gastos -> proyecta 0
    res_cero = calcular_resumen_analitico(
        [],
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        fecha_referencia=date(2026, 12, 10),
    )
    assert res_cero.proyeccion_cierre_cop == 0

    # Último día del mes (dias_transcurridos == dias_periodo) -> None
    res_ultimo_dia = calcular_resumen_analitico(
        [gasto_dic],
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        fecha_referencia=date(2026, 12, 31),
    )
    assert res_ultimo_dia.proyeccion_cierre_cop is None

    # Mes ya cerrado -> None
    res_cerrado = calcular_resumen_analitico(
        [_crear_gasto(gasto_id=2, fecha=date(2026, 11, 5), descripcion="Bus", monto_cop=60_000)],
        periodo_desde=date(2026, 11, 1),
        periodo_hasta=date(2026, 11, 30),
        fecha_referencia=date(2026, 12, 10),
    )
    assert res_cerrado.proyeccion_cierre_cop is None

    # Mes futuro (dias_transcurridos == 0) -> None
    res_futuro = calcular_resumen_analitico(
        [],
        periodo_desde=date(2027, 1, 1),
        periodo_hasta=date(2027, 1, 31),
        fecha_referencia=date(2026, 12, 10),
    )
    assert res_futuro.proyeccion_cierre_cop is None

    # Rangos que no son un mes calendario completo único -> None
    for desde, hasta in (
        (date(2026, 12, 2), date(2026, 12, 31)),
        (date(2026, 12, 1), date(2026, 12, 20)),
        (date(2026, 11, 1), date(2026, 12, 31)),
        (date(2026, 11, 8), date(2026, 12, 7)),
    ):
        res_parcial = calcular_resumen_analitico(
            [gasto_dic],
            periodo_desde=desde,
            periodo_hasta=hasta,
            fecha_referencia=date(2026, 12, 10),
        )
        assert res_parcial.proyeccion_cierre_cop is None


def test_resumen_comparativo_periodo_anterior_y_validaciones_17() -> None:
    """Calcula totales del periodo anterior equivalente, corte por fecha y variación (#17)."""
    gastos_actual = [
        _crear_gasto(
            gasto_id=1,
            fecha=date(2026, 12, 5),
            descripcion="Mercado dic",
            monto_cop=250_000,
        ),
    ]
    gastos_anterior = [
        _crear_gasto(
            gasto_id=10,
            fecha=date(2026, 10, 31),
            descripcion="Fuera de rango",
            monto_cop=999_000,
        ),
        _crear_gasto(
            gasto_id=11,
            fecha=date(2026, 11, 10),
            descripcion="Dentro corte nov",
            monto_cop=200_000,
        ),
        _crear_gasto(
            gasto_id=12,
            fecha=date(2026, 11, 20),
            descripcion="Despues corte nov",
            monto_cop=300_000,
        ),
    ]

    res = calcular_resumen_analitico(
        gastos_actual,
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        fecha_referencia=date(2026, 12, 10),
        gastos_periodo_anterior=gastos_anterior,
        periodo_anterior_desde=date(2026, 11, 1),
        periodo_anterior_hasta=date(2026, 11, 30),
    )
    assert res.total_periodo_anterior_cop == 500_000
    assert res.total_anterior_misma_fecha_cop == 200_000
    assert res.variacion_vs_anterior_pct == 25.0

    # Sin gastos en el corte equivalente del periodo anterior -> variacion_vs_anterior_pct is None
    res_sin_base = calcular_resumen_analitico(
        gastos_actual,
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        fecha_referencia=date(2026, 12, 10),
        gastos_periodo_anterior=[gastos_anterior[2]],
        periodo_anterior_desde=date(2026, 11, 1),
        periodo_anterior_hasta=date(2026, 11, 30),
    )
    assert res_sin_base.total_periodo_anterior_cop == 300_000
    assert res_sin_base.total_anterior_misma_fecha_cop == 0
    assert res_sin_base.variacion_vs_anterior_pct is None

    # dias_transcurridos == 0 -> total_anterior_misma_fecha_cop == 0 y variacion None
    res_futuro = calcular_resumen_analitico(
        [],
        periodo_desde=date(2026, 12, 11),
        periodo_hasta=date(2026, 12, 31),
        fecha_referencia=date(2026, 12, 10),
        gastos_periodo_anterior=gastos_anterior,
        periodo_anterior_desde=date(2026, 11, 1),
        periodo_anterior_hasta=date(2026, 11, 30),
    )
    assert res_futuro.total_periodo_anterior_cop == 500_000
    assert res_futuro.total_anterior_misma_fecha_cop == 0
    assert res_futuro.variacion_vs_anterior_pct is None

    # Mes más largo vs mes más corto (marzo día 30 vs febrero 28 días)
    res_marzo = calcular_resumen_analitico(
        [_crear_gasto(gasto_id=20, fecha=date(2026, 3, 15), descripcion="Mar", monto_cop=150_000)],
        periodo_desde=date(2026, 3, 1),
        periodo_hasta=date(2026, 3, 31),
        fecha_referencia=date(2026, 3, 30),
        gastos_periodo_anterior=[
            _crear_gasto(gasto_id=21, fecha=date(2026, 2, 28), descripcion="Feb", monto_cop=100_000)
        ],
        periodo_anterior_desde=date(2026, 2, 1),
        periodo_anterior_hasta=date(2026, 2, 28),
    )
    assert res_marzo.total_periodo_anterior_cop == 100_000
    assert res_marzo.total_anterior_misma_fecha_cop == 100_000
    assert res_marzo.variacion_vs_anterior_pct == 50.0

    # Sin rango anterior explícito -> defaults en cero y variación None
    assert res_marzo is not None
    res_sin_ant = calcular_resumen_analitico(
        gastos_actual,
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        fecha_referencia=date(2026, 12, 10),
    )
    assert res_sin_ant.total_periodo_anterior_cop == 0
    assert res_sin_ant.total_anterior_misma_fecha_cop == 0
    assert res_sin_ant.variacion_vs_anterior_pct is None

    # Rango anterior incompleto o invertido -> ValidacionDominioError
    with pytest.raises(ValidacionDominioError) as err_falta_hasta:
        calcular_resumen_analitico(
            [],
            periodo_desde=date(2026, 12, 1),
            periodo_hasta=date(2026, 12, 31),
            periodo_anterior_desde=date(2026, 11, 1),
        )
    assert err_falta_hasta.value.campo == "periodo_anterior_hasta"

    with pytest.raises(ValidacionDominioError) as err_falta_desde:
        calcular_resumen_analitico(
            [],
            periodo_desde=date(2026, 12, 1),
            periodo_hasta=date(2026, 12, 31),
            periodo_anterior_hasta=date(2026, 11, 30),
        )
    assert err_falta_desde.value.campo == "periodo_anterior_desde"

    with pytest.raises(ValidacionDominioError) as err_invertido:
        calcular_resumen_analitico(
            [],
            periodo_desde=date(2026, 12, 1),
            periodo_hasta=date(2026, 12, 31),
            periodo_anterior_desde=date(2026, 11, 30),
            periodo_anterior_hasta=date(2026, 11, 1),
        )
    assert err_invertido.value.campo == "periodo_desde"


def test_resumen_serie_ultimos_6_meses_y_cruce_anio_18() -> None:
    """Calcula serie_ultimos_6_meses de 6 meses calendario hasta periodo_hasta (#18)."""
    gastos_actual = [
        _crear_gasto(
            gasto_id=1,
            fecha=date(2026, 2, 10),
            descripcion="Gasto feb",
            monto_cop=120_000,
        ),
    ]
    gastos_ventana = [
        # Fuera de ventana (ago 2025): debe ignorarse sin error
        _crear_gasto(
            gasto_id=9,
            fecha=date(2025, 8, 25),
            descripcion="Muy viejo",
            monto_cop=999_000,
        ),
        _crear_gasto(
            gasto_id=10,
            fecha=date(2025, 9, 15),
            descripcion="Sep",
            monto_cop=100_000,
        ),
        _crear_gasto(
            gasto_id=11,
            fecha=date(2025, 11, 5),
            descripcion="Nov hormiga",
            monto_cop=20_000,
            es_hormiga=True,
        ),
        *gastos_actual,
    ]

    # Con gastos_ventana_6_meses explícito y cruce de año (2025-09..2026-02)
    res_con_ventana = calcular_resumen_analitico(
        gastos_actual,
        periodo_desde=date(2026, 2, 1),
        periodo_hasta=date(2026, 2, 28),
        gastos_ventana_6_meses=gastos_ventana,
    )
    assert [s.mes for s in res_con_ventana.serie_ultimos_6_meses] == [
        "2025-09",
        "2025-10",
        "2025-11",
        "2025-12",
        "2026-01",
        "2026-02",
    ]
    assert res_con_ventana.serie_ultimos_6_meses[0].total_cop == 100_000
    assert res_con_ventana.serie_ultimos_6_meses[1].total_cop == 0
    assert res_con_ventana.serie_ultimos_6_meses[2].total_cop == 20_000
    assert res_con_ventana.serie_ultimos_6_meses[2].total_hormiga_cop == 20_000
    assert res_con_ventana.serie_ultimos_6_meses[5].total_cop == 120_000

    # Sin gastos_ventana_6_meses (None): usa gastos filtrados a los últimos 6 meses
    res_sin_ventana = calcular_resumen_analitico(
        gastos_ventana,
        periodo_desde=date(2026, 2, 1),
        periodo_hasta=date(2026, 2, 28),
    )
    assert res_sin_ventana.serie_ultimos_6_meses == res_con_ventana.serie_ultimos_6_meses


def test_resumen_serie_diaria_acumulada_en_curso_corte_y_mes_corto_18() -> None:
    """Genera serie_diaria_acumulada 1..N con corte en fecha_ref y arrastre previo (#18)."""
    gastos_marzo = [
        _crear_gasto(gasto_id=1, fecha=date(2026, 3, 1), descripcion="Dia 1", monto_cop=50_000),
        _crear_gasto(gasto_id=2, fecha=date(2026, 3, 3), descripcion="Dia 3", monto_cop=30_000),
    ]
    gastos_febrero = [
        _crear_gasto(gasto_id=10, fecha=date(2026, 2, 2), descripcion="Feb 2", monto_cop=40_000),
        _crear_gasto(gasto_id=11, fecha=date(2026, 2, 28), descripcion="Feb 28", monto_cop=60_000),
    ]

    res = calcular_resumen_analitico(
        gastos_marzo,
        periodo_desde=date(2026, 3, 1),
        periodo_hasta=date(2026, 3, 31),
        fecha_referencia=date(2026, 3, 3),
        gastos_periodo_anterior=gastos_febrero,
        periodo_anterior_desde=date(2026, 2, 1),
        periodo_anterior_hasta=date(2026, 2, 28),
    )

    assert len(res.serie_diaria_acumulada) == 31
    assert res.serie_diaria_acumulada[0] == PuntoDiarioAcumulado(
        dia=1,
        fecha=date(2026, 3, 1),
        acumulado_actual_cop=50_000,
        acumulado_anterior_cop=0,
    )
    assert res.serie_diaria_acumulada[1] == PuntoDiarioAcumulado(
        dia=2,
        fecha=date(2026, 3, 2),
        acumulado_actual_cop=50_000,
        acumulado_anterior_cop=40_000,
    )
    assert res.serie_diaria_acumulada[2] == PuntoDiarioAcumulado(
        dia=3,
        fecha=date(2026, 3, 3),
        acumulado_actual_cop=80_000,
        acumulado_anterior_cop=40_000,
    )
    # Días futuros: acumulado_actual_cop es None
    assert res.serie_diaria_acumulada[3].dia == 4
    assert res.serie_diaria_acumulada[3].acumulado_actual_cop is None
    assert res.serie_diaria_acumulada[3].acumulado_anterior_cop == 40_000
    # Día 28 de febrero sumó +60k = 100k; días 29..31 arrastran 100k sin volver a sumar
    assert res.serie_diaria_acumulada[27].acumulado_anterior_cop == 100_000
    assert res.serie_diaria_acumulada[28].acumulado_anterior_cop == 100_000
    assert res.serie_diaria_acumulada[30].dia == 31
    assert res.serie_diaria_acumulada[30].fecha == date(2026, 3, 31)
    assert res.serie_diaria_acumulada[30].acumulado_actual_cop is None
    assert res.serie_diaria_acumulada[30].acumulado_anterior_cop == 100_000

    # Sin periodo anterior explícito -> acumulado_anterior_cop en 0 y periodo futuro -> actual None
    res_futuro_sin_prev = calcular_resumen_analitico(
        [],
        periodo_desde=date(2026, 4, 1),
        periodo_hasta=date(2026, 4, 3),
        fecha_referencia=date(2026, 3, 31),
    )
    assert [p.acumulado_actual_cop for p in res_futuro_sin_prev.serie_diaria_acumulada] == [
        None,
        None,
        None,
    ]
    assert [p.acumulado_anterior_cop for p in res_futuro_sin_prev.serie_diaria_acumulada] == [
        0,
        0,
        0,
    ]


def test_resumen_tendencia_categorias_3m_y_cruce_anio_19() -> None:
    """Calcula tendencia_categorias comparando periodo actual vs promedio 3 meses previos (#19)."""
    gastos_actual = [
        _crear_gasto(
            gasto_id=1,
            fecha=date(2026, 2, 10),
            descripcion="Mercado feb",
            monto_cop=150_000,
            categoria=Categoria.ALIMENTACION,
        ),
        _crear_gasto(
            gasto_id=2,
            fecha=date(2026, 2, 15),
            descripcion="Curso",
            monto_cop=60_000,
            categoria=Categoria.EDUCACION,
        ),
        _crear_gasto(
            gasto_id=3,
            fecha=date(2026, 2, 20),
            descripcion="Uber",
            monto_cop=40_000,
            categoria=Categoria.TRANSPORTE,
        ),
    ]
    gastos_ventana = [
        # Octubre 2025 (4 meses antes: NO entra en promedio 3m para feb 2026)
        _crear_gasto(
            gasto_id=10,
            fecha=date(2025, 10, 10),
            descripcion="Mercado oct",
            monto_cop=900_000,
            categoria=Categoria.ALIMENTACION,
        ),
        # Nov 2025, Dic 2025, Ene 2026 -> Alimentación: (90k + 120k + 90k)/3 = 100k -> +50%
        _crear_gasto(
            gasto_id=11,
            fecha=date(2025, 11, 5),
            descripcion="Mercado nov",
            monto_cop=90_000,
            categoria=Categoria.ALIMENTACION,
        ),
        _crear_gasto(
            gasto_id=12,
            fecha=date(2025, 12, 12),
            descripcion="Mercado dic",
            monto_cop=120_000,
            categoria=Categoria.ALIMENTACION,
        ),
        _crear_gasto(
            gasto_id=13,
            fecha=date(2026, 1, 18),
            descripcion="Mercado ene",
            monto_cop=90_000,
            categoria=Categoria.ALIMENTACION,
        ),
        # Transporte: solo Ene 2026 = 120k -> prom 3m = 40k -> 0.0%
        _crear_gasto(
            gasto_id=14,
            fecha=date(2026, 1, 20),
            descripcion="Bus ene",
            monto_cop=120_000,
            categoria=Categoria.TRANSPORTE,
        ),
        # Salud: solo Dic 2025 = 90k -> prom 3m = 30k, actual = 0 -> -100.0%
        _crear_gasto(
            gasto_id=15,
            fecha=date(2025, 12, 5),
            descripcion="Cita dic",
            monto_cop=90_000,
            categoria=Categoria.SALUD,
        ),
        *gastos_actual,
    ]

    res = calcular_resumen_analitico(
        gastos_actual,
        periodo_desde=date(2026, 2, 1),
        periodo_hasta=date(2026, 2, 28),
        gastos_ventana_6_meses=gastos_ventana,
    )

    assert res.tendencia_categorias == (
        TendenciaCategoriaItem(
            categoria="Alimentación",
            total_actual_cop=150_000,
            promedio_3m_cop=100_000.0,
            variacion_pct=50.0,
        ),
        TendenciaCategoriaItem(
            categoria="Educación",
            total_actual_cop=60_000,
            promedio_3m_cop=0.0,
            variacion_pct=None,
        ),
        TendenciaCategoriaItem(
            categoria="Transporte",
            total_actual_cop=40_000,
            promedio_3m_cop=40_000.0,
            variacion_pct=0.0,
        ),
        TendenciaCategoriaItem(
            categoria="Salud",
            total_actual_cop=0,
            promedio_3m_cop=30_000.0,
            variacion_pct=-100.0,
        ),
    )

    # Sin gastos_ventana_6_meses explícito: usa gastos filtrados
    res_sin_ventana = calcular_resumen_analitico(
        gastos_ventana,
        periodo_desde=date(2026, 2, 1),
        periodo_hasta=date(2026, 2, 28),
    )
    assert res_sin_ventana.tendencia_categorias == res.tendencia_categorias


def test_resumen_gastos_recurrentes_90d_ventana_exacta_19() -> None:
    """Calcula gastos_recurrentes_90d en los 90 días previos a periodo_hasta inclusive (#19)."""
    # periodo_hasta = 2026-12-07 -> inicio_90d = 2026-12-07 - 89 días = 2026-09-09
    gastos_actual = [
        _crear_gasto(
            gasto_id=1,
            fecha=date(2026, 12, 2),
            descripcion="Café oficina",
            monto_cop=12_000,
        ),
    ]
    gastos_ventana = [
        # 90 días antes (2026-09-08): queda FUERA de la ventana de 90 días
        _crear_gasto(
            gasto_id=10,
            fecha=date(2026, 9, 8),
            descripcion="Suscripción nube",
            monto_cop=30_000,
        ),
        # Día 89 exacto (2026-09-09): entra en ventana (1ra de 3 para Café)
        _crear_gasto(
            gasto_id=11,
            fecha=date(2026, 9, 9),
            descripcion="Cafe oficina",
            monto_cop=9_000,
        ),
        _crear_gasto(
            gasto_id=12,
            fecha=date(2026, 10, 15),
            descripcion="CAFÉ   OFICINA",
            monto_cop=9_000,
        ),
        # Suscripción solo 2 veces dentro de los 90 días -> no es recurrente 90d
        _crear_gasto(
            gasto_id=13,
            fecha=date(2026, 10, 1),
            descripcion="Suscripción nube",
            monto_cop=30_000,
        ),
        _crear_gasto(
            gasto_id=14,
            fecha=date(2026, 11, 1),
            descripcion="Suscripción nube",
            monto_cop=30_000,
        ),
        # Posterior a periodo_hasta (2026-12-08): NO entra en la ventana hasta periodo_hasta
        _crear_gasto(
            gasto_id=15,
            fecha=date(2026, 12, 8),
            descripcion="Suscripción nube",
            monto_cop=30_000,
        ),
        *gastos_actual,
    ]

    res = calcular_resumen_analitico(
        gastos_actual,
        periodo_desde=date(2026, 11, 8),
        periodo_hasta=date(2026, 12, 7),
        gastos_ventana_6_meses=gastos_ventana,
    )

    assert res.gastos_recurrentes == ()
    assert res.gastos_recurrentes_90d == (
        GastoRecurrenteItem(
            descripcion_normalizada="cafe oficina",
            frecuencia=3,
            monto_acumulado_cop=30_000,
            promedio_cop=10_000.0,
        ),
    )


def test_resumen_fijo_vs_variable_y_serie_mensual_20() -> None:
    """Calcula total_fijo_cop, conteo_fijo, porcentaje_fijo y total_variable_cop (#20)."""
    gastos = [
        _crear_gasto(
            gasto_id=1,
            fecha=date(2026, 11, 5),
            descripcion="Arriendo noviembre",
            monto_cop=1_500_000,
            categoria=Categoria.HOGAR,
            es_fijo=True,
        ),
        _crear_gasto(
            gasto_id=2,
            fecha=date(2026, 11, 15),
            descripcion="Mercado noviembre",
            monto_cop=500_000,
            categoria=Categoria.ALIMENTACION,
            es_fijo=False,
        ),
        _crear_gasto(
            gasto_id=3,
            fecha=date(2026, 12, 2),
            descripcion="Arriendo diciembre",
            monto_cop=1_500_000,
            categoria=Categoria.HOGAR,
            es_fijo=True,
        ),
        _crear_gasto(
            gasto_id=4,
            fecha=date(2026, 12, 6),
            descripcion="Colegio Liam",
            monto_cop=500_000,
            categoria=Categoria.EDUCACION,
            es_fijo=True,
        ),
        _crear_gasto(
            gasto_id=5,
            fecha=date(2026, 12, 7),
            descripcion="Café",
            monto_cop=1_000_000,
            categoria=Categoria.ALIMENTACION,
            es_hormiga=True,
            es_fijo=False,
        ),
    ]

    res = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 11, 1),
        periodo_hasta=date(2026, 12, 31),
    )
    assert res.total_cop == 5_000_000
    assert res.total_fijo_cop == 3_500_000
    assert res.conteo_fijo == 3
    assert res.porcentaje_fijo == 70.0
    assert res.total_variable_cop == 1_500_000

    assert len(res.serie_mensual) == 2
    assert res.serie_mensual[0].mes == "2026-11"
    assert res.serie_mensual[0].total_fijo_cop == 1_500_000
    assert res.serie_mensual[0].total_variable_cop == 500_000
    assert res.serie_mensual[1].mes == "2026-12"
    assert res.serie_mensual[1].total_fijo_cop == 2_000_000
    assert res.serie_mensual[1].total_variable_cop == 1_000_000

    res_vacio = calcular_resumen_analitico(
        [],
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
    )
    assert res_vacio.total_fijo_cop == 0
    assert res_vacio.conteo_fijo == 0
    assert res_vacio.porcentaje_fijo == 0.0
    assert res_vacio.total_variable_cop == 0
    assert res_vacio.serie_mensual[0].total_fijo_cop == 0
    assert res_vacio.serie_mensual[0].total_variable_cop == 0


def test_resumen_por_dia_semana_lunes_a_domingo_y_vacio_21() -> None:
    """Calcula por_dia_semana ordenado de Lunes a Domingo o vacío si no hay gastos (#21)."""
    # 2026-12-07 es Lunes, 2026-12-09 Miércoles, 2026-12-13 Domingo
    gastos = [
        _crear_gasto(
            gasto_id=1,
            fecha=date(2026, 12, 13),  # Domingo
            descripcion="Almuerzo domingo",
            monto_cop=100_000,
        ),
        _crear_gasto(
            gasto_id=2,
            fecha=date(2026, 12, 7),  # Lunes
            descripcion="Café lunes",
            monto_cop=20_000,
        ),
        _crear_gasto(
            gasto_id=3,
            fecha=date(2026, 12, 7),  # Lunes
            descripcion="Almuerzo lunes",
            monto_cop=40_000,
        ),
        _crear_gasto(
            gasto_id=4,
            fecha=date(2026, 12, 9),  # Miércoles
            descripcion="Transporte miércoles",
            monto_cop=40_000,
        ),
    ]

    res = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
    )

    assert res.total_cop == 200_000
    assert res.por_dia_semana == (
        DesgloseItem("Lunes", 60_000, 30.0, 2, 30_000.0),
        DesgloseItem("Martes", 0, 0.0, 0, 0.0),
        DesgloseItem("Miércoles", 40_000, 20.0, 1, 40_000.0),
        DesgloseItem("Jueves", 0, 0.0, 0, 0.0),
        DesgloseItem("Viernes", 0, 0.0, 0, 0.0),
        DesgloseItem("Sábado", 0, 0.0, 0, 0.0),
        DesgloseItem("Domingo", 100_000, 50.0, 1, 100_000.0),
    )

    res_vacio = calcular_resumen_analitico(
        [],
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
    )
    assert res_vacio.por_dia_semana == ()
