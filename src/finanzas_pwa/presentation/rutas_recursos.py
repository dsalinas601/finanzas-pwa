"""Routers REST autenticados: /api/catalogos, /api/gastos, /api/etiquetas y /api/plantillas."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from finanzas_pwa.application import (
    FiltroGastos,
    GestionarEtiquetas,
    GestionarPlantillas,
    RegistrarGasto,
)
from finanzas_pwa.domain import (
    AutenticacionError,
    Beneficiario,
    Categoria,
    Gasto,
    MetodoPago,
    Pagador,
    Usuario,
)
from finanzas_pwa.presentation.constructores import (
    construir_parametros_response,
    construir_parametros_router,
)
from finanzas_pwa.presentation.esquemas_recursos import (
    CatalogosResponse,
    EtiquetaActualizarRequest,
    EtiquetaCrearRequest,
    EtiquetaResponse,
    GastoRequest,
    GastoResponse,
    PlantillaRequest,
    PlantillaResponse,
)
from finanzas_pwa.presentation.rutas_nucleo import (
    EmitirEventoFn,
    _registrar_evento_si_disponible,
)
from finanzas_pwa.presentation.sesion import obtener_usuario_actual


def _requerir_usuario_id(usuario: Usuario) -> int:
    """Extrae el identificador numérico del usuario autenticado o lanza AutenticacionError."""
    if usuario.id is None:
        raise AutenticacionError("La sesión actual no contiene un identificador de usuario válido.")
    return usuario.id


def _resolver_nombre_autor(
    gasto: Gasto,
    nombres_usuarios: dict[int, str],
    usuario_actual: Usuario | None = None,
) -> str | None:
    """Resuelve nombre_visible del creador del gasto o None si no se encuentra."""
    if gasto.creado_por_id is None:
        return None
    if gasto.creado_por_id in nombres_usuarios:
        return nombres_usuarios[gasto.creado_por_id]
    if usuario_actual is not None and usuario_actual.id == gasto.creado_por_id:
        return usuario_actual.nombre_visible
    return None


def crear_router_catalogos(*, registrar_gasto: RegistrarGasto) -> APIRouter:
    """Construye el router autenticado de catálogos cerrados y defaults (GET /api/catalogos)."""
    router = APIRouter(
        **construir_parametros_router(prefix="/api/catalogos", tags=["catalogos"]),
    )

    @router.get("", response_model=CatalogosResponse)
    def obtener_catalogos(
        usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> CatalogosResponse:
        """Retorna los 4 catálogos cerrados exactos y defaults del usuario autenticado."""
        usuario_id = _requerir_usuario_id(usuario)
        defaults = registrar_gasto.obtener_defaults_formulario(usuario_id)
        return CatalogosResponse.construir(defaults)

    return router


def crear_router_gastos(
    *,
    registrar_gasto: RegistrarGasto,
    emitir_evento: EmitirEventoFn | None = None,
) -> APIRouter:
    """Construye el router autenticado de CRUD compartido de gastos (/api/gastos)."""
    router = APIRouter(
        **construir_parametros_router(prefix="/api/gastos", tags=["gastos"]),
    )

    @router.post("", response_model=GastoResponse, status_code=201)
    def crear_gasto(
        payload: GastoRequest,
        usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> GastoResponse:
        """Registra un gasto compartido con trazabilidad de autoría y evento JSON gasto_creado."""
        usuario_id = _requerir_usuario_id(usuario)
        creado = registrar_gasto.crear(payload.a_datos_gasto(), usuario_id=usuario_id)
        _registrar_evento_si_disponible(
            emitir_evento,
            "gasto_creado",
            nivel="INFO",
            usuario_id=usuario_id,
            gasto_id=creado.id,
        )
        nombres = registrar_gasto.obtener_nombres_usuarios()
        return GastoResponse.desde_entidad(
            creado,
            creado_por_nombre=_resolver_nombre_autor(creado, nombres, usuario),
        )

    @router.get("", response_model=list[GastoResponse])
    def listar_gastos(
        _usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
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
    ) -> list[GastoResponse]:
        """Lista todos los gastos compartidos aplicando filtros combinables opcionales."""
        filtro = FiltroGastos(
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
        gastos = registrar_gasto.listar(filtro, mes=mes)
        nombres = registrar_gasto.obtener_nombres_usuarios()
        return [
            GastoResponse.desde_entidad(
                gasto,
                creado_por_nombre=_resolver_nombre_autor(gasto, nombres),
            )
            for gasto in gastos
        ]

    @router.get("/{gasto_id}", response_model=GastoResponse)
    def obtener_gasto(
        gasto_id: int,
        _usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> GastoResponse:
        """Consulta un gasto compartido por identificador (200/404)."""
        gasto = registrar_gasto.obtener(gasto_id)
        nombres = registrar_gasto.obtener_nombres_usuarios()
        return GastoResponse.desde_entidad(
            gasto,
            creado_por_nombre=_resolver_nombre_autor(gasto, nombres),
        )

    @router.put("/{gasto_id}", response_model=GastoResponse)
    def editar_gasto(
        gasto_id: int,
        payload: GastoRequest,
        usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> GastoResponse:
        """Edita un gasto preservando creado_por_id y registrando evento JSON gasto_editado."""
        usuario_id = _requerir_usuario_id(usuario)
        actualizado = registrar_gasto.editar(
            gasto_id,
            payload.a_datos_gasto(),
            usuario_id=usuario_id,
        )
        _registrar_evento_si_disponible(
            emitir_evento,
            "gasto_editado",
            nivel="INFO",
            usuario_id=usuario_id,
            gasto_id=actualizado.id,
        )
        nombres = registrar_gasto.obtener_nombres_usuarios()
        return GastoResponse.desde_entidad(
            actualizado,
            creado_por_nombre=_resolver_nombre_autor(actualizado, nombres),
        )

    @router.delete("/{gasto_id}", status_code=204, response_class=Response)
    def eliminar_gasto(
        gasto_id: int,
        usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> Response:
        """Elimina físicamente un gasto con cascada en gasto_etiquetas y emite gasto_eliminado."""
        usuario_id = _requerir_usuario_id(usuario)
        registrar_gasto.eliminar(gasto_id)
        _registrar_evento_si_disponible(
            emitir_evento,
            "gasto_eliminado",
            nivel="INFO",
            usuario_id=usuario_id,
            gasto_id=gasto_id,
        )
        return Response(**construir_parametros_response(status_code=204))

    return router


def crear_router_etiquetas(*, gestionar_etiquetas: GestionarEtiquetas) -> APIRouter:
    """Construye el router autenticado de gestión compartida de etiquetas (/api/etiquetas)."""
    router = APIRouter(
        **construir_parametros_router(prefix="/api/etiquetas", tags=["etiquetas"]),
    )

    @router.get("", response_model=list[EtiquetaResponse])
    def listar_etiquetas(
        _usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> list[EtiquetaResponse]:
        """Lista todas las etiquetas registradas incluyendo la semilla inicial (@supuesto §8.1)."""
        return [EtiquetaResponse.desde_entidad(item) for item in gestionar_etiquetas.listar()]

    @router.post("", response_model=EtiquetaResponse, status_code=201)
    def crear_o_reutilizar_etiqueta(
        payload: EtiquetaCrearRequest,
        _usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> EtiquetaResponse:
        """Crea una etiqueta nueva o reutiliza la existente si el slug normalizado ya existe."""
        etiqueta = gestionar_etiquetas.obtener_o_crear(
            payload.nombre_visible,
            color=payload.color,
        )
        return EtiquetaResponse.desde_entidad(etiqueta)

    @router.put("/{etiqueta_id}", response_model=EtiquetaResponse)
    def actualizar_etiqueta(
        etiqueta_id: int,
        payload: EtiquetaActualizarRequest,
        _usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> EtiquetaResponse:
        """Renombra o cambia el color de una etiqueta (200/404/409/422)."""
        actualizada = gestionar_etiquetas.actualizar(
            etiqueta_id,
            nombre_visible=payload.nombre_visible,
            color=payload.color,
        )
        return EtiquetaResponse.desde_entidad(actualizada)

    @router.delete("/{etiqueta_id}", status_code=204, response_class=Response)
    def eliminar_etiqueta(
        etiqueta_id: int,
        _usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> Response:
        """Elimina una etiqueta libre (204) o responde 409 si está en uso por gastos/plantillas."""
        gestionar_etiquetas.eliminar(etiqueta_id)
        return Response(**construir_parametros_response(status_code=204))

    return router


def crear_router_plantillas(*, gestionar_plantillas: GestionarPlantillas) -> APIRouter:
    """Construye el router autenticado de CRUD compartido de plantillas (/api/plantillas)."""
    router = APIRouter(
        **construir_parametros_router(prefix="/api/plantillas", tags=["plantillas"]),
    )

    @router.get("", response_model=list[PlantillaResponse])
    def listar_plantillas(
        _usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> list[PlantillaResponse]:
        """Lista todas las plantillas rápidas compartidas del hogar."""
        return [PlantillaResponse.desde_entidad(item) for item in gestionar_plantillas.listar()]

    @router.post("", response_model=PlantillaResponse, status_code=201)
    def crear_plantilla(
        payload: PlantillaRequest,
        _usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> PlantillaResponse:
        """Crea una plantilla rápida compartida validando dominio y slugs (201/422)."""
        creada = gestionar_plantillas.crear(payload.a_datos_plantilla())
        return PlantillaResponse.desde_entidad(creada)

    @router.put("/{plantilla_id}", response_model=PlantillaResponse)
    def actualizar_plantilla(
        plantilla_id: int,
        payload: PlantillaRequest,
        _usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> PlantillaResponse:
        """Actualiza una plantilla rápida compartida existente (200/404/422)."""
        actualizada = gestionar_plantillas.actualizar(plantilla_id, payload.a_datos_plantilla())
        return PlantillaResponse.desde_entidad(actualizada)

    @router.delete("/{plantilla_id}", status_code=204, response_class=Response)
    def eliminar_plantilla(
        plantilla_id: int,
        _usuario: Annotated[Usuario, Depends(obtener_usuario_actual)],
    ) -> Response:
        """Elimina físicamente una plantilla rápida existente (204/404)."""
        gestionar_plantillas.eliminar(plantilla_id)
        return Response(**construir_parametros_response(status_code=204))

    return router
