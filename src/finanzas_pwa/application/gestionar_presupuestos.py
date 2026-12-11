"""Caso de uso GestionarPresupuestos: CRUD, consulta de estados y repetición de periodo."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from finanzas_pwa.application.filtros import (
    RelojUtc,
    obtener_ahora_utc,
    resolver_etiquetas_idempotente,
)
from finanzas_pwa.application.puertos import (
    EtiquetaRepositoryPort,
    FiltroGastos,
    GastoRepositoryPort,
    PresupuestoRepositoryPort,
)
from finanzas_pwa.domain import (
    EstadoPresupuesto,
    FasePresupuesto,
    NoEncontradoError,
    Presupuesto,
    calcular_estado_presupuesto,
    calcular_siguiente_periodo,
    fecha_actual_bogota,
    normalizar_slug,
    validar_catalogo,
    validar_fecha_pura,
    validar_id_positivo,
)


class FiltroEstadoPresupuesto(StrEnum):
    """Filtro de visibilidad por fase al consultar presupuestos."""

    VIGENTES = "vigentes"
    TODOS = "todos"


@dataclass(frozen=True)
class DatosPresupuesto:
    """Datos de entrada para crear o editar un presupuesto en la capa de aplicación."""

    nombre: str
    etiqueta: str
    monto_cop: int
    desde: date
    hasta: date


@dataclass(frozen=True)
class DatosRepeticionPresupuesto:
    """Sobrescrituras opcionales al repetir un presupuesto para el siguiente periodo."""

    nombre: str | None = None
    monto_cop: int | None = None
    desde: date | None = None
    hasta: date | None = None


def _clave_orden_estado(item: EstadoPresupuesto) -> tuple[int, int, int, int]:
    """Orden determinista: en_curso (hasta ASC), programado (desde ASC), cerrado (hasta DESC)."""
    presupuesto = item.presupuesto
    pid = presupuesto.id or 0
    if item.fase is FasePresupuesto.EN_CURSO:
        return (0, presupuesto.hasta.toordinal(), presupuesto.desde.toordinal(), pid)
    if item.fase is FasePresupuesto.PROGRAMADO:
        return (1, presupuesto.desde.toordinal(), presupuesto.hasta.toordinal(), pid)
    return (2, -presupuesto.hasta.toordinal(), -presupuesto.desde.toordinal(), -pid)


class GestionarPresupuestos:
    """Orquesta CRUD, evaluación en tiempo real y repetición de presupuestos por etiqueta."""

    def __init__(
        self,
        presupuesto_repo: PresupuestoRepositoryPort,
        gasto_repo: GastoRepositoryPort,
        etiqueta_repo: EtiquetaRepositoryPort,
        *,
        reloj_utc: RelojUtc | None = None,
    ) -> None:
        self._presupuesto_repo = presupuesto_repo
        self._gasto_repo = gasto_repo
        self._etiqueta_repo = etiqueta_repo
        self._reloj_utc = reloj_utc

    def obtener(self, presupuesto_id: int) -> Presupuesto:
        """Recupera un presupuesto por identificador o lanza NoEncontradoError."""
        id_valido = validar_id_positivo(presupuesto_id, campo="id")
        presupuesto = self._presupuesto_repo.obtener_por_id(id_valido)
        if presupuesto is None:
            raise NoEncontradoError(
                f"El presupuesto con id {id_valido} no existe.",
                campo="id",
            )
        return presupuesto

    def calcular_estado(self, presupuesto: Presupuesto) -> EstadoPresupuesto:
        """Evalúa el estado en tiempo real de un presupuesto usando la fecha de America/Bogota."""
        hoy_bogota = fecha_actual_bogota(obtener_ahora_utc(self._reloj_utc))
        gastos = self._gasto_repo.listar(
            FiltroGastos(
                desde=presupuesto.desde,
                hasta=presupuesto.hasta,
                etiqueta=presupuesto.etiqueta,
            )
        )
        return calcular_estado_presupuesto(presupuesto, gastos, fecha_referencia=hoy_bogota)

    def obtener_estado(self, presupuesto_id: int) -> EstadoPresupuesto:
        """Recupera un presupuesto por id y calcula su EstadoPresupuesto en tiempo real."""
        presupuesto = self.obtener(presupuesto_id)
        return self.calcular_estado(presupuesto)

    def crear(self, datos: DatosPresupuesto) -> Presupuesto:
        """Valida dominio, resuelve idempotentemente la etiqueta y persiste el presupuesto."""
        ahora_utc = obtener_ahora_utc(self._reloj_utc)
        presupuesto_validado = Presupuesto(
            nombre=datos.nombre,
            etiqueta=datos.etiqueta,
            monto_cop=datos.monto_cop,
            desde=datos.desde,
            hasta=datos.hasta,
            created_at=ahora_utc,
            updated_at=ahora_utc,
        )
        resolver_etiquetas_idempotente(
            (datos.etiqueta,),
            (presupuesto_validado.etiqueta,),
            self._etiqueta_repo,
        )
        return self._presupuesto_repo.crear(presupuesto_validado)

    def editar(self, presupuesto_id: int, datos: DatosPresupuesto) -> Presupuesto:
        """Actualiza un presupuesto existente preservando created_at y resolviendo etiqueta."""
        id_valido = validar_id_positivo(presupuesto_id, campo="id")
        existente = self._presupuesto_repo.obtener_por_id(id_valido)
        if existente is None:
            raise NoEncontradoError(
                f"El presupuesto con id {id_valido} no existe.",
                campo="id",
            )

        ahora_utc = obtener_ahora_utc(self._reloj_utc)
        presupuesto_actualizado = Presupuesto(
            id=id_valido,
            nombre=datos.nombre,
            etiqueta=datos.etiqueta,
            monto_cop=datos.monto_cop,
            desde=datos.desde,
            hasta=datos.hasta,
            created_at=existente.created_at,
            updated_at=ahora_utc,
        )
        resolver_etiquetas_idempotente(
            (datos.etiqueta,),
            (presupuesto_actualizado.etiqueta,),
            self._etiqueta_repo,
        )
        return self._presupuesto_repo.actualizar(presupuesto_actualizado)

    def eliminar(self, presupuesto_id: int) -> None:
        """Elimina físicamente un presupuesto sin tocar gastos; lanza NoEncontradoError si falta."""
        id_valido = validar_id_positivo(presupuesto_id, campo="id")
        existente = self._presupuesto_repo.obtener_por_id(id_valido)
        if existente is None:
            raise NoEncontradoError(
                f"El presupuesto con id {id_valido} no existe.",
                campo="id",
            )
        self._presupuesto_repo.eliminar(id_valido)

    def consultar_estados(
        self,
        *,
        estado: FiltroEstadoPresupuesto | str = FiltroEstadoPresupuesto.VIGENTES,
        etiqueta: str | None = None,
        en_fecha: date | None = None,
    ) -> tuple[EstadoPresupuesto, ...]:
        """Consulta presupuestos, calcula su estado en dominio, filtra vigentes y ordena."""
        filtro_estado = validar_catalogo(estado, FiltroEstadoPresupuesto, campo="estado")
        etiqueta_slug = (
            normalizar_slug(etiqueta, campo="etiqueta") if etiqueta is not None else None
        )
        fecha_filtro = (
            validar_fecha_pura(en_fecha, campo="en_fecha") if en_fecha is not None else None
        )

        hoy_bogota = fecha_actual_bogota(obtener_ahora_utc(self._reloj_utc))
        presupuestos = self._presupuesto_repo.listar(
            etiqueta=etiqueta_slug,
            solapa_desde=fecha_filtro,
            solapa_hasta=fecha_filtro,
        )

        estados: list[EstadoPresupuesto] = []
        for presupuesto in presupuestos:
            gastos = self._gasto_repo.listar(
                FiltroGastos(
                    desde=presupuesto.desde,
                    hasta=presupuesto.hasta,
                    etiqueta=presupuesto.etiqueta,
                )
            )
            estado_calculado = calcular_estado_presupuesto(
                presupuesto,
                gastos,
                fecha_referencia=hoy_bogota,
            )
            if filtro_estado is FiltroEstadoPresupuesto.VIGENTES and (
                estado_calculado.fase is FasePresupuesto.CERRADO
            ):
                continue
            estados.append(estado_calculado)

        estados.sort(key=_clave_orden_estado)
        return tuple(estados)

    def repetir_siguiente_periodo(
        self,
        presupuesto_id: int,
        ajustes: DatosRepeticionPresupuesto | None = None,
    ) -> Presupuesto:
        """Crea un nuevo presupuesto para el siguiente periodo con sobrescrituras opcionales."""
        origen = self.obtener(presupuesto_id)
        sugerido_desde, sugerido_hasta = calcular_siguiente_periodo(origen.desde, origen.hasta)

        nombre = origen.nombre if ajustes is None or ajustes.nombre is None else ajustes.nombre
        monto_cop = (
            origen.monto_cop if ajustes is None or ajustes.monto_cop is None else ajustes.monto_cop
        )
        desde = sugerido_desde if ajustes is None or ajustes.desde is None else ajustes.desde
        hasta = sugerido_hasta if ajustes is None or ajustes.hasta is None else ajustes.hasta

        return self.crear(
            DatosPresupuesto(
                nombre=nombre,
                etiqueta=origen.etiqueta,
                monto_cop=monto_cop,
                desde=desde,
                hasta=hasta,
            )
        )

    def obtener_nombres_etiquetas(self) -> dict[str, str]:
        """Retorna un mapa slug -> nombre_visible para proyectar etiquetas en presentación."""
        return {etiqueta.slug: etiqueta.nombre_visible for etiqueta in self._etiqueta_repo.listar()}
