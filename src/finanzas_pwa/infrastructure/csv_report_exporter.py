"""Adaptador en memoria CsvReportExporter para ReportExporterPort."""

import csv
import io
from collections.abc import Sequence
from datetime import UTC, datetime

from finanzas_pwa.application.puertos import FiltroGastos
from finanzas_pwa.domain import EstadoPresupuesto, Gasto, ResumenAnalitico

UTF8_BOM = b"\xef\xbb\xbf"
CSV_DELIMITER = ";"
CSV_MEDIA_TYPE = "text/csv; charset=utf-8"
CSV_EXTENSION = "csv"

CSV_HEADERS: tuple[str, ...] = (
    "id",
    "fecha",
    "descripcion",
    "monto_cop",
    "categoria",
    "etiquetas",
    "beneficiario",
    "pagado_por",
    "metodo_pago",
    "es_hormiga",
    "es_fijo",
    "notas",
    "creado_por_id",
    "actualizado_por_id",
    "created_at",
    "updated_at",
)


def _formatear_timestamp_utc(instante: datetime | None) -> str:
    """Serializa un datetime con zona horaria a UTC ISO-8601 o cadena vacía si es None."""
    if instante is None:
        return ""
    return instante.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _serializar_fila_gasto(gasto: Gasto) -> tuple[str, ...]:
    """Convierte un Gasto en una fila CSV con enteros puros COP y etiquetas unidas con '|'."""
    return (
        "" if gasto.id is None else str(gasto.id),
        gasto.fecha.isoformat(),
        gasto.descripcion,
        str(gasto.monto_cop),
        gasto.categoria.value,
        "|".join(gasto.etiquetas),
        gasto.beneficiario.value,
        gasto.pagado_por.value,
        gasto.metodo_pago.value,
        "true" if gasto.es_hormiga else "false",
        "true" if gasto.es_fijo else "false",
        "" if gasto.notas is None else gasto.notas,
        "" if gasto.creado_por_id is None else str(gasto.creado_por_id),
        "" if gasto.actualizado_por_id is None else str(gasto.actualizado_por_id),
        _formatear_timestamp_utc(gasto.created_at),
        _formatear_timestamp_utc(gasto.updated_at),
    )


class CsvReportExporter:
    """Genera reportes CSV en memoria con BOM UTF-8 y separador ';' compatibles con Excel."""

    @property
    def media_type(self) -> str:
        """Tipo MIME HTTP para descargas CSV UTF-8."""
        return CSV_MEDIA_TYPE

    @property
    def extension(self) -> str:
        """Extensión de archivo sin punto para reportes CSV."""
        return CSV_EXTENSION

    def exportar(
        self,
        gastos: Sequence[Gasto],
        resumen: ResumenAnalitico,
        *,
        filtros: FiltroGastos | None = None,
        generado_en: datetime | None = None,
        presupuestos: Sequence[EstadoPresupuesto] = (),
    ) -> bytes:
        """Serializa los gastos filtrados en memoria con BOM UTF-8, ';' y etiquetas con '|'."""
        del resumen, filtros, generado_en, presupuestos
        buffer = io.StringIO(newline="")
        writer = csv.writer(
            buffer,
            delimiter=CSV_DELIMITER,
            quoting=csv.QUOTE_MINIMAL,
            lineterminator="\r\n",
        )
        writer.writerow(CSV_HEADERS)
        for gasto in gastos:
            writer.writerow(_serializar_fila_gasto(gasto))
        return UTF8_BOM + buffer.getvalue().encode("utf-8")
