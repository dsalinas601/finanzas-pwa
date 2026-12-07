"""Caso de uso ConsultarAnalitica: resolución de rangos (@supuesto §8.2) y ResumenAnalitico."""

from finanzas_pwa.application.filtros import (
    ConsultaAnalitica,
    RelojUtc,
    obtener_ahora_utc,
    resolver_filtro_consulta,
)
from finanzas_pwa.application.puertos import GastoRepositoryPort
from finanzas_pwa.domain import ResumenAnalitico, calcular_resumen_analitico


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
        return calcular_resumen_analitico(
            gastos,
            periodo_desde=periodo_desde,
            periodo_hasta=periodo_hasta,
        )
