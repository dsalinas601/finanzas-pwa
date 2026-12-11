"""Router REST autenticado de presupuestos por etiqueta y periodo (/api/presupuestos)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from finanzas_pwa.application import FiltroEstadoPresupuesto, GestionarPresupuestos
from finanzas_pwa.domain import Usuario
from finanzas_pwa.presentation.constructores import (
    construir_parametros_response,
    construir_parametros_router,
)
from finanzas_pwa.presentation.esquemas_presupuestos import (
    EstadoPresupuestoResponse,
    PresupuestoRequest,
    RepetirPresupuestoRequest,
)
from finanzas_pwa.presentation.rutas_nucleo import (
    EmitirEventoFn,
    _registrar_evento_si_disponible,
)
from finanzas_pwa.presentation.rutas_recursos import _requerir_usuario_id
from finanzas_pwa.presentation.sesion import obtener_usuario_actual


def crear_router_presupuestos(
    *,
    gestionar_presupuestos: GestionarPresupuestos,
    emitir_evento: EmitirEventoFn | None = None,
) -> APIRouter:
    """Construye el router autenticado de gestión y evaluación de presupuestos."""
    router = APIRouter(
        **construir_parametros_router(prefix="/api/presupuestos", tags=["presupuestos"]),
    )

    @router.get("", response_model=list[EstadoPresupuestoResponse])
    def listar_presupuestos(
        _usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
        estado: FiltroEstadoPresupuesto = FiltroEstadoPresupuesto.VIGENTES,
        etiqueta: str | None = None,
        en_fecha: date | None = None,
    ) -> list[EstadoPresupuestoResponse]:
        """Lista presupuestos con su estado calculado en tiempo real según filtros opcionales."""
        estados = gestionar_presupuestos.consultar_estados(
            estado=estado,
            etiqueta=etiqueta,
            en_fecha=en_fecha,
        )
        nombres_etiquetas = gestionar_presupuestos.obtener_nombres_etiquetas()
        return [
            EstadoPresupuestoResponse.desde_estado(
                item,
                etiqueta_nombre_visible=nombres_etiquetas.get(item.presupuesto.etiqueta),
            )
            for item in estados
        ]

    @router.post("", response_model=EstadoPresupuestoResponse, status_code=201)
    def crear_presupuesto(
        payload: PresupuestoRequest,
        usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> EstadoPresupuestoResponse:
        """Crea un presupuesto por etiqueta/rango y devuelve su estado calculado (201/422)."""
        usuario_id = _requerir_usuario_id(usuario)
        creado = gestionar_presupuestos.crear(payload.a_datos_presupuesto())
        estado = gestionar_presupuestos.calcular_estado(creado)
        _registrar_evento_si_disponible(
            emitir_evento,
            "presupuesto_creado",
            nivel="INFO",
            usuario_id=usuario_id,
            detalles={"presupuesto_id": creado.id, "etiqueta": creado.etiqueta},
        )
        nombres_etiquetas = gestionar_presupuestos.obtener_nombres_etiquetas()
        return EstadoPresupuestoResponse.desde_estado(
            estado,
            etiqueta_nombre_visible=nombres_etiquetas.get(creado.etiqueta),
        )

    @router.put("/{presupuesto_id}", response_model=EstadoPresupuestoResponse)
    def editar_presupuesto(
        presupuesto_id: int,
        payload: PresupuestoRequest,
        usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> EstadoPresupuestoResponse:
        """Edita un presupuesto existente y devuelve su estado recalculado (200/404/422)."""
        usuario_id = _requerir_usuario_id(usuario)
        actualizado = gestionar_presupuestos.editar(
            presupuesto_id,
            payload.a_datos_presupuesto(),
        )
        estado = gestionar_presupuestos.calcular_estado(actualizado)
        _registrar_evento_si_disponible(
            emitir_evento,
            "presupuesto_editado",
            nivel="INFO",
            usuario_id=usuario_id,
            detalles={"presupuesto_id": actualizado.id, "etiqueta": actualizado.etiqueta},
        )
        nombres_etiquetas = gestionar_presupuestos.obtener_nombres_etiquetas()
        return EstadoPresupuestoResponse.desde_estado(
            estado,
            etiqueta_nombre_visible=nombres_etiquetas.get(actualizado.etiqueta),
        )

    @router.delete("/{presupuesto_id}", status_code=204, response_class=Response)
    def eliminar_presupuesto(
        presupuesto_id: int,
        usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> Response:
        """Elimina físicamente un presupuesto sin tocar gastos (204/404)."""
        usuario_id = _requerir_usuario_id(usuario)
        gestionar_presupuestos.eliminar(presupuesto_id)
        _registrar_evento_si_disponible(
            emitir_evento,
            "presupuesto_eliminado",
            nivel="INFO",
            usuario_id=usuario_id,
            detalles={"presupuesto_id": presupuesto_id},
        )
        return Response(**construir_parametros_response(status_code=204))

    @router.post(
        "/{presupuesto_id}/repetir",
        response_model=EstadoPresupuestoResponse,
        status_code=201,
    )
    def repetir_presupuesto(
        presupuesto_id: int,
        usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
        payload: RepetirPresupuestoRequest | None = None,
    ) -> EstadoPresupuestoResponse:
        """Crea un nuevo presupuesto para el siguiente periodo con ajustes opcionales (201/404)."""
        usuario_id = _requerir_usuario_id(usuario)
        ajustes = payload.a_datos_repeticion() if payload is not None else None
        creado = gestionar_presupuestos.repetir_siguiente_periodo(
            presupuesto_id,
            ajustes=ajustes,
        )
        estado = gestionar_presupuestos.calcular_estado(creado)
        _registrar_evento_si_disponible(
            emitir_evento,
            "presupuesto_repetido",
            nivel="INFO",
            usuario_id=usuario_id,
            detalles={
                "presupuesto_origen_id": presupuesto_id,
                "presupuesto_id": creado.id,
                "etiqueta": creado.etiqueta,
            },
        )
        nombres_etiquetas = gestionar_presupuestos.obtener_nombres_etiquetas()
        return EstadoPresupuestoResponse.desde_estado(
            estado,
            etiqueta_nombre_visible=nombres_etiquetas.get(creado.etiqueta),
        )

    return router
