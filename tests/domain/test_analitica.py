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
    ResumenAnalitico,
    SerieMensualItem,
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
        ),
        SerieMensualItem(
            mes="2026-11",
            total_cop=150_000,
            conteo=2,
            total_hormiga_cop=30_000,
            variacion_pct=50.0,
        ),
        SerieMensualItem(
            mes="2026-12",
            total_cop=0,
            conteo=0,
            total_hormiga_cop=0,
            variacion_pct=-100.0,
        ),
        SerieMensualItem(
            mes="2027-01",
            total_cop=80_000,
            conteo=1,
            total_hormiga_cop=80_000,
            variacion_pct=None,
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
