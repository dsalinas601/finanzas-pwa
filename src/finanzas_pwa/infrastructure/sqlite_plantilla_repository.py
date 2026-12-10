"""Adaptador SQLite para PlantillaRepositoryPort con transacciones atómicas."""

import sqlite3
from collections.abc import Sequence
from pathlib import Path

from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    MetodoPago,
    NoEncontradoError,
    PlantillaRapida,
    ValidacionDominioError,
)
from finanzas_pwa.infrastructure.sqlite_db import abrir_conexion, transaccion


def _vincular_etiquetas_plantilla(
    conexion: sqlite3.Connection,
    plantilla_id: int,
    etiquetas: Sequence[str],
) -> tuple[str, ...]:
    """Inserta vínculos en plantilla_etiquetas dentro de la transacción activa."""
    slugs_ordenados = tuple(sorted(etiquetas))
    for slug in slugs_ordenados:
        fila = conexion.execute(
            "SELECT id FROM etiquetas WHERE slug = ?",
            (slug,),
        ).fetchone()
        if fila is None:
            raise NoEncontradoError(
                f"La etiqueta '{slug}' no existe en el catálogo registrado.",
                campo="etiquetas",
            )
        conexion.execute(
            "INSERT INTO plantilla_etiquetas (plantilla_id, etiqueta_id) VALUES (?, ?)",
            (plantilla_id, int(fila["id"])),
        )
    return slugs_ordenados


def _cargar_etiquetas_por_plantilla(
    conexion: sqlite3.Connection,
    plantilla_ids: Sequence[int],
) -> dict[int, tuple[str, ...]]:
    """Carga en lote los slugs de etiquetas asociados a un conjunto de plantillas."""
    if not plantilla_ids:
        return {}
    marcadores = ", ".join("?" for _ in plantilla_ids)
    filas = conexion.execute(
        f"""
        SELECT pe.plantilla_id, e.slug
        FROM plantilla_etiquetas pe
        INNER JOIN etiquetas e ON e.id = pe.etiqueta_id
        WHERE pe.plantilla_id IN ({marcadores})
        ORDER BY e.slug ASC
        """,
        tuple(plantilla_ids),
    ).fetchall()
    agrupadas: dict[int, list[str]] = {}
    for fila in filas:
        agrupadas.setdefault(int(fila["plantilla_id"]), []).append(str(fila["slug"]))
    return {pid: tuple(slugs) for pid, slugs in agrupadas.items()}


def _fila_a_plantilla(fila: sqlite3.Row, etiquetas: tuple[str, ...]) -> PlantillaRapida:
    """Construye la entidad PlantillaRapida a partir de una fila SQLite."""
    return PlantillaRapida(
        id=int(fila["id"]),
        nombre=str(fila["nombre"]),
        monto_sugerido_cop=(
            None if fila["monto_sugerido_cop"] is None else int(fila["monto_sugerido_cop"])
        ),
        categoria=Categoria(str(fila["categoria"])),
        beneficiario=Beneficiario(str(fila["beneficiario"])),
        metodo_pago=MetodoPago(str(fila["metodo_pago"])),
        etiquetas=etiquetas,
        es_hormiga=bool(fila["es_hormiga"]),
        es_fijo=bool(fila["es_fijo"]),
    )


class SqlitePlantillaRepository:
    """Repositorio transaccional de plantillas rápidas compartidas sobre SQLite."""

    def __init__(self, ruta_db: str | Path) -> None:
        self._ruta_db = Path(ruta_db)

    def crear(self, plantilla: PlantillaRapida) -> PlantillaRapida:
        """Crea una plantilla rápida y sus etiquetas en una única transacción atómica."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                cursor = conexion.execute(
                    """
                    INSERT INTO plantillas_rapidas (
                        nombre, monto_sugerido_cop, categoria,
                        beneficiario, metodo_pago, es_hormiga, es_fijo
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        plantilla.nombre,
                        plantilla.monto_sugerido_cop,
                        plantilla.categoria.value,
                        plantilla.beneficiario.value,
                        plantilla.metodo_pago.value,
                        1 if plantilla.es_hormiga else 0,
                        1 if plantilla.es_fijo else 0,
                    ),
                )
                plantilla_id = cursor.lastrowid
                assert plantilla_id is not None
                etiquetas_persistidas = _vincular_etiquetas_plantilla(
                    conexion,
                    int(plantilla_id),
                    plantilla.etiquetas,
                )
            return PlantillaRapida(
                id=int(plantilla_id),
                nombre=plantilla.nombre,
                monto_sugerido_cop=plantilla.monto_sugerido_cop,
                categoria=plantilla.categoria,
                beneficiario=plantilla.beneficiario,
                metodo_pago=plantilla.metodo_pago,
                etiquetas=etiquetas_persistidas,
                es_hormiga=plantilla.es_hormiga,
                es_fijo=plantilla.es_fijo,
            )
        finally:
            conexion.close()

    def obtener_por_id(self, plantilla_id: int) -> PlantillaRapida | None:
        """Recupera una plantilla rápida por su identificador o None si no existe."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            fila = conexion.execute(
                """
                SELECT id, nombre, monto_sugerido_cop, categoria,
                       beneficiario, metodo_pago, es_hormiga, es_fijo
                FROM plantillas_rapidas
                WHERE id = ?
                """,
                (plantilla_id,),
            ).fetchone()
            if fila is None:
                return None
            etiquetas = _cargar_etiquetas_por_plantilla(conexion, (plantilla_id,)).get(
                plantilla_id, ()
            )
            return _fila_a_plantilla(fila, etiquetas)
        finally:
            conexion.close()

    def listar(self) -> tuple[PlantillaRapida, ...]:
        """Lista todas las plantillas rápidas ordenadas por nombre e id."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            filas = conexion.execute(
                """
                SELECT id, nombre, monto_sugerido_cop, categoria,
                       beneficiario, metodo_pago, es_hormiga, es_fijo
                FROM plantillas_rapidas
                ORDER BY nombre ASC, id ASC
                """
            ).fetchall()
            plantilla_ids = [int(fila["id"]) for fila in filas]
            mapa_etiquetas = _cargar_etiquetas_por_plantilla(conexion, plantilla_ids)
            return tuple(
                _fila_a_plantilla(fila, mapa_etiquetas.get(int(fila["id"]), ())) for fila in filas
            )
        finally:
            conexion.close()

    def actualizar(self, plantilla: PlantillaRapida) -> PlantillaRapida:
        """Actualiza una plantilla rápida y sus etiquetas en una única transacción atómica."""
        if plantilla.id is None:
            raise ValidacionDominioError(
                "La plantilla rápida a actualizar debe incluir su identificador.",
                campo="id",
            )
        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                cursor = conexion.execute(
                    """
                    UPDATE plantillas_rapidas
                    SET nombre = ?, monto_sugerido_cop = ?, categoria = ?,
                        beneficiario = ?, metodo_pago = ?, es_hormiga = ?, es_fijo = ?
                    WHERE id = ?
                    """,
                    (
                        plantilla.nombre,
                        plantilla.monto_sugerido_cop,
                        plantilla.categoria.value,
                        plantilla.beneficiario.value,
                        plantilla.metodo_pago.value,
                        1 if plantilla.es_hormiga else 0,
                        1 if plantilla.es_fijo else 0,
                        plantilla.id,
                    ),
                )
                if cursor.rowcount == 0:
                    raise NoEncontradoError(
                        f"La plantilla rápida con id {plantilla.id} no existe.",
                        campo="id",
                    )
                conexion.execute(
                    "DELETE FROM plantilla_etiquetas WHERE plantilla_id = ?",
                    (plantilla.id,),
                )
                etiquetas_persistidas = _vincular_etiquetas_plantilla(
                    conexion,
                    plantilla.id,
                    plantilla.etiquetas,
                )
            return PlantillaRapida(
                id=plantilla.id,
                nombre=plantilla.nombre,
                monto_sugerido_cop=plantilla.monto_sugerido_cop,
                categoria=plantilla.categoria,
                beneficiario=plantilla.beneficiario,
                metodo_pago=plantilla.metodo_pago,
                etiquetas=etiquetas_persistidas,
                es_hormiga=plantilla.es_hormiga,
                es_fijo=plantilla.es_fijo,
            )
        finally:
            conexion.close()

    def eliminar(self, plantilla_id: int) -> None:
        """Elimina físicamente una plantilla rápida borrando en cascada sus etiquetas."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                cursor = conexion.execute(
                    "DELETE FROM plantillas_rapidas WHERE id = ?",
                    (plantilla_id,),
                )
                if cursor.rowcount == 0:
                    raise NoEncontradoError(
                        f"La plantilla rápida con id {plantilla_id} no existe.",
                        campo="id",
                    )
        finally:
            conexion.close()
