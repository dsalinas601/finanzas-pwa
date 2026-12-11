"""Pruebas unitarias en memoria de ConsultarAnalitica y ExportarReporte (#5)."""

from datetime import UTC, date, datetime

import pytest

from finanzas_pwa.application import (
    ConsultaAnalitica,
    ConsultarAnalitica,
    DatosGasto,
    DatosPresupuesto,
    ExportarReporte,
    GestionarPresupuestos,
    RangoRapido,
    RegistrarGasto,
    resolver_rango_fechas,
)
from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    MetodoPago,
    Pagador,
    ValidacionDominioError,
)
from tests.application.dobles import (
    FakeReportExporter,
    InMemoryEtiquetaRepository,
    InMemoryGastoRepository,
    InMemoryPresupuestoRepository,
    RelojControlado,
)


def _crear_escenario() -> tuple[
    ConsultarAnalitica,
    ExportarReporte,
    FakeReportExporter,
    FakeReportExporter,
    RelojControlado,
]:
    etiqueta_repo = InMemoryEtiquetaRepository()
    gasto_repo = InMemoryGastoRepository(etiqueta_repo)
    # 2026-12-07 15:00 UTC == 2026-12-07 10:00 America/Bogota
    reloj = RelojControlado(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
    registrar = RegistrarGasto(gasto_repo, etiqueta_repo, reloj_utc=reloj)

    # Gasto de noviembre fuera de los últimos 30 días (2026-11-05)
    registrar.crear(
        DatosGasto(
            fecha=date(2026, 11, 5),
            descripcion="Servicios noviembre",
            monto_cop=120_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.TRANSFERENCIA,
            etiquetas=("servicios",),
            es_hormiga=False,
        ),
        usuario_id=1,
    )
    # Gasto de noviembre dentro de los últimos 30 días (2026-11-20)
    registrar.crear(
        DatosGasto(
            fecha=date(2026, 11, 20),
            descripcion="Café oficina",
            monto_cop=10_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.DANIEL,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("oficina", "cafe"),
            es_hormiga=True,
        ),
        usuario_id=1,
    )
    # Gastos de diciembre
    registrar.crear(
        DatosGasto(
            fecha=date(2026, 12, 3),
            descripcion="Café oficina",
            monto_cop=15_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("oficina", "cafe"),
            es_hormiga=True,
        ),
        usuario_id=1,
    )
    registrar.crear(
        DatosGasto(
            fecha=date(2026, 12, 6),
            descripcion="Mercado hogar",
            monto_cop=200_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("mercado",),
            es_hormiga=False,
        ),
        usuario_id=2,
    )

    csv_exporter = FakeReportExporter(
        media_type="text/csv; charset=utf-8",
        extension="csv",
        prefijo="CSV",
    )
    md_exporter = FakeReportExporter(
        media_type="text/markdown; charset=utf-8",
        extension="md",
        prefijo="MD",
    )
    analitica = ConsultarAnalitica(gasto_repo, reloj_utc=reloj)
    exportar = ExportarReporte(
        gasto_repo,
        {"csv": csv_exporter, "markdown": md_exporter},
        reloj_utc=reloj,
    )
    return analitica, exportar, csv_exporter, md_exporter, reloj


def test_consultar_analitica_filtros_rapidos_supuesto_8_2_america_bogota_5() -> None:
    """[@supuesto §8.2] Resuelve mes_actual, mes_anterior y ultimos_30_dias en Bogotá (#5)."""
    analitica, _, _, _, reloj = _crear_escenario()

    res_actual = analitica.ejecutar(ConsultaAnalitica(rango_rapido=RangoRapido.MES_ACTUAL))
    assert res_actual.periodo_desde == date(2026, 12, 1)
    assert res_actual.periodo_hasta == date(2026, 12, 31)
    assert res_actual.dias_periodo == 31
    assert res_actual.dias_transcurridos == 7
    assert res_actual.total_cop == 215_000
    assert res_actual.conteo == 2
    assert res_actual.gasto_diario_promedio_cop == round(215_000 / 7, 2)
    assert res_actual.total_hormiga_cop == 15_000

    res_anterior = analitica.ejecutar(ConsultaAnalitica(rango_rapido="mes_anterior"))
    assert res_anterior.periodo_desde == date(2026, 11, 1)
    assert res_anterior.periodo_hasta == date(2026, 11, 30)
    assert res_anterior.dias_periodo == 30
    assert res_anterior.dias_transcurridos == 30
    assert res_anterior.total_cop == 130_000
    assert res_anterior.conteo == 2
    assert res_anterior.gasto_diario_promedio_cop == round(130_000 / 30, 2)

    res_30_dias = analitica.ejecutar(ConsultaAnalitica(rango_rapido=RangoRapido.ULTIMOS_30_DIAS))
    assert res_30_dias.periodo_desde == date(2026, 11, 8)
    assert res_30_dias.periodo_hasta == date(2026, 12, 7)
    assert res_30_dias.dias_periodo == 30
    assert res_30_dias.dias_transcurridos == 30
    assert res_30_dias.total_cop == 225_000
    assert res_30_dias.conteo == 3
    assert res_30_dias.gasto_diario_promedio_cop == round(225_000 / 30, 2)

    # Sin parámetros usa mes_actual por defecto; verifica cambio de día UTC vs Bogotá:
    # 2027-01-01 03:00 UTC sigue siendo 2026-12-31 22:00 en America/Bogota.
    reloj.fijar(datetime(2027, 1, 1, 3, 0, tzinfo=UTC))
    res_borde_tz = analitica.ejecutar()
    assert res_borde_tz.periodo_desde == date(2026, 12, 1)
    assert res_borde_tz.periodo_hasta == date(2026, 12, 31)

    # 2027-01-01 06:00 UTC es 2027-01-01 en Bogotá -> mes_anterior cruza al año previo (dic 2026).
    reloj.fijar(datetime(2027, 1, 1, 6, 0, tzinfo=UTC))
    res_enero_anterior = analitica.ejecutar(ConsultaAnalitica(rango_rapido="mes_anterior"))
    assert res_enero_anterior.periodo_desde == date(2026, 12, 1)
    assert res_enero_anterior.periodo_hasta == date(2026, 12, 31)


def test_consultar_analitica_rango_manual_y_filtros_combinados_5() -> None:
    """Combina rango manual desde/hasta con categoría, etiqueta, beneficiario y es_hormiga (#5)."""
    analitica, _, _, _, _ = _crear_escenario()

    resumen = analitica.ejecutar(
        ConsultaAnalitica(
            desde=date(2026, 11, 1),
            hasta=date(2026, 12, 31),
            categoria=Categoria.ALIMENTACION,
            etiqueta="Café",
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.EFECTIVO,
            es_hormiga=True,
        )
    )

    assert resumen.periodo_desde == date(2026, 11, 1)
    assert resumen.periodo_hasta == date(2026, 12, 31)
    assert resumen.total_cop == 15_000
    assert resumen.conteo == 1
    assert len(resumen.serie_mensual) == 2


def test_resolver_rango_fechas_casos_borde_y_errores_5() -> None:
    """Valida mes YYYY-MM, extremos parciales y rechazo de combinaciones inválidas (#5)."""
    ahora = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)

    assert resolver_rango_fechas(mes="2024-02", ahora_utc=ahora) == (
        date(2024, 2, 1),
        date(2024, 2, 29),
    )
    assert resolver_rango_fechas(desde=date(2026, 12, 1), ahora_utc=ahora) == (
        date(2026, 12, 1),
        date(2026, 12, 7),
    )
    assert resolver_rango_fechas(hasta=date(2026, 11, 15), ahora_utc=ahora) == (
        date(2026, 11, 1),
        date(2026, 11, 15),
    )

    with pytest.raises(ValidacionDominioError):
        resolver_rango_fechas(rango_rapido="mes_actual", desde=date(2026, 12, 1), ahora_utc=ahora)

    with pytest.raises(ValidacionDominioError):
        resolver_rango_fechas(rango_rapido="semanal", ahora_utc=ahora)

    with pytest.raises(ValidacionDominioError):
        resolver_rango_fechas(mes="2026-12", hasta=date(2026, 12, 10), ahora_utc=ahora)

    with pytest.raises(ValidacionDominioError):
        resolver_rango_fechas(mes="2026-13", ahora_utc=ahora)

    with pytest.raises(ValidacionDominioError):
        resolver_rango_fechas(mes="diciembre", ahora_utc=ahora)

    with pytest.raises(ValidacionDominioError):
        resolver_rango_fechas(mes=202612, ahora_utc=ahora)  # type: ignore[arg-type]

    with pytest.raises(ValidacionDominioError):
        resolver_rango_fechas(
            desde=date(2026, 12, 10),
            hasta=date(2026, 12, 1),
            ahora_utc=ahora,
        )

    with pytest.raises(ValidacionDominioError):
        resolver_rango_fechas(
            desde=datetime(2026, 12, 1, tzinfo=UTC),
            ahora_utc=ahora,
        )


def test_exportar_reporte_delega_en_dominio_y_report_exporter_port_en_memoria_5() -> None:
    """ExportarReporte filtra, calcula ResumenAnalitico en dominio y delega por formato (#5)."""
    _, exportar, csv_exporter, md_exporter, reloj = _crear_escenario()

    consulta = ConsultaAnalitica(
        rango_rapido=RangoRapido.ULTIMOS_30_DIAS,
        etiqueta="Oficina",
    )

    rep_csv = exportar.ejecutar("CSV", consulta)
    assert rep_csv.media_type == "text/csv; charset=utf-8"
    assert rep_csv.nombre_archivo == "gastos_2026-11-08_2026-12-07.csv"
    assert rep_csv.total_registros == 2
    assert rep_csv.periodo_desde == date(2026, 11, 8)
    assert rep_csv.periodo_hasta == date(2026, 12, 7)
    assert rep_csv.contenido == b"CSV|registros=2|total=25000|desde=2026-11-08|hasta=2026-12-07"
    assert len(csv_exporter.llamadas) == 1
    assert csv_exporter.llamadas[0].generado_en == reloj()
    assert csv_exporter.llamadas[0].filtros is not None
    assert csv_exporter.llamadas[0].filtros.etiqueta == "oficina"

    rep_md = exportar.ejecutar("markdown")
    assert rep_md.media_type == "text/markdown; charset=utf-8"
    assert rep_md.nombre_archivo == "gastos_2026-12-01_2026-12-31.md"
    assert rep_md.total_registros == 2
    assert len(md_exporter.llamadas) == 1

    with pytest.raises(ValidacionDominioError) as exc_vacio:
        exportar.ejecutar("   ")
    assert exc_vacio.value.campo == "formato"

    with pytest.raises(ValidacionDominioError) as exc_desconocido:
        exportar.ejecutar("xlsx")
    assert exc_desconocido.value.campo == "formato"


def test_consultar_analitica_periodo_anterior_equivalente_y_filtros_17() -> None:
    """ConsultarAnalitica consulta el periodo anterior equivalente con los mismos filtros (#17)."""
    analitica, _, _, _, reloj = _crear_escenario()

    # mes_actual (2026-12-01..2026-12-31) en 2026-12-07 -> anterior es 2026-11-01..2026-11-30
    res_dic = analitica.ejecutar(ConsultaAnalitica(rango_rapido=RangoRapido.MES_ACTUAL))
    assert res_dic.proyeccion_cierre_cop == round((215_000 / 7) * 31)
    assert res_dic.total_periodo_anterior_cop == 130_000
    assert res_dic.total_anterior_misma_fecha_cop == 120_000
    assert res_dic.variacion_vs_anterior_pct == round(((215_000 - 120_000) / 120_000) * 100, 2)

    # Filtro de dimensión aplicado al periodo anterior (ALIMENTACION: 15k dic vs 10k nov)
    res_alim = analitica.ejecutar(
        ConsultaAnalitica(
            rango_rapido=RangoRapido.MES_ACTUAL,
            categoria=Categoria.ALIMENTACION,
        )
    )
    assert res_alim.total_cop == 15_000
    assert res_alim.total_periodo_anterior_cop == 10_000
    assert res_alim.total_anterior_misma_fecha_cop == 0
    assert res_alim.variacion_vs_anterior_pct is None

    # mes_anterior (2026-11-01..2026-11-30) -> periodo cerrado: proyeccion_cierre_cop es None
    res_nov = analitica.ejecutar(ConsultaAnalitica(rango_rapido=RangoRapido.MES_ANTERIOR))
    assert res_nov.proyeccion_cierre_cop is None
    assert res_nov.total_periodo_anterior_cop == 0
    assert res_nov.total_anterior_misma_fecha_cop == 0
    assert res_nov.variacion_vs_anterior_pct is None

    # ultimos_30_dias (2026-11-08..2026-12-07) -> ventana previa 2026-10-09..2026-11-07
    # Incluye el gasto de 2026-11-05 (120_000)
    res_30d = analitica.ejecutar(ConsultaAnalitica(rango_rapido=RangoRapido.ULTIMOS_30_DIAS))
    assert res_30d.proyeccion_cierre_cop is None
    assert res_30d.total_periodo_anterior_cop == 120_000
    assert res_30d.total_anterior_misma_fecha_cop == 120_000
    assert res_30d.variacion_vs_anterior_pct == round(((225_000 - 120_000) / 120_000) * 100, 2)

    # Cruce de año en enero: mes_actual=2027-01-01..2027-01-31 -> anterior es 2026-12-01..2026-12-31
    reloj.fijar(datetime(2027, 1, 5, 15, 0, tzinfo=UTC))
    res_ene = analitica.ejecutar(ConsultaAnalitica(rango_rapido=RangoRapido.MES_ACTUAL))
    assert res_ene.total_cop == 0
    assert res_ene.proyeccion_cierre_cop == 0
    assert res_ene.total_periodo_anterior_cop == 215_000
    assert res_ene.total_anterior_misma_fecha_cop == 15_000
    assert res_ene.variacion_vs_anterior_pct == -100.0


def test_consultar_analitica_serie_6_meses_y_diaria_acumulada_18() -> None:
    """ConsultarAnalitica consulta ventana de 6 meses con filtros y arma ritmo diario (#18)."""
    analitica, _, _, _, _ = _crear_escenario()

    # mes_actual=2026-12 en día 7 -> 6 meses: 2026-07..2026-12 filtrados por ALIMENTACION
    res = analitica.ejecutar(
        ConsultaAnalitica(
            rango_rapido=RangoRapido.MES_ACTUAL,
            categoria=Categoria.ALIMENTACION,
        )
    )
    assert [item.mes for item in res.serie_ultimos_6_meses] == [
        "2026-07",
        "2026-08",
        "2026-09",
        "2026-10",
        "2026-11",
        "2026-12",
    ]
    # Solo deben contar gastos de ALIMENTACION: 10k en nov, 15k en dic (excluye HOGAR 120k y 200k)
    assert res.serie_ultimos_6_meses[4].total_cop == 10_000
    assert res.serie_ultimos_6_meses[5].total_cop == 15_000

    assert len(res.serie_diaria_acumulada) == 31
    assert res.serie_diaria_acumulada[2].acumulado_actual_cop == 15_000  # Dic 3
    assert res.serie_diaria_acumulada[6].acumulado_actual_cop == 15_000  # Dic 7 (hoy)
    assert res.serie_diaria_acumulada[7].acumulado_actual_cop is None  # Dic 8 (futuro)
    assert res.serie_diaria_acumulada[19].acumulado_anterior_cop == 10_000  # Nov 20


def test_consultar_analitica_tendencia_categorias_y_recurrentes_90d_19() -> None:
    """ConsultarAnalitica calcula tendencia_categorias (vs 3m) y gastos_recurrentes_90d (#19)."""
    etiqueta_repo = InMemoryEtiquetaRepository()
    gasto_repo = InMemoryGastoRepository(etiqueta_repo)
    reloj = RelojControlado(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
    registrar = RegistrarGasto(gasto_repo, etiqueta_repo, reloj_utc=reloj)

    for fecha_gasto, desc, monto in (
        (date(2026, 10, 5), "Café oficina", 10_000),
        (date(2026, 10, 10), "cafe oficina", 10_000),
        (date(2026, 11, 15), "Mercado", 100_000),
        (date(2026, 12, 5), "Café oficina", 10_000),
    ):
        registrar.crear(
            DatosGasto(
                fecha=fecha_gasto,
                descripcion=desc,
                monto_cop=monto,
                categoria=Categoria.ALIMENTACION,
                beneficiario=Beneficiario.DANIEL,
                pagado_por=Pagador.COMPARTIDO,
                metodo_pago=MetodoPago.EFECTIVO,
            ),
            usuario_id=1,
        )

    analitica = ConsultarAnalitica(gasto_repo, reloj_utc=reloj)
    res = analitica.ejecutar(ConsultaAnalitica(rango_rapido=RangoRapido.MES_ACTUAL))

    assert len(res.tendencia_categorias) == 1
    assert res.tendencia_categorias[0].categoria == "Alimentación"
    assert res.tendencia_categorias[0].total_actual_cop == 10_000
    assert res.tendencia_categorias[0].promedio_3m_cop == 40_000.0
    assert res.tendencia_categorias[0].variacion_pct == -75.0
    assert len(res.gastos_recurrentes_90d) == 1
    assert res.gastos_recurrentes_90d[0].descripcion_normalizada == "cafe oficina"
    assert res.gastos_recurrentes_90d[0].frecuencia == 3


def test_consultar_analitica_y_exportar_es_fijo_20() -> None:
    """ConsultarAnalitica y ExportarReporte soportan filtro y métricas es_fijo (#20)."""
    etiqueta_repo = InMemoryEtiquetaRepository()
    gasto_repo = InMemoryGastoRepository(etiqueta_repo)
    reloj = RelojControlado(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
    registrar = RegistrarGasto(gasto_repo, etiqueta_repo, reloj_utc=reloj)

    registrar.crear(
        DatosGasto(
            fecha=date(2026, 12, 2),
            descripcion="Colegio Liam",
            monto_cop=750_000,
            categoria=Categoria.EDUCACION,
            beneficiario=Beneficiario.LIAM,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.TRANSFERENCIA,
            es_fijo=True,
        ),
        usuario_id=1,
    )
    registrar.crear(
        DatosGasto(
            fecha=date(2026, 12, 5),
            descripcion="Mercado",
            monto_cop=250_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            es_fijo=False,
        ),
        usuario_id=2,
    )

    analitica = ConsultarAnalitica(gasto_repo, reloj_utc=reloj)
    res_todos = analitica.ejecutar(ConsultaAnalitica(rango_rapido=RangoRapido.MES_ACTUAL))
    assert res_todos.total_cop == 1_000_000
    assert res_todos.total_fijo_cop == 750_000
    assert res_todos.conteo_fijo == 1
    assert res_todos.porcentaje_fijo == 75.0
    assert res_todos.total_variable_cop == 250_000

    res_fijos = analitica.ejecutar(
        ConsultaAnalitica(rango_rapido=RangoRapido.MES_ACTUAL, es_fijo=True)
    )
    assert res_fijos.total_cop == 750_000
    assert res_fijos.conteo == 1
    assert res_fijos.total_fijo_cop == 750_000
    assert res_fijos.total_variable_cop == 0

    csv_fake = FakeReportExporter(
        media_type="text/csv; charset=utf-8", extension="csv", prefijo="CSV"
    )
    exportar = ExportarReporte(gasto_repo, {"csv": csv_fake}, reloj_utc=reloj)
    rep = exportar.ejecutar("csv", ConsultaAnalitica(es_fijo=False))
    assert rep.total_registros == 1
    assert csv_fake.llamadas[0].filtros is not None
    assert csv_fake.llamadas[0].filtros.es_fijo is False

    with pytest.raises(ValidacionDominioError) as exc_fijo:
        analitica.ejecutar(ConsultaAnalitica(es_fijo="true"))  # type: ignore[arg-type]
    assert exc_fijo.value.campo == "es_fijo"


def test_exportar_reporte_selecciona_y_calcula_presupuestos_del_periodo_26() -> None:
    """ExportarReporte filtra presupuestos solapados y calcula su ventana completa (#26)."""
    etiqueta_repo = InMemoryEtiquetaRepository()
    gasto_repo = InMemoryGastoRepository(etiqueta_repo)
    presupuesto_repo = InMemoryPresupuestoRepository(etiqueta_repo)
    # 2026-12-07 15:00 UTC == 2026-12-07 10:00 America/Bogota
    reloj = RelojControlado(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
    registrar = RegistrarGasto(gasto_repo, etiqueta_repo, reloj_utc=reloj)
    gestionar_p = GestionarPresupuestos(
        presupuesto_repo,
        gasto_repo,
        etiqueta_repo,
        reloj_utc=reloj,
    )

    # Gasto de noviembre perteneciente a presupuesto que cruza nov->dic
    registrar.crear(
        DatosGasto(
            fecha=date(2026, 11, 25),
            descripcion="Mercado fin de noviembre",
            monto_cop=150_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("mercado",),
        ),
        usuario_id=1,
    )
    # Gasto de diciembre del mismo presupuesto
    registrar.crear(
        DatosGasto(
            fecha=date(2026, 12, 5),
            descripcion="Mercado diciembre",
            monto_cop=200_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("mercado",),
        ),
        usuario_id=2,
    )
    # Gasto de café en diciembre
    registrar.crear(
        DatosGasto(
            fecha=date(2026, 12, 3),
            descripcion="Café oficina",
            monto_cop=25_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.DANIEL,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("cafe",),
            es_hormiga=True,
        ),
        usuario_id=1,
    )

    # Presupuestos: 2 intersectan diciembre, 2 quedan fuera (octubre y enero 2027)
    gestionar_p.crear(
        DatosPresupuesto(
            nombre="Mercado quincena extendida",
            etiqueta="mercado",
            monto_cop=500_000,
            desde=date(2026, 11, 20),
            hasta=date(2026, 12, 20),
        )
    )
    gestionar_p.crear(
        DatosPresupuesto(
            nombre="Café diciembre",
            etiqueta="cafe",
            monto_cop=20_000,
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
        )
    )
    gestionar_p.crear(
        DatosPresupuesto(
            nombre="Servicios octubre",
            etiqueta="servicios",
            monto_cop=150_000,
            desde=date(2026, 10, 1),
            hasta=date(2026, 10, 31),
        )
    )
    gestionar_p.crear(
        DatosPresupuesto(
            nombre="Mercado enero",
            etiqueta="mercado",
            monto_cop=600_000,
            desde=date(2027, 1, 1),
            hasta=date(2027, 1, 31),
        )
    )

    md_fake = FakeReportExporter(
        media_type="text/markdown; charset=utf-8",
        extension="md",
        prefijo="MD",
    )
    exportar = ExportarReporte(
        gasto_repo,
        {"markdown": md_fake},
        presupuesto_repo=presupuesto_repo,
        reloj_utc=reloj,
    )

    exportar.ejecutar("markdown", ConsultaAnalitica(rango_rapido=RangoRapido.MES_ACTUAL))
    assert len(md_fake.llamadas) == 1
    estados = md_fake.llamadas[0].presupuestos
    assert [e.presupuesto.nombre for e in estados] == [
        "Mercado quincena extendida",
        "Café diciembre",
    ]
    # Mercado quincena extendida calcula sobre su ventana completa (nov 25 + dic 5 = 350_000)
    assert estados[0].gastado_cop == 350_000
    assert estados[0].restante_cop == 150_000
    assert estados[0].conteo_gastos == 2
    # Café diciembre excedido (25_000 > 20_000)
    assert estados[1].gastado_cop == 25_000
    assert estados[1].restante_cop == -5_000

    # Si se filtra por etiqueta, solo se incluyen los presupuestos de esa etiqueta
    exportar.ejecutar(
        "markdown",
        ConsultaAnalitica(rango_rapido=RangoRapido.MES_ACTUAL, etiqueta="Café"),
    )
    estados_cafe = md_fake.llamadas[1].presupuestos
    assert [e.presupuesto.nombre for e in estados_cafe] == ["Café diciembre"]

    # Compatibilidad hacia atrás cuando presupuesto_repo=None
    exportar_sin_repo = ExportarReporte(gasto_repo, {"markdown": md_fake}, reloj_utc=reloj)
    exportar_sin_repo.ejecutar("markdown", ConsultaAnalitica(rango_rapido=RangoRapido.MES_ACTUAL))
    assert md_fake.llamadas[2].presupuestos == ()
