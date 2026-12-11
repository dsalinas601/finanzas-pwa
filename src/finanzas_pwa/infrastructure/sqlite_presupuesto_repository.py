"""Adaptador SQLite para PresupuestoRepositoryPort sin agregaciones ni saldos almacenados."""

import sqlite3
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

from finanzas_pwa.domain import (
    NoEncontradoError,
    Presupuesto,
    ValidacionDominioError,
    normalizar_slug,
)
from finanzas_pwa.infrastructure.sqlite_db import abrir_conexion, transaccion


def _formatear_utc(instante: datetime) -> str:
    """Serializa una marca temporal con zona horaria en UTC ISO-8601."""
    return instante.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _parsear_utc(texto: str) -> datetime:
    """Deserializa una marca temporal ISO-8601 almacenada en SQLite a datetime UTC."""
    return datetime.fromisoformat(texto).astimezone(UTC)


def _resolver_etiqueta_id(conexion: sqlite3.Connection, slug: str) -> int:
    """Resuelve el id de una etiqueta existente por slug o lanza NoEncontradoError."""
    fila = conexion.execute(
        "SELECT id FROM etiquetas WHERE slug = ?",
        (slug,),
    ).fetchone()
    if fila is None:
        raise NoEncontradoError(
            f"La etiqueta '{slug}' no existe en el catálogo registrado.",
            campo="etiqueta",
        )
    return int(fila["id"])


def _fila_a_presupuesto(fila: sqlite3.Row) -> Presupuesto:
    """Construye la entidad Presupuesto a partir de una fila SQLite unida con etiquetas."""
    return Presupuesto(
        id=int(fila["id"]),
        nombre=str(fila["nombre"]),
        etiqueta=str(fila["etiqueta_slug"]),
        monto_cop=int(fila["monto_cop"]),
        desde=date.fromisoformat(str(fila["desde"])),
        hasta=date.fromisoformat(str(fila["hasta"])),
        created_at=_parsear_utc(str(fila["created_at"])),
        updated_at=_parsear_utc(str(fila["updated_at"])),
    )


class SqlitePresupuestoRepository:
    """Repositorio transaccional de presupuestos sobre SQLite sin agregaciones SQL."""

    def __init__(
        self,
        ruta_db: str | Path,
        *,
        reloj_utc: Callable[[], datetime] | None = None,
    ) -> None:
        self._ruta_db = Path(ruta_db)
        self._reloj_utc = reloj_utc

    def _ahora_utc(self) -> datetime:
        if self._reloj_utc is not None:
            return self._reloj_utc().astimezone(UTC)
        return datetime.now(UTC)

    def crear(self, presupuesto: Presupuesto) -> Presupuesto:
        """Persiste un presupuesto vinculado a su etiqueta en una única transacción atómica."""
        creado_en = (
            presupuesto.created_at.astimezone(UTC) if presupuesto.created_at else self._ahora_utc()
        )
        actualizado_en = (
            presupuesto.updated_at.astimezone(UTC) if presupuesto.updated_at else creado_en
        )

        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                etiqueta_id = _resolver_etiqueta_id(conexion, presupuesto.etiqueta)
                cursor = conexion.execute(
                    """
                    INSERT INTO presupuestos (
                        nombre, etiqueta_id, monto_cop, desde, hasta, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        presupuesto.nombre,
                        etiqueta_id,
                        presupuesto.monto_cop,
                        presupuesto.desde.isoformat(),
                        presupuesto.hasta.isoformat(),
                        _formatear_utc(creado_en),
                        _formatear_utc(actualizado_en),
                    ),
                )
                presupuesto_id = cursor.lastrowid
                assert presupuesto_id is not None
            return Presupuesto(
                id=int(presupuesto_id),
                nombre=presupuesto.nombre,
                etiqueta=presupuesto.etiqueta,
                monto_cop=presupuesto.monto_cop,
                desde=presupuesto.desde,
                hasta=presupuesto.hasta,
                created_at=creado_en,
                updated_at=actualizado_en,
            )
        finally:
            conexion.close()

    def obtener_por_id(self, presupuesto_id: int) -> Presupuesto | None:
        """Obtiene un presupuesto por id reflejando el slug actual de su etiqueta."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            fila = conexion.execute(
                """
                SELECT
                    p.id, p.nombre, e.slug AS etiqueta_slug, p.monto_cop,
                    p.desde, p.hasta, p.created_at, p.updated_at
                FROM presupuestos p
                INNER JOIN etiquetas e ON e.id = p.etiqueta_id
                WHERE p.id = ?
                """,
                (presupuesto_id,),
            ).fetchone()
            return None if fila is None else _fila_a_presupuesto(fila)
        finally:
            conexion.close()

    def listar(
        self,
        *,
        etiqueta: str | None = None,
        solapa_desde: date | None = None,
        solapa_hasta: date | None = None,
    ) -> tuple[Presupuesto, ...]:
        """Lista presupuestos aplicando filtros opcionales por etiqueta o solapamiento."""
        condiciones: list[str] = []
        parametros: list[object] = []

        if etiqueta is not None:
            slug = normalizar_slug(etiqueta, campo="etiqueta")
            condiciones.append("e.slug = ?")
            parametros.append(slug)
        if solapa_desde is not None:
            condiciones.append("p.hasta >= ?")
            parametros.append(solapa_desde.isoformat())
        if solapa_hasta is not None:
            condiciones.append("p.desde <= ?")
            parametros.append(solapa_hasta.isoformat())

        clausula_where = f"WHERE {' AND '.join(condiciones)}" if condiciones else ""
        sql = f"""
            SELECT
                p.id, p.nombre, e.slug AS etiqueta_slug, p.monto_cop,
                p.desde, p.hasta, p.created_at, p.updated_at
            FROM presupuestos p
            INNER JOIN etiquetas e ON e.id = p.etiqueta_id
            {clausula_where}
            ORDER BY p.desde ASC, p.hasta ASC, p.id ASC
        """

        conexion = abrir_conexion(self._ruta_db)
        try:
            filas = conexion.execute(sql, tuple(parametros)).fetchall()
            return tuple(_fila_a_presupuesto(fila) for fila in filas)
        finally:
            conexion.close()

    def actualizar(self, presupuesto: Presupuesto) -> Presupuesto:
        """Actualiza un presupuesto existente preservando created_at en transacción atómica."""
        if presupuesto.id is None:
            raise ValidacionDominioError(
                "El presupuesto a actualizar debe incluir su identificador.",
                campo="id",
            )
        actualizado_en = (
            presupuesto.updated_at.astimezone(UTC) if presupuesto.updated_at else self._ahora_utc()
        )
        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                existente = conexion.execute(
                    "SELECT created_at FROM presupuestos WHERE id = ?",
                    (presupuesto.id,),
                ).fetchone()
                if existente is None:
                    raise NoEncontradoError(
                        f"El presupuesto con id {presupuesto.id} no existe.",
                        campo="id",
                    )
                creado_en = _parsear_utc(str(existente["created_at"]))
                etiqueta_id = _resolver_etiqueta_id(conexion, presupuesto.etiqueta)

                conexion.execute(
                    """
                    UPDATE presupuestos
                    SET nombre = ?, etiqueta_id = ?, monto_cop = ?,
                        desde = ?, hasta = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        presupuesto.nombre,
                        etiqueta_id,
                        presupuesto.monto_cop,
                        presupuesto.desde.isoformat(),
                        presupuesto.hasta.isoformat(),
                        _formatear_utc(actualizado_en),
                        presupuesto.id,
                    ),
                )
            return Presupuesto(
                id=presupuesto.id,
                nombre=presupuesto.nombre,
                etiqueta=presupuesto.etiqueta,
                monto_cop=presupuesto.monto_cop,
                desde=presupuesto.desde,
                hasta=presupuesto.hasta,
                created_at=creado_en,
                updated_at=actualizado_en,
            )
        finally:
            conexion.close()

    def eliminar(self, presupuesto_id: int) -> None:
        """Elimina físicamente un presupuesto sin afectar gastos ni etiquetas."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                cursor = conexion.execute(
                    "DELETE FROM presupuestos WHERE id = ?",
                    (presupuesto_id,),
                )
                if cursor.rowcount == 0:
                    raise NoEncontradoError(
                        f"El presupuesto con id {presupuesto_id} no existe.",
                        campo="id",
                    )
        finally:
            conexion.close()
