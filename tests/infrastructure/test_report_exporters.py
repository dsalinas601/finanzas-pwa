"""Pruebas TDD de CsvReportExporter y MarkdownReportExporter en memoria (#6)."""

import builtins
import csv
import io
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from finanzas_pwa.application import (
    ConsultaAnalitica,
    DatosGasto,
    ExportarReporte,
    FiltroGastos,
    RangoRapido,
    RegistrarGasto,
    ReportExporterPort,
)
from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    Gasto,
    MetodoPago,
    Pagador,
    Presupuesto,
    ValidacionDominioError,
    calcular_estado_presupuesto,
    calcular_resumen_analitico,
)
from finanzas_pwa.infrastructure import (
    CSV_HEADERS,
    CsvReportExporter,
    MarkdownReportExporter,
)
from tests.application.dobles import (
    InMemoryEtiquetaRepository,
    InMemoryGastoRepository,
    RelojControlado,
)


def _construir_gastos_completos() -> tuple[Gasto, ...]:
    """Construye una colección rica de gastos con múltiples etiquetas, hormiga y recurrentes."""
    ts_base = datetime(2026, 11, 15, 14, 30, 0, tzinfo=UTC)
    return (
        Gasto(
            id=1,
            fecha=date(2026, 10, 5),
            descripcion="Café oficina",
            monto_cop=12_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.DANIEL,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("oficina", "cafe"),
            es_hormiga=True,
            notas="Pan con queso",
            creado_por_id=1,
            actualizado_por_id=1,
            created_at=ts_base,
            updated_at=ts_base,
        ),
        Gasto(
            id=2,
            fecha=date(2026, 10, 20),
            descripcion="Mercado quincenal",
            monto_cop=1_250_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("mercado", "hogar"),
            es_hormiga=False,
            notas=None,
            creado_por_id=2,
            actualizado_por_id=2,
            created_at=ts_base,
            updated_at=ts_base,
        ),
        Gasto(
            id=3,
            fecha=date(2026, 11, 3),
            descripcion="Cafe   oficina",
            monto_cop=15_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("oficina", "cafe"),
            es_hormiga=True,
            notas="Con almojábana",
            creado_por_id=1,
            actualizado_por_id=2,
            created_at=ts_base,
            updated_at=ts_base,
        ),
        Gasto(
            id=4,
            fecha=date(2026, 11, 12),
            descripcion="Café oficina",
            monto_cop=13_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.LINA,
            pagado_por=Pagador.LINA,
            metodo_pago=MetodoPago.TRANSFERENCIA,
            etiquetas=("oficina", "cafe"),
            es_hormiga=True,
            notas="Promo tarde",
            creado_por_id=2,
            actualizado_por_id=2,
            created_at=ts_base,
            updated_at=ts_base,
        ),
        Gasto(
            id=5,
            fecha=date(2026, 11, 25),
            descripcion="Regalo padres",
            monto_cop=300_000,
            categoria=Categoria.OCIO_FAMILIA,
            beneficiario=Beneficiario.FAMILIA,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.CREDITO,
            etiquetas=("familia",),
            es_hormiga=False,
            notas="Almuerzo aniversario",
            creado_por_id=1,
            actualizado_por_id=1,
            created_at=ts_base,
            updated_at=ts_base,
        ),
    )


def _bloquear_open(monkeypatch: pytest.MonkeyPatch) -> None:
    """Falla la prueba si el exportador intenta abrir cualquier archivo en disco."""

    def _prohibido(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Los exportadores en memoria no deben escribir ni abrir disco.")

    monkeypatch.setattr(builtins, "open", _prohibido)


def test_csv_exporter_cumple_puerto_bom_separador_etiquetas_y_enteros_6(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica CsvReportExporter: ReportExporterPort, BOM UTF-8, ';', '|' y montos enteros (#6)."""
    exporter = CsvReportExporter()
    assert isinstance(exporter, ReportExporterPort)
    assert exporter.media_type == "text/csv; charset=utf-8"
    assert exporter.extension == "csv"

    gastos = _construir_gastos_completos()[:2]
    resumen = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 10, 1),
        periodo_hasta=date(2026, 10, 31),
    )

    _bloquear_open(monkeypatch)
    contenido = exporter.exportar(
        gastos,
        resumen,
        filtros=FiltroGastos(desde=date(2026, 10, 1), hasta=date(2026, 10, 31)),
        generado_en=datetime(2026, 12, 7, 15, 0, tzinfo=UTC),
    )

    assert contenido.startswith(b"\xef\xbb\xbf")
    texto = contenido[3:].decode("utf-8")
    filas = list(csv.reader(io.StringIO(texto), delimiter=";"))
    assert len(filas) == 3
    assert tuple(filas[0]) == CSV_HEADERS

    fila_1 = dict(zip(CSV_HEADERS, filas[1], strict=True))
    assert fila_1["id"] == "1"
    assert fila_1["fecha"] == "2026-10-05"
    assert fila_1["descripcion"] == "Café oficina"
    assert fila_1["monto_cop"] == "12000"
    assert "." not in fila_1["monto_cop"]
    assert "," not in fila_1["monto_cop"]
    assert fila_1["categoria"] == "Alimentación"
    assert fila_1["etiquetas"] == "oficina|cafe"
    assert fila_1["beneficiario"] == "Daniel"
    assert fila_1["pagado_por"] == "Daniel"
    assert fila_1["metodo_pago"] == "Efectivo"
    assert fila_1["es_hormiga"] == "true"
    assert fila_1["notas"] == "Pan con queso"
    assert fila_1["creado_por_id"] == "1"
    assert fila_1["actualizado_por_id"] == "1"
    assert fila_1["created_at"] == "2026-11-15T14:30:00Z"
    assert fila_1["updated_at"] == "2026-11-15T14:30:00Z"

    fila_2 = dict(zip(CSV_HEADERS, filas[2], strict=True))
    assert fila_2["monto_cop"] == "1250000"
    assert fila_2["etiquetas"] == "mercado|hogar"
    assert fila_2["es_hormiga"] == "false"
    assert fila_2["notas"] == ""


def test_csv_exporter_escapa_caracteres_especiales_y_maneja_lista_vacia_6(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica escapado CSV de ';', comillas y saltos de línea, lista vacía y sin disco (#6)."""
    monkeypatch.chdir(tmp_path)
    exporter = CsvReportExporter()

    gasto_especial = Gasto(
        fecha=date(2026, 12, 1),
        descripcion='Almuerzo; "menú ejecutivo"',
        monto_cop=28_000,
        categoria=Categoria.ALIMENTACION,
        beneficiario=Beneficiario.DANIEL,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.DEBITO,
        etiquetas=("almuerzo",),
        notas='Incluye sopa;\n"postre" y jugo',
    )
    resumen = calcular_resumen_analitico(
        (gasto_especial,),
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
    )

    contenido = exporter.exportar((gasto_especial,), resumen)
    assert contenido.startswith(b"\xef\xbb\xbf")
    filas = list(csv.reader(io.StringIO(contenido[3:].decode("utf-8")), delimiter=";"))
    assert len(filas) == 2
    fila = dict(zip(CSV_HEADERS, filas[1], strict=True))
    assert fila["id"] == ""
    assert fila["descripcion"] == 'Almuerzo; "menú ejecutivo"'
    assert fila["notas"] == 'Incluye sopa;\n"postre" y jugo'
    assert fila["created_at"] == ""
    assert fila["updated_at"] == ""

    resumen_vacio = calcular_resumen_analitico(
        (),
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
    )
    vacio = exporter.exportar((), resumen_vacio)
    assert vacio.startswith(b"\xef\xbb\xbf")
    filas_vacio = list(csv.reader(io.StringIO(vacio[3:].decode("utf-8")), delimiter=";"))
    assert len(filas_vacio) == 1
    assert tuple(filas_vacio[0]) == CSV_HEADERS
    assert list(tmp_path.iterdir()) == []


def test_markdown_exporter_cumple_puerto_y_11_secciones_en_orden_exacto_6(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica MarkdownReportExporter y el orden exacto de las 11 secciones de §6.9 (#6)."""
    exporter = MarkdownReportExporter()
    assert isinstance(exporter, ReportExporterPort)
    assert exporter.media_type == "text/markdown; charset=utf-8"
    assert exporter.extension == "md"

    gastos = _construir_gastos_completos()
    resumen = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 10, 1),
        periodo_hasta=date(2026, 11, 30),
    )
    filtros = FiltroGastos(
        desde=date(2026, 10, 1),
        hasta=date(2026, 11, 30),
        etiqueta="oficina",
        categoria=Categoria.ALIMENTACION,
        beneficiario=Beneficiario.DANIEL,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.EFECTIVO,
        es_hormiga=True,
    )
    generado_en = datetime(2026, 12, 7, 15, 30, 0, tzinfo=UTC)

    _bloquear_open(monkeypatch)
    contenido = exporter.exportar(gastos, resumen, filtros=filtros, generado_en=generado_en)
    texto = contenido.decode("utf-8")

    # 1. Front matter YAML
    assert texto.startswith("---\n")
    partes = texto.split("---\n", 2)
    assert len(partes) == 3
    front_matter = partes[1]
    assert "tipo: reporte_gastos_finanzas_pwa" in front_matter
    assert "version_formato:" in front_matter
    assert 'generado_en: "2026-12-07T15:30:00Z"' in front_matter
    assert "zona_horaria: America/Bogota" in front_matter
    assert "moneda: COP" in front_matter
    assert 'periodo_desde: "2026-10-01"' in front_matter
    assert 'periodo_hasta: "2026-11-30"' in front_matter
    assert "filtros_aplicados:" in front_matter
    assert '  etiqueta: "oficina"' in front_matter
    assert '  categoria: "Alimentación"' in front_matter
    assert "  es_hormiga: true" in front_matter
    assert "total_registros: 5" in front_matter

    # Verificar el orden estricto de las 11 secciones de §6.9
    marcadores = [
        "tipo: reporte_gastos_finanzas_pwa",
        "## Contexto y diccionario de datos",
        "## Resumen general",
        "## Desglose por categoría",
        "## Desglose por etiqueta",
        "## Desglose por beneficiario, pagador y método de pago",
        "## Serie mensual",
        "## Gastos hormiga",
        "## Gastos recurrentes",
        "## Top 10 gastos individuales más altos",
        "## Detalle completo de movimientos",
    ]
    posiciones = [texto.index(m) for m in marcadores]
    assert posiciones == sorted(posiciones)
    assert len(set(posiciones)) == 11

    # 2. Contexto y diccionario de datos
    sec_contexto = texto[posiciones[1] : posiciones[2]]
    assert "Compartido" in sec_contexto
    assert "bolsillo familiar" in sec_contexto.lower()
    assert "Familia" in sec_contexto
    assert "externa" in sec_contexto.lower()
    assert "es_hormiga" in sec_contexto
    assert (
        "no son excluyentes" in sec_contexto.lower() or "varios desgloses" in sec_contexto.lower()
    )

    # 3. Resumen general
    sec_resumen = texto[posiciones[2] : posiciones[3]]
    assert "| Días transcurridos | 61 |" in sec_resumen
    assert "1590000" in sec_resumen
    assert "| Conteo de movimientos | 5 |" in sec_resumen
    assert "40000" in sec_resumen
    assert "2.52%" in sec_resumen

    # 4. Desglose por categoría (orden desc: Hogar 1250000 > Ocio / Familia 300000 > Alimentación)
    sec_cat = texto[posiciones[3] : posiciones[4]]
    assert "| categoria | total | % | conteo | promedio |" in sec_cat
    assert sec_cat.index("Hogar") < sec_cat.index("Ocio / Familia") < sec_cat.index("Alimentación")

    # 5. Desglose por etiqueta (con nota no excluyente)
    sec_etiq = texto[posiciones[4] : posiciones[5]]
    assert "no son excluyentes" in sec_etiq.lower()
    assert "| etiqueta | total | % | conteo | promedio |" in sec_etiq
    assert "| oficina | 40000 |" in sec_etiq
    assert "| cafe | 40000 |" in sec_etiq

    # 6. Beneficiario, pagador (nota conciliación externa) y método de pago
    sec_dims = texto[posiciones[5] : posiciones[6]]
    assert "### Por beneficiario" in sec_dims
    assert "### Por pagador" in sec_dims
    assert "conciliación externa" in sec_dims.lower()
    assert "bolsillo familiar" in sec_dims.lower()
    assert "### Por método de pago" in sec_dims
    assert sec_dims.index("### Por beneficiario") < sec_dims.index("### Por pagador")
    assert sec_dims.index("### Por pagador") < sec_dims.index("### Por método de pago")

    # 7. Serie mensual
    sec_serie = texto[posiciones[6] : posiciones[7]]
    assert "| mes | total | conteo | total_hormiga | variacion_pct |" in sec_serie
    assert "| 2026-10 | 1262000 | 2 | 12000 | N/A |" in sec_serie
    assert "| 2026-11 | 328000 | 3 | 28000 | -74.01% |" in sec_serie

    # 8. Gastos hormiga
    sec_hormiga = texto[posiciones[7] : posiciones[8]]
    assert "40000" in sec_hormiga
    assert "Café oficina" in sec_hormiga

    # 9. Gastos recurrentes (>= 3 apariciones)
    sec_rec = texto[posiciones[8] : posiciones[9]]
    assert "| cafe oficina | 3 | 40000 |" in sec_rec

    # 10. Top 10 individuales
    sec_top = texto[posiciones[9] : posiciones[10]]
    assert "| 1 | 2026-10-20 | Mercado quincenal | 1250000 |" in sec_top
    assert "| 2 | 2026-11-25 | Regalo padres | 300000 |" in sec_top

    # 11. Detalle completo de movimientos
    sec_det = texto[posiciones[10] :]
    assert "| id | fecha | descripcion | monto_cop | categoria | etiquetas |" in sec_det
    assert "| oficina|cafe |" not in sec_det  # '|' dentro de etiquetas debe ir escapado como '\|'
    assert r"oficina\|cafe" in sec_det


def test_markdown_exporter_determinismo_byte_a_byte_y_reloj_6(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica determinismo byte a byte, normalización UTC, reloj y sin escritura en disco (#6)."""
    monkeypatch.chdir(tmp_path)
    gastos = _construir_gastos_completos()
    resumen = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 10, 1),
        periodo_hasta=date(2026, 11, 30),
    )
    filtros = FiltroGastos(desde=date(2026, 10, 1), hasta=date(2026, 11, 30))
    ts_utc = datetime(2026, 12, 7, 15, 0, 0, tzinfo=UTC)
    tz_bogota = timezone(timedelta(hours=-5))
    ts_bogota_equivalente = datetime(2026, 12, 7, 10, 0, 0, tzinfo=tz_bogota)

    exporter = MarkdownReportExporter(reloj_utc=lambda: ts_utc)
    rep_1 = exporter.exportar(gastos, resumen, filtros=filtros, generado_en=ts_utc)
    rep_2 = exporter.exportar(gastos, resumen, filtros=filtros, generado_en=ts_utc)
    rep_3 = exporter.exportar(gastos, resumen, filtros=filtros, generado_en=ts_bogota_equivalente)
    rep_reloj = exporter.exportar(gastos, resumen, filtros=filtros)

    assert rep_1 == rep_2
    assert rep_1 == rep_3
    assert rep_1 == rep_reloj
    assert list(tmp_path.iterdir()) == []

    # Reloj por defecto del sistema cuando no se inyecta ni pasa generado_en
    exporter_default = MarkdownReportExporter()
    rep_auto = exporter_default.exportar(gastos, resumen)
    assert b"generado_en: " in rep_auto

    # Datetime sin zona horaria es rechazado con ValidacionDominioError
    with pytest.raises(ValidacionDominioError) as exc_naive:
        exporter.exportar(gastos, resumen, generado_en=datetime(2026, 12, 7, 15, 0, 0))
    assert exc_naive.value.campo == "generado_en"


def test_markdown_exporter_casos_vacios_y_escapado_tablas_6() -> None:
    """Verifica casos vacíos (0 gastos, sin hormiga/recurrentes) y escapado '|' y '\\n' (#6)."""
    exporter = MarkdownReportExporter()
    ts_utc = datetime(2026, 12, 7, 15, 0, 0, tzinfo=UTC)

    # Caso 0 gastos y filtros=None
    resumen_vacio = calcular_resumen_analitico(
        (),
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
    )
    md_vacio = exporter.exportar((), resumen_vacio, filtros=None, generado_en=ts_utc).decode(
        "utf-8"
    )
    assert "total_registros: 0" in md_vacio
    assert "  etiqueta: null" in md_vacio
    assert "  es_hormiga: null" in md_vacio
    assert "| 2026-12 | 0 | 0 | 0 | N/A |" in md_vacio
    assert "_No se registraron gastos hormiga en el periodo._" in md_vacio
    assert "_No se identificaron gastos recurrentes (>= 3 apariciones) en el periodo._" in md_vacio
    assert "_No se registraron movimientos en el periodo._" in md_vacio

    # Caso gasto con '|', '\r\n', '\n', sin etiquetas, sin hormiga y sin recurrentes
    gasto_pipes = Gasto(
        id=9,
        fecha=date(2026, 12, 5),
        descripcion="Compra | ferretería",
        monto_cop=45_000,
        categoria=Categoria.HOGAR,
        beneficiario=Beneficiario.HOGAR,
        pagado_por=Pagador.COMPARTIDO,
        metodo_pago=MetodoPago.EFECTIVO,
        etiquetas=(),
        es_hormiga=False,
        notas="Línea 1 | detalle\r\nLínea 2\nLínea 3",
    )
    resumen_uno = calcular_resumen_analitico(
        (gasto_pipes,),
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
    )
    md_uno = exporter.exportar(
        (gasto_pipes,),
        resumen_uno,
        filtros=FiltroGastos(es_hormiga=False),
        generado_en=ts_utc,
    ).decode("utf-8")
    assert "  es_hormiga: false" in md_uno
    assert r"Compra \| ferretería" in md_uno
    assert r"Línea 1 \| detalle<br>Línea 2<br>Línea 3" in md_uno
    assert "_Sin etiquetas registradas en los movimientos del periodo._" in md_uno
    assert "_No se registraron gastos hormiga en el periodo._" in md_uno
    assert "_No se identificaron gastos recurrentes (>= 3 apariciones) en el periodo._" in md_uno


def test_exportar_reporte_integracion_con_exportadores_reales_6() -> None:
    """Verifica integración ExportarReporte con CsvReportExporter y MarkdownReportExporter (#6)."""
    etiqueta_repo = InMemoryEtiquetaRepository()
    gasto_repo = InMemoryGastoRepository(etiqueta_repo)
    reloj = RelojControlado(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
    registrar = RegistrarGasto(gasto_repo, etiqueta_repo, reloj_utc=reloj)

    registrar.crear(
        DatosGasto(
            fecha=date(2026, 12, 2),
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
            fecha=date(2026, 12, 5),
            descripcion="Mercado hogar",
            monto_cop=180_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("mercado",),
            es_hormiga=False,
        ),
        usuario_id=2,
    )

    exportar = ExportarReporte(
        gasto_repo,
        {
            "csv": CsvReportExporter(),
            "markdown": MarkdownReportExporter(),
        },
        reloj_utc=reloj,
    )

    rep_csv = exportar.ejecutar("csv", ConsultaAnalitica(rango_rapido=RangoRapido.MES_ACTUAL))
    assert rep_csv.media_type == "text/csv; charset=utf-8"
    assert rep_csv.nombre_archivo == "gastos_2026-12-01_2026-12-31.csv"
    assert rep_csv.total_registros == 2
    assert rep_csv.contenido.startswith(b"\xef\xbb\xbf")
    filas = list(csv.reader(io.StringIO(rep_csv.contenido[3:].decode("utf-8")), delimiter=";"))
    assert len(filas) == 3

    rep_md = exportar.ejecutar("markdown", ConsultaAnalitica(rango_rapido=RangoRapido.MES_ACTUAL))
    assert rep_md.media_type == "text/markdown; charset=utf-8"
    assert rep_md.nombre_archivo == "gastos_2026-12-01_2026-12-31.md"
    assert rep_md.total_registros == 2
    texto_md = rep_md.contenido.decode("utf-8")
    assert "tipo: reporte_gastos_finanzas_pwa" in texto_md
    assert 'generado_en: "2026-12-07T15:00:00Z"' in texto_md
    assert "| Días transcurridos | 7 |" in texto_md
    assert "| Gasto diario promedio (COP) | 27857.14 |" in texto_md
    assert "total_registros: 2" in texto_md
    assert "Mercado hogar" in texto_md


def test_exportadores_csv_y_markdown_incluyen_es_fijo_20() -> None:
    """CsvReportExporter y MarkdownReportExporter exponen es_fijo y totales fijo/variable (#20)."""
    ts_utc = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
    gastos = (
        Gasto(
            id=1,
            fecha=date(2026, 12, 1),
            descripcion="Arriendo",
            monto_cop=1_500_000,
            categoria=Categoria.HOGAR,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.TRANSFERENCIA,
            es_fijo=True,
        ),
        Gasto(
            id=2,
            fecha=date(2026, 12, 5),
            descripcion="Mercado",
            monto_cop=500_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            es_fijo=False,
        ),
    )
    resumen = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        fecha_referencia=date(2026, 12, 7),
    )
    filtros = FiltroGastos(desde=date(2026, 12, 1), hasta=date(2026, 12, 31), es_fijo=True)

    assert "es_fijo" in CSV_HEADERS
    csv_bytes = CsvReportExporter().exportar(gastos, resumen, filtros=filtros, generado_en=ts_utc)
    filas = list(csv.reader(io.StringIO(csv_bytes[3:].decode("utf-8")), delimiter=";"))
    fila_1 = dict(zip(CSV_HEADERS, filas[1], strict=True))
    fila_2 = dict(zip(CSV_HEADERS, filas[2], strict=True))
    assert fila_1["es_fijo"] == "true"
    assert fila_2["es_fijo"] == "false"

    md_exporter = MarkdownReportExporter()
    md_1 = md_exporter.exportar(gastos, resumen, filtros=filtros, generado_en=ts_utc)
    md_2 = md_exporter.exportar(gastos, resumen, filtros=filtros, generado_en=ts_utc)
    assert md_1 == md_2
    texto_md = md_1.decode("utf-8")
    assert "  es_fijo: true" in texto_md
    assert "`es_fijo`:" in texto_md
    assert "| Total gastos fijos (COP) | 1500000 |" in texto_md
    assert "| Conteo gastos fijos | 1 |" in texto_md
    assert "| Porcentaje gastos fijos | 75.00% |" in texto_md
    assert "| Total gastos variables (COP) | 500000 |" in texto_md
    assert "| es_hormiga | es_fijo | notas |" in texto_md


def test_markdown_exporter_seccion_12_presupuestos_y_compatibilidad_csv_26(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sección 12 determinista '## Presupuestos del periodo', vacío y CSV intacto (#26)."""
    monkeypatch.chdir(tmp_path)
    ts_utc = datetime(2026, 12, 10, 15, 0, tzinfo=UTC)
    gastos = (
        Gasto(
            id=1,
            fecha=date(2026, 12, 3),
            descripcion="Mercado quincena",
            monto_cop=400_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("mercado",),
        ),
        Gasto(
            id=2,
            fecha=date(2026, 12, 5),
            descripcion="Café oficina",
            monto_cop=60_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.DANIEL,
            pagado_por=Pagador.DANIEL,
            metodo_pago=MetodoPago.EFECTIVO,
            etiquetas=("cafe",),
            es_hormiga=True,
        ),
    )
    resumen = calcular_resumen_analitico(
        gastos,
        periodo_desde=date(2026, 12, 1),
        periodo_hasta=date(2026, 12, 31),
        fecha_referencia=date(2026, 12, 10),
    )
    presupuesto_mercado = Presupuesto(
        id=1,
        nombre="Mercado | Diciembre",
        etiqueta="mercado",
        monto_cop=700_000,
        desde=date(2026, 12, 1),
        hasta=date(2026, 12, 31),
    )
    presupuesto_cafe = Presupuesto(
        id=2,
        nombre="Café oficina",
        etiqueta="cafe",
        monto_cop=50_000,
        desde=date(2026, 12, 1),
        hasta=date(2026, 12, 15),
    )
    estados = (
        calcular_estado_presupuesto(
            presupuesto_mercado,
            gastos,
            fecha_referencia=date(2026, 12, 10),
        ),
        calcular_estado_presupuesto(
            presupuesto_cafe,
            gastos,
            fecha_referencia=date(2026, 12, 10),
        ),
    )

    md_exporter = MarkdownReportExporter()
    csv_exporter = CsvReportExporter()
    assert isinstance(md_exporter, ReportExporterPort)
    assert isinstance(csv_exporter, ReportExporterPort)

    _bloquear_open(monkeypatch)
    md_1 = md_exporter.exportar(
        gastos,
        resumen,
        generado_en=ts_utc,
        presupuestos=estados,
    )
    md_2 = md_exporter.exportar(
        gastos,
        resumen,
        generado_en=ts_utc,
        presupuestos=estados,
    )
    assert md_1 == md_2
    assert list(tmp_path.iterdir()) == []

    texto = md_1.decode("utf-8")
    marcadores = [
        "tipo: reporte_gastos_finanzas_pwa",
        "## Contexto y diccionario de datos",
        "## Resumen general",
        "## Desglose por categoría",
        "## Desglose por etiqueta",
        "## Desglose por beneficiario, pagador y método de pago",
        "## Serie mensual",
        "## Gastos hormiga",
        "## Gastos recurrentes",
        "## Top 10 gastos individuales más altos",
        "## Detalle completo de movimientos",
        "## Presupuestos del periodo",
    ]
    posiciones = [texto.index(m) for m in marcadores]
    assert posiciones == sorted(posiciones)
    assert len(set(posiciones)) == 12

    sec_pres = texto[posiciones[11] :]
    assert (
        "| nombre | etiqueta | desde | hasta | monto_cop | gastado_cop | restante_cop | "
        "porcentaje_consumido | porcentaje_tiempo | fase | semaforo | conteo_gastos |"
    ) in sec_pres
    assert (
        r"| Mercado \| Diciembre | mercado | 2026-12-01 | 2026-12-31 | 700000 | 400000 | "
        "300000 | 57.14% | 32.26% | en_curso | en_riesgo | 1 |"
    ) in sec_pres
    assert (
        "| Café oficina | cafe | 2026-12-01 | 2026-12-15 | 50000 | 60000 | "
        "-10000 | 120.00% | 66.67% | en_curso | excedido | 1 |"
    ) in sec_pres

    # Compatibilidad hacia atrás sin presupuestos: sección 12 con mensaje vacío explícito
    md_vacio = md_exporter.exportar(gastos, resumen, generado_en=ts_utc).decode("utf-8")
    assert "## Presupuestos del periodo" in md_vacio
    assert "_No se registraron presupuestos para el periodo._" in md_vacio

    # CsvReportExporter acepta presupuestos=() y produce bytes idénticos sin alterar columnas
    csv_sin = csv_exporter.exportar(gastos, resumen, generado_en=ts_utc)
    csv_con = csv_exporter.exportar(gastos, resumen, generado_en=ts_utc, presupuestos=estados)
    assert csv_con == csv_sin
    filas_csv = list(csv.reader(io.StringIO(csv_con[3:].decode("utf-8")), delimiter=";"))
    assert tuple(filas_csv[0]) == CSV_HEADERS
    assert len(filas_csv) == 3
