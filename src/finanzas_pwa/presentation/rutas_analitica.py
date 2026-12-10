"""Routers REST autenticados de analítica (/api/analitica) y exportación (/api/exportar/*)."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response

from finanzas_pwa.application import (
    ConsultaAnalitica,
    ConsultarAnalitica,
    ExportarReporte,
    RangoRapido,
)
from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    MetodoPago,
    Pagador,
    Usuario,
)
from finanzas_pwa.presentation.constructores import (
    construir_parametros_response,
    construir_parametros_router,
)
from finanzas_pwa.presentation.esquemas_analitica import ResumenAnaliticoResponse
from finanzas_pwa.presentation.rutas_nucleo import (
    EmitirEventoFn,
    _registrar_evento_si_disponible,
)
from finanzas_pwa.presentation.rutas_recursos import _requerir_usuario_id
from finanzas_pwa.presentation.sesion import obtener_usuario_actual

FormatoExportacion = Literal["csv", "markdown"]


def extraer_consulta_analitica(
    rango_rapido: RangoRapido | None = None,
    mes: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    etiqueta: str | None = None,
    categoria: Categoria | None = None,
    beneficiario: Beneficiario | None = None,
    pagado_por: Pagador | None = None,
    metodo_pago: MetodoPago | None = None,
    es_hormiga: bool | None = None,
    es_fijo: bool | None = None,
) -> ConsultaAnalitica:
    """Dependencia FastAPI compartida que construye ConsultaAnalitica desde query params."""
    return ConsultaAnalitica(
        rango_rapido=rango_rapido,
        mes=mes,
        desde=desde,
        hasta=hasta,
        etiqueta=etiqueta,
        categoria=categoria,
        beneficiario=beneficiario,
        pagado_por=pagado_por,
        metodo_pago=metodo_pago,
        es_hormiga=es_hormiga,
        es_fijo=es_fijo,
    )


def crear_router_analitica(*, consultar_analitica: ConsultarAnalitica) -> APIRouter:
    """Construye el router autenticado del dashboard analítico (GET /api/analitica)."""
    router = APIRouter(
        **construir_parametros_router(prefix="/api/analitica", tags=["analitica"]),
    )

    @router.get("", response_model=ResumenAnaliticoResponse)
    def obtener_analitica(
        _usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
        consulta: Annotated[ConsultaAnalitica, Depends(extraer_consulta_analitica)],
    ) -> ResumenAnaliticoResponse:
        """Retorna ResumenAnalitico aplicando filtros rápidos (@supuesto §8.2) o manuales."""
        resumen = consultar_analitica.ejecutar(consulta)
        return ResumenAnaliticoResponse.desde_modelo(resumen)

    return router


def crear_router_exportacion(
    *,
    exportar_reporte: ExportarReporte,
    emitir_evento: EmitirEventoFn | None = None,
) -> APIRouter:
    """Construye el router autenticado de descargas en memoria (/api/exportar/csv y /markdown)."""
    router = APIRouter(
        **construir_parametros_router(prefix="/api/exportar", tags=["exportacion"]),
    )

    def _descargar(
        formato: FormatoExportacion,
        consulta: ConsultaAnalitica,
        usuario: Usuario,
    ) -> Response:
        usuario_id = _requerir_usuario_id(usuario)
        reporte = exportar_reporte.ejecutar(formato=formato, consulta=consulta)
        _registrar_evento_si_disponible(
            emitir_evento,
            "export_descargado",
            nivel="INFO",
            usuario_id=usuario_id,
            detalles={
                "formato": formato,
                "total_registros": reporte.total_registros,
                "periodo_desde": reporte.periodo_desde.isoformat(),
                "periodo_hasta": reporte.periodo_hasta.isoformat(),
            },
        )
        params = construir_parametros_response(
            content=reporte.contenido,
            status_code=200,
            headers={"Content-Disposition": f'attachment; filename="{reporte.nombre_archivo}"'},
            media_type=reporte.media_type,
        )
        return Response(**params)

    @router.get("/csv", response_class=Response)
    def exportar_csv(
        usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
        consulta: Annotated[ConsultaAnalitica, Depends(extraer_consulta_analitica)],
    ) -> Response:
        """Descarga en memoria los gastos filtrados en formato CSV UTF-8 BOM con separador ';'."""
        return _descargar("csv", consulta, usuario)

    @router.get("/markdown", response_class=Response)
    def exportar_markdown(
        usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
        consulta: Annotated[ConsultaAnalitica, Depends(extraer_consulta_analitica)],
    ) -> Response:
        """Descarga en memoria el reporte Markdown determinista de 11 secciones para IA."""
        return _descargar("markdown", consulta, usuario)

    return router
