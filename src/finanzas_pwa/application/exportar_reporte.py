"""Caso de uso ExportarReporte: generación en memoria de reportes CSV y Markdown."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from finanzas_pwa.application.filtros import (
    ConsultaAnalitica,
    RelojUtc,
    obtener_ahora_utc,
    resolver_filtro_consulta,
)
from finanzas_pwa.application.puertos import GastoRepositoryPort, ReportExporterPort
from finanzas_pwa.domain import (
    ValidacionDominioError,
    calcular_resumen_analitico,
    fecha_actual_bogota,
)


@dataclass(frozen=True)
class ReporteExportado:
    """Resultado en memoria de la exportación manual de un reporte descargable."""

    contenido: bytes
    media_type: str
    nombre_archivo: str
    total_registros: int
    periodo_desde: date
    periodo_hasta: date


class ExportarReporte:
    """Orquesta filtrado, cálculo analítico en dominio y serialización en memoria por formato."""

    def __init__(
        self,
        gasto_repo: GastoRepositoryPort,
        exportadores: Mapping[str, ReportExporterPort],
        *,
        reloj_utc: RelojUtc | None = None,
    ) -> None:
        self._gasto_repo = gasto_repo
        self._exportadores: dict[str, ReportExporterPort] = {
            clave.strip().lower(): exportador for clave, exportador in exportadores.items()
        }
        self._reloj_utc = reloj_utc

    def ejecutar(
        self,
        formato: str,
        consulta: ConsultaAnalitica | None = None,
    ) -> ReporteExportado:
        """Genera el archivo descargable en memoria usando el ReportExporterPort del formato."""
        if not isinstance(formato, str) or not formato.strip():
            raise ValidacionDominioError(
                "El formato de exportación es obligatorio.",
                campo="formato",
            )
        formato_normalizado = formato.strip().lower()
        exportador = self._exportadores.get(formato_normalizado)
        if exportador is None:
            raise ValidacionDominioError(
                f"El formato de exportación '{formato}' no está soportado.",
                campo="formato",
            )

        consulta_efectiva = consulta if consulta is not None else ConsultaAnalitica()
        ahora_utc = obtener_ahora_utc(self._reloj_utc)
        filtro, periodo_desde, periodo_hasta = resolver_filtro_consulta(
            consulta_efectiva,
            ahora_utc=ahora_utc,
        )
        gastos = self._gasto_repo.listar(filtro)
        resumen = calcular_resumen_analitico(
            gastos,
            periodo_desde=periodo_desde,
            periodo_hasta=periodo_hasta,
            fecha_referencia=fecha_actual_bogota(ahora_utc),
        )
        contenido = exportador.exportar(
            gastos,
            resumen,
            filtros=filtro,
            generado_en=ahora_utc,
        )
        nombre_archivo = (
            f"gastos_{periodo_desde.isoformat()}_{periodo_hasta.isoformat()}.{exportador.extension}"
        )
        return ReporteExportado(
            contenido=contenido,
            media_type=exportador.media_type,
            nombre_archivo=nombre_archivo,
            total_registros=len(gastos),
            periodo_desde=periodo_desde,
            periodo_hasta=periodo_hasta,
        )
