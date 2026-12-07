"""Pruebas unitarias en memoria de ConsultarAnalitica y ExportarReporte (#5)."""

from datetime import UTC, date, datetime

import pytest

from finanzas_pwa.application import (
    ConsultaAnalitica,
    ConsultarAnalitica,
    DatosGasto,
    ExportarReporte,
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
    assert res_actual.total_cop == 215_000
    assert res_actual.conteo == 2
    assert res_actual.total_hormiga_cop == 15_000

    res_anterior = analitica.ejecutar(ConsultaAnalitica(rango_rapido="mes_anterior"))
    assert res_anterior.periodo_desde == date(2026, 11, 1)
    assert res_anterior.periodo_hasta == date(2026, 11, 30)
    assert res_anterior.total_cop == 130_000
    assert res_anterior.conteo == 2

    res_30_dias = analitica.ejecutar(ConsultaAnalitica(rango_rapido=RangoRapido.ULTIMOS_30_DIAS))
    assert res_30_dias.periodo_desde == date(2026, 11, 8)
    assert res_30_dias.periodo_hasta == date(2026, 12, 7)
    assert res_30_dias.dias_periodo == 30
    assert res_30_dias.total_cop == 225_000
    assert res_30_dias.conteo == 3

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
