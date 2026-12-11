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
from finanzas_pwa.application.puertos import (
    FiltroGastos,
    GastoRepositoryPort,
    PresupuestoRepositoryPort,
    ReportExporterPort,
)
from finanzas_pwa.domain import (
    EstadoPresupuesto,
    ValidacionDominioError,
    calcular_estado_presupuesto,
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
        presupuesto_repo: PresupuestoRepositoryPort | None = None,
        reloj_utc: RelojUtc | None = None,
    ) -> None:
        self._gasto_repo = gasto_repo
        self._exportadores: dict[str, ReportExporterPort] = {
            clave.strip().lower(): exportador for clave, exportador in exportadores.items()
        }
        self._presupuesto_repo = presupuesto_repo
        self._reloj_utc = reloj_utc

    def _calcular_presupuestos_periodo(
        self,
        *,
        periodo_desde: date,
        periodo_hasta: date,
        etiqueta: str | None,
        fecha_referencia: date,
    ) -> tuple[EstadoPresupuesto, ...]:
        """Selecciona presupuestos solapados y calcula su estado sobre su ventana completa."""
        if self._presupuesto_repo is None:
            return ()

        presupuestos = self._presupuesto_repo.listar(
            etiqueta=etiqueta,
            solapa_desde=periodo_desde,
            solapa_hasta=periodo_hasta,
        )
        estados: list[EstadoPresupuesto] = []
        for presupuesto in presupuestos:
            gastos_presupuesto = self._gasto_repo.listar(
                FiltroGastos(
                    desde=presupuesto.desde,
                    hasta=presupuesto.hasta,
                    etiqueta=presupuesto.etiqueta,
                )
            )
            estados.append(
                calcular_estado_presupuesto(
                    presupuesto,
                    gastos_presupuesto,
                    fecha_referencia=fecha_referencia,
                )
            )
        estados.sort(
            key=lambda item: (
                item.presupuesto.desde,
                item.presupuesto.hasta,
                item.presupuesto.etiqueta,
                item.presupuesto.nombre,
                item.presupuesto.id or 0,
            )
        )
        return tuple(estados)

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
        hoy_bogota = fecha_actual_bogota(ahora_utc)
        resumen = calcular_resumen_analitico(
            gastos,
            periodo_desde=periodo_desde,
            periodo_hasta=periodo_hasta,
            fecha_referencia=hoy_bogota,
        )
        presupuestos = self._calcular_presupuestos_periodo(
            periodo_desde=periodo_desde,
            periodo_hasta=periodo_hasta,
            etiqueta=filtro.etiqueta,
            fecha_referencia=hoy_bogota,
        )
        contenido = exportador.exportar(
            gastos,
            resumen,
            filtros=filtro,
            generado_en=ahora_utc,
            presupuestos=presupuestos,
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
