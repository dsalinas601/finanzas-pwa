"""Caso de uso GestionarEtiquetas: gestión compartida sin duplicados ni borrado en uso."""

from finanzas_pwa.application.puertos import EtiquetaRepositoryPort
from finanzas_pwa.domain import (
    ConflictoError,
    Etiqueta,
    NoEncontradoError,
    ValidacionDominioError,
    normalizar_slug,
    validar_id_positivo,
)


class GestionarEtiquetas:
    """Orquesta listado, creación idempotente, renombrado/color y eliminación de etiquetas."""

    def __init__(self, etiqueta_repo: EtiquetaRepositoryPort) -> None:
        self._etiqueta_repo = etiqueta_repo

    def listar(self) -> tuple[Etiqueta, ...]:
        """Lista todas las etiquetas registradas ordenadas determinísticamente."""
        return self._etiqueta_repo.listar()

    def obtener(self, etiqueta_id: int) -> Etiqueta:
        """Recupera una etiqueta por identificador o lanza NoEncontradoError."""
        id_valido = validar_id_positivo(etiqueta_id, campo="id")
        etiqueta = self._etiqueta_repo.obtener_por_id(id_valido)
        if etiqueta is None:
            raise NoEncontradoError(f"La etiqueta con id {id_valido} no existe.", campo="id")
        return etiqueta

    def obtener_o_crear(
        self,
        nombre_visible: str,
        *,
        color: str | None = None,
    ) -> Etiqueta:
        """Normaliza la etiqueta y la reutiliza si su slug existe, o la crea con color de paleta."""
        etiqueta = Etiqueta.crear(nombre_visible, color=color)
        return self._etiqueta_repo.obtener_o_crear(etiqueta)

    def actualizar(
        self,
        etiqueta_id: int,
        *,
        nombre_visible: str | None = None,
        color: str | None = None,
    ) -> Etiqueta:
        """Renombra y/o cambia el color de una etiqueta validando existencia y colisión de slug."""
        id_valido = validar_id_positivo(etiqueta_id, campo="id")
        if nombre_visible is None and color is None:
            raise ValidacionDominioError(
                "Debe indicar al menos 'nombre_visible' o 'color' para actualizar la etiqueta.",
                campo="nombre_visible",
            )

        existente = self._etiqueta_repo.obtener_por_id(id_valido)
        if existente is None:
            raise NoEncontradoError(f"La etiqueta con id {id_valido} no existe.", campo="id")

        nuevo_nombre = existente.nombre_visible if nombre_visible is None else nombre_visible
        nuevo_slug = (
            existente.slug
            if nombre_visible is None
            else normalizar_slug(nombre_visible, campo="slug")
        )
        nuevo_color = existente.color if color is None else color

        actualizada = Etiqueta(
            id=id_valido,
            slug=nuevo_slug,
            nombre_visible=nuevo_nombre,
            color=nuevo_color,
        )
        colision = self._etiqueta_repo.obtener_por_slug(actualizada.slug)
        if colision is not None and colision.id != id_valido:
            raise ConflictoError(
                f"Ya existe otra etiqueta con el slug '{actualizada.slug}'.",
                campo="slug",
            )

        return self._etiqueta_repo.actualizar(actualizada)

    def eliminar(self, etiqueta_id: int) -> None:
        """Elimina una etiqueta libre; lanza NoEncontradoError o ConflictoError si está en uso."""
        id_valido = validar_id_positivo(etiqueta_id, campo="id")
        existente = self._etiqueta_repo.obtener_por_id(id_valido)
        if existente is None:
            raise NoEncontradoError(f"La etiqueta con id {id_valido} no existe.", campo="id")
        self._etiqueta_repo.eliminar(id_valido)
