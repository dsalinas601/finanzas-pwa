"""Adaptador SQLite para EtiquetaRepositoryPort."""

import sqlite3
from pathlib import Path

from finanzas_pwa.domain import (
    ConflictoError,
    Etiqueta,
    NoEncontradoError,
    ValidacionDominioError,
    normalizar_slug,
)
from finanzas_pwa.infrastructure.sqlite_db import abrir_conexion, transaccion


def _fila_a_etiqueta(fila: sqlite3.Row) -> Etiqueta:
    """Construye la entidad Etiqueta a partir de una fila SQLite."""
    return Etiqueta(
        id=int(fila["id"]),
        slug=str(fila["slug"]),
        nombre_visible=str(fila["nombre_visible"]),
        color=str(fila["color"]),
    )


class SqliteEtiquetaRepository:
    """Repositorio transaccional de etiquetas normalizadas sobre SQLite."""

    def __init__(self, ruta_db: str | Path) -> None:
        self._ruta_db = Path(ruta_db)

    def crear(self, etiqueta: Etiqueta) -> Etiqueta:
        """Crea una etiqueta o lanza ConflictoError si el slug ya existe."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                try:
                    cursor = conexion.execute(
                        """
                        INSERT INTO etiquetas (slug, nombre_visible, color)
                        VALUES (?, ?, ?)
                        """,
                        (etiqueta.slug, etiqueta.nombre_visible, etiqueta.color),
                    )
                except sqlite3.IntegrityError as err:
                    raise ConflictoError(
                        f"Ya existe una etiqueta con el slug '{etiqueta.slug}'.",
                        campo="slug",
                    ) from err
                etiqueta_id = cursor.lastrowid
                assert etiqueta_id is not None
            return Etiqueta(
                id=int(etiqueta_id),
                slug=etiqueta.slug,
                nombre_visible=etiqueta.nombre_visible,
                color=etiqueta.color,
            )
        finally:
            conexion.close()

    def obtener_por_id(self, etiqueta_id: int) -> Etiqueta | None:
        """Recupera una etiqueta por su identificador o None si no existe."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            fila = conexion.execute(
                """
                SELECT id, slug, nombre_visible, color
                FROM etiquetas
                WHERE id = ?
                """,
                (etiqueta_id,),
            ).fetchone()
            return None if fila is None else _fila_a_etiqueta(fila)
        finally:
            conexion.close()

    def obtener_por_slug(self, slug: str) -> Etiqueta | None:
        """Recupera una etiqueta por su slug normalizado o None si no existe."""
        slug_limpio = normalizar_slug(slug, campo="slug")
        conexion = abrir_conexion(self._ruta_db)
        try:
            fila = conexion.execute(
                """
                SELECT id, slug, nombre_visible, color
                FROM etiquetas
                WHERE slug = ?
                """,
                (slug_limpio,),
            ).fetchone()
            return None if fila is None else _fila_a_etiqueta(fila)
        finally:
            conexion.close()

    def obtener_o_crear(self, etiqueta: Etiqueta) -> Etiqueta:
        """Resuelve idempotentemente una etiqueta por slug o la inserta si no existe."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                fila = conexion.execute(
                    """
                    SELECT id, slug, nombre_visible, color
                    FROM etiquetas
                    WHERE slug = ?
                    """,
                    (etiqueta.slug,),
                ).fetchone()
                if fila is not None:
                    return _fila_a_etiqueta(fila)
                cursor = conexion.execute(
                    """
                    INSERT INTO etiquetas (slug, nombre_visible, color)
                    VALUES (?, ?, ?)
                    """,
                    (etiqueta.slug, etiqueta.nombre_visible, etiqueta.color),
                )
                etiqueta_id = cursor.lastrowid
                assert etiqueta_id is not None
            return Etiqueta(
                id=int(etiqueta_id),
                slug=etiqueta.slug,
                nombre_visible=etiqueta.nombre_visible,
                color=etiqueta.color,
            )
        finally:
            conexion.close()

    def listar(self) -> tuple[Etiqueta, ...]:
        """Lista todas las etiquetas ordenadas alfabéticamente por slug."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            filas = conexion.execute(
                """
                SELECT id, slug, nombre_visible, color
                FROM etiquetas
                ORDER BY slug ASC
                """
            ).fetchall()
            return tuple(_fila_a_etiqueta(fila) for fila in filas)
        finally:
            conexion.close()

    def actualizar(self, etiqueta: Etiqueta) -> Etiqueta:
        """Actualiza slug, nombre visible y color; lanza ConflictoError ante colisión de slug."""
        if etiqueta.id is None:
            raise ValidacionDominioError(
                "La etiqueta a actualizar debe incluir su identificador.",
                campo="id",
            )
        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                try:
                    cursor = conexion.execute(
                        """
                        UPDATE etiquetas
                        SET slug = ?, nombre_visible = ?, color = ?
                        WHERE id = ?
                        """,
                        (etiqueta.slug, etiqueta.nombre_visible, etiqueta.color, etiqueta.id),
                    )
                except sqlite3.IntegrityError as err:
                    raise ConflictoError(
                        f"Ya existe otra etiqueta con el slug '{etiqueta.slug}'.",
                        campo="slug",
                    ) from err
                if cursor.rowcount == 0:
                    raise NoEncontradoError(
                        f"La etiqueta con id {etiqueta.id} no existe.",
                        campo="id",
                    )
            return etiqueta
        finally:
            conexion.close()

    def eliminar(self, etiqueta_id: int) -> None:
        """Elimina una etiqueta si está libre; lanza ConflictoError si está en uso."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                try:
                    cursor = conexion.execute(
                        "DELETE FROM etiquetas WHERE id = ?",
                        (etiqueta_id,),
                    )
                except sqlite3.IntegrityError as err:
                    raise ConflictoError(
                        "No se puede eliminar la etiqueta porque está en uso por gastos, "
                        "plantillas rápidas o presupuestos.",
                        campo="etiqueta",
                    ) from err
                if cursor.rowcount == 0:
                    raise NoEncontradoError(
                        f"La etiqueta con id {etiqueta_id} no existe.",
                        campo="id",
                    )
        finally:
            conexion.close()
