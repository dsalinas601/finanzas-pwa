"""Caso de uso GestionarPlantillas: CRUD compartido de plantillas rápidas."""

from collections.abc import Sequence
from dataclasses import dataclass

from finanzas_pwa.application.filtros import resolver_etiquetas_idempotente
from finanzas_pwa.application.puertos import EtiquetaRepositoryPort, PlantillaRepositoryPort
from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    MetodoPago,
    NoEncontradoError,
    PlantillaRapida,
    validar_id_positivo,
)


@dataclass(frozen=True)
class DatosPlantilla:
    """Datos de entrada para crear o actualizar una plantilla rápida compartida."""

    nombre: str
    monto_sugerido_cop: int | None
    categoria: Categoria
    beneficiario: Beneficiario
    metodo_pago: MetodoPago
    etiquetas: Sequence[str] = ()
    es_hormiga: bool = False
    es_fijo: bool = False


class GestionarPlantillas:
    """Orquesta el CRUD completo compartido de plantillas rápidas validando dominio y slugs."""

    def __init__(
        self,
        plantilla_repo: PlantillaRepositoryPort,
        etiqueta_repo: EtiquetaRepositoryPort,
    ) -> None:
        self._plantilla_repo = plantilla_repo
        self._etiqueta_repo = etiqueta_repo

    def listar(self) -> tuple[PlantillaRapida, ...]:
        """Lista todas las plantillas rápidas compartidas."""
        return self._plantilla_repo.listar()

    def obtener(self, plantilla_id: int) -> PlantillaRapida:
        """Recupera una plantilla rápida por identificador o lanza NoEncontradoError."""
        id_valido = validar_id_positivo(plantilla_id, campo="id")
        plantilla = self._plantilla_repo.obtener_por_id(id_valido)
        if plantilla is None:
            raise NoEncontradoError(
                f"La plantilla rápida con id {id_valido} no existe.",
                campo="id",
            )
        return plantilla

    def crear(self, datos: DatosPlantilla) -> PlantillaRapida:
        """Valida invariantes de dominio, resuelve etiquetas por slug y crea la plantilla."""
        plantilla_validada = PlantillaRapida(
            nombre=datos.nombre,
            monto_sugerido_cop=datos.monto_sugerido_cop,
            categoria=datos.categoria,
            beneficiario=datos.beneficiario,
            metodo_pago=datos.metodo_pago,
            etiquetas=tuple(datos.etiquetas),
            es_hormiga=datos.es_hormiga,
            es_fijo=datos.es_fijo,
        )
        resolver_etiquetas_idempotente(
            datos.etiquetas,
            plantilla_validada.etiquetas,
            self._etiqueta_repo,
        )
        return self._plantilla_repo.crear(plantilla_validada)

    def actualizar(self, plantilla_id: int, datos: DatosPlantilla) -> PlantillaRapida:
        """Actualiza una plantilla rápida existente validando dominio y resolviendo etiquetas."""
        id_valido = validar_id_positivo(plantilla_id, campo="id")
        existente = self._plantilla_repo.obtener_por_id(id_valido)
        if existente is None:
            raise NoEncontradoError(
                f"La plantilla rápida con id {id_valido} no existe.",
                campo="id",
            )

        plantilla_actualizada = PlantillaRapida(
            id=id_valido,
            nombre=datos.nombre,
            monto_sugerido_cop=datos.monto_sugerido_cop,
            categoria=datos.categoria,
            beneficiario=datos.beneficiario,
            metodo_pago=datos.metodo_pago,
            etiquetas=tuple(datos.etiquetas),
            es_hormiga=datos.es_hormiga,
            es_fijo=datos.es_fijo,
        )
        resolver_etiquetas_idempotente(
            datos.etiquetas,
            plantilla_actualizada.etiquetas,
            self._etiqueta_repo,
        )
        return self._plantilla_repo.actualizar(plantilla_actualizada)

    def eliminar(self, plantilla_id: int) -> None:
        """Elimina físicamente una plantilla rápida existente o lanza NoEncontradoError."""
        id_valido = validar_id_positivo(plantilla_id, campo="id")
        existente = self._plantilla_repo.obtener_por_id(id_valido)
        if existente is None:
            raise NoEncontradoError(
                f"La plantilla rápida con id {id_valido} no existe.",
                campo="id",
            )
        self._plantilla_repo.eliminar(id_valido)
