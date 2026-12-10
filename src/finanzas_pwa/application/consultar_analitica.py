"""Caso de uso ConsultarAnalitica: resolución de rangos (@supuesto §8.2) y ResumenAnalitico."""

from dataclasses import replace

from finanzas_pwa.application.filtros import (
    ConsultaAnalitica,
    RelojUtc,
    calcular_periodo_anterior_equivalente,
    calcular_ventana_ultimos_6_meses,
    obtener_ahora_utc,
    resolver_filtro_consulta,
)
from finanzas_pwa.application.puertos import GastoRepositoryPort
from finanzas_pwa.domain import (
    ResumenAnalitico,
    calcular_resumen_analitico,
    fecha_actual_bogota,
)


class ConsultarAnalitica:
    """Resuelve filtros rápidos/manuales en America/Bogota y delega agregación al dominio."""

    def __init__(
        self,
        gasto_repo: GastoRepositoryPort,
        *,
        reloj_utc: RelojUtc | None = None,
    ) -> None:
        self._gasto_repo = gasto_repo
        self._reloj_utc = reloj_utc

    def ejecutar(self, consulta: ConsultaAnalitica | None = None) -> ResumenAnalitico:
        """Consulta gastos filtrados y calcula ResumenAnalitico en el núcleo de dominio."""
        consulta_efectiva = consulta if consulta is not None else ConsultaAnalitica()
        ahora_utc = obtener_ahora_utc(self._reloj_utc)
        filtro, periodo_desde, periodo_hasta = resolver_filtro_consulta(
            consulta_efectiva,
            ahora_utc=ahora_utc,
        )
        gastos = self._gasto_repo.listar(filtro)
        periodo_anterior_desde, periodo_anterior_hasta = calcular_periodo_anterior_equivalente(
            periodo_desde,
            periodo_hasta,
        )
        filtro_anterior = replace(
            filtro,
            desde=periodo_anterior_desde,
            hasta=periodo_anterior_hasta,
        )
        gastos_periodo_anterior = self._gasto_repo.listar(filtro_anterior)
        ventana_6m_desde, ventana_6m_hasta = calcular_ventana_ultimos_6_meses(periodo_hasta)
        filtro_6_meses = replace(
            filtro,
            desde=ventana_6m_desde,
            hasta=ventana_6m_hasta,
        )
        gastos_ventana_6_meses = self._gasto_repo.listar(filtro_6_meses)
        return calcular_resumen_analitico(
            gastos,
            periodo_desde=periodo_desde,
            periodo_hasta=periodo_hasta,
            fecha_referencia=fecha_actual_bogota(ahora_utc),
            gastos_periodo_anterior=gastos_periodo_anterior,
            periodo_anterior_desde=periodo_anterior_desde,
            periodo_anterior_hasta=periodo_anterior_hasta,
            gastos_ventana_6_meses=gastos_ventana_6_meses,
        )
