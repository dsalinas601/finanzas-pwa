"""Adaptador SQLite para GastoRepositoryPort con transacciones atómicas."""

import sqlite3
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from pathlib import Path

from finanzas_pwa.application.puertos import FiltroGastos
from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    Gasto,
    MetodoPago,
    NoEncontradoError,
    Pagador,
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


def _vincular_etiquetas_gasto(
    conexion: sqlite3.Connection,
    gasto_id: int,
    etiquetas: Sequence[str],
) -> tuple[str, ...]:
    """Inserta los vínculos en gasto_etiquetas dentro de la transacción activa."""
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
            "INSERT INTO gasto_etiquetas (gasto_id, etiqueta_id) VALUES (?, ?)",
            (gasto_id, int(fila["id"])),
        )
    return slugs_ordenados


def _cargar_etiquetas_por_gasto(
    conexion: sqlite3.Connection,
    gasto_ids: Sequence[int],
) -> dict[int, tuple[str, ...]]:
    """Carga en lote los slugs de etiquetas asociados a una colección de gastos."""
    if not gasto_ids:
        return {}
    marcadores = ", ".join("?" for _ in gasto_ids)
    filas = conexion.execute(
        f"""
        SELECT ge.gasto_id, e.slug
        FROM gasto_etiquetas ge
        INNER JOIN etiquetas e ON e.id = ge.etiqueta_id
        WHERE ge.gasto_id IN ({marcadores})
        ORDER BY e.slug ASC
        """,
        tuple(gasto_ids),
    ).fetchall()
    agrupadas: dict[int, list[str]] = {}
    for fila in filas:
        agrupadas.setdefault(int(fila["gasto_id"]), []).append(str(fila["slug"]))
    return {gid: tuple(slugs) for gid, slugs in agrupadas.items()}


def _fila_a_gasto(fila: sqlite3.Row, etiquetas: tuple[str, ...]) -> Gasto:
    """Construye la entidad Gasto a partir de una fila SQLite y sus slugs de etiquetas."""
    return Gasto(
        id=int(fila["id"]),
        fecha=date.fromisoformat(str(fila["fecha"])),
        descripcion=str(fila["descripcion"]),
        monto_cop=int(fila["monto_cop"]),
        categoria=Categoria(str(fila["categoria"])),
        beneficiario=Beneficiario(str(fila["beneficiario"])),
        pagado_por=Pagador(str(fila["pagado_por"])),
        metodo_pago=MetodoPago(str(fila["metodo_pago"])),
        etiquetas=etiquetas,
        es_hormiga=bool(fila["es_hormiga"]),
        es_fijo=bool(fila["es_fijo"]),
        notas=None if fila["notas"] is None else str(fila["notas"]),
        creado_por_id=None if fila["creado_por_id"] is None else int(fila["creado_por_id"]),
        actualizado_por_id=(
            None if fila["actualizado_por_id"] is None else int(fila["actualizado_por_id"])
        ),
        created_at=_parsear_utc(str(fila["created_at"])),
        updated_at=_parsear_utc(str(fila["updated_at"])),
    )


class SqliteGastoRepository:
    """Repositorio transaccional de gastos sobre SQLite sin agregaciones SQL."""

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

    def crear(self, gasto: Gasto) -> Gasto:
        """Persiste gasto y gasto_etiquetas dentro de una única transacción atómica."""
        creado_en = gasto.created_at.astimezone(UTC) if gasto.created_at else self._ahora_utc()
        actualizado_en = gasto.updated_at.astimezone(UTC) if gasto.updated_at else creado_en

        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                cursor = conexion.execute(
                    """
                    INSERT INTO gastos (
                        fecha, descripcion, monto_cop, categoria, beneficiario,
                        pagado_por, metodo_pago, es_hormiga, es_fijo, notas,
                        creado_por_id, actualizado_por_id, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        gasto.fecha.isoformat(),
                        gasto.descripcion,
                        gasto.monto_cop,
                        gasto.categoria.value,
                        gasto.beneficiario.value,
                        gasto.pagado_por.value,
                        gasto.metodo_pago.value,
                        1 if gasto.es_hormiga else 0,
                        1 if gasto.es_fijo else 0,
                        gasto.notas,
                        gasto.creado_por_id,
                        gasto.actualizado_por_id,
                        _formatear_utc(creado_en),
                        _formatear_utc(actualizado_en),
                    ),
                )
                gasto_id = cursor.lastrowid
                assert gasto_id is not None
                etiquetas_persistidas = _vincular_etiquetas_gasto(
                    conexion,
                    int(gasto_id),
                    gasto.etiquetas,
                )
            return Gasto(
                id=int(gasto_id),
                fecha=gasto.fecha,
                descripcion=gasto.descripcion,
                monto_cop=gasto.monto_cop,
                categoria=gasto.categoria,
                beneficiario=gasto.beneficiario,
                pagado_por=gasto.pagado_por,
                metodo_pago=gasto.metodo_pago,
                etiquetas=etiquetas_persistidas,
                es_hormiga=gasto.es_hormiga,
                es_fijo=gasto.es_fijo,
                notas=gasto.notas,
                creado_por_id=gasto.creado_por_id,
                actualizado_por_id=gasto.actualizado_por_id,
                created_at=creado_en,
                updated_at=actualizado_en,
            )
        finally:
            conexion.close()

    def obtener_por_id(self, gasto_id: int) -> Gasto | None:
        """Obtiene un gasto con sus etiquetas por id o None si no existe."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            fila = conexion.execute(
                """
                SELECT
                    id, fecha, descripcion, monto_cop, categoria, beneficiario,
                    pagado_por, metodo_pago, es_hormiga, es_fijo, notas,
                    creado_por_id, actualizado_por_id, created_at, updated_at
                FROM gastos
                WHERE id = ?
                """,
                (gasto_id,),
            ).fetchone()
            if fila is None:
                return None
            etiquetas = _cargar_etiquetas_por_gasto(conexion, (gasto_id,)).get(gasto_id, ())
            return _fila_a_gasto(fila, etiquetas)
        finally:
            conexion.close()

    def actualizar(self, gasto: Gasto) -> Gasto:
        """Actualiza gasto y sus etiquetas en una única transacción atómica."""
        if gasto.id is None:
            raise ValidacionDominioError(
                "El gasto a actualizar debe incluir su identificador.",
                campo="id",
            )
        actualizado_en = gasto.updated_at.astimezone(UTC) if gasto.updated_at else self._ahora_utc()
        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                existente = conexion.execute(
                    "SELECT creado_por_id, created_at FROM gastos WHERE id = ?",
                    (gasto.id,),
                ).fetchone()
                if existente is None:
                    raise NoEncontradoError(
                        f"El gasto con id {gasto.id} no existe.",
                        campo="id",
                    )
                creado_por_id = (
                    int(existente["creado_por_id"])
                    if existente["creado_por_id"] is not None
                    else gasto.creado_por_id
                )
                creado_en = _parsear_utc(str(existente["created_at"]))

                conexion.execute(
                    """
                    UPDATE gastos
                    SET fecha = ?, descripcion = ?, monto_cop = ?, categoria = ?,
                        beneficiario = ?, pagado_por = ?, metodo_pago = ?, es_hormiga = ?,
                        es_fijo = ?, notas = ?, actualizado_por_id = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        gasto.fecha.isoformat(),
                        gasto.descripcion,
                        gasto.monto_cop,
                        gasto.categoria.value,
                        gasto.beneficiario.value,
                        gasto.pagado_por.value,
                        gasto.metodo_pago.value,
                        1 if gasto.es_hormiga else 0,
                        1 if gasto.es_fijo else 0,
                        gasto.notas,
                        gasto.actualizado_por_id,
                        _formatear_utc(actualizado_en),
                        gasto.id,
                    ),
                )
                conexion.execute(
                    "DELETE FROM gasto_etiquetas WHERE gasto_id = ?",
                    (gasto.id,),
                )
                etiquetas_persistidas = _vincular_etiquetas_gasto(
                    conexion,
                    gasto.id,
                    gasto.etiquetas,
                )
            return Gasto(
                id=gasto.id,
                fecha=gasto.fecha,
                descripcion=gasto.descripcion,
                monto_cop=gasto.monto_cop,
                categoria=gasto.categoria,
                beneficiario=gasto.beneficiario,
                pagado_por=gasto.pagado_por,
                metodo_pago=gasto.metodo_pago,
                etiquetas=etiquetas_persistidas,
                es_hormiga=gasto.es_hormiga,
                es_fijo=gasto.es_fijo,
                notas=gasto.notas,
                creado_por_id=creado_por_id,
                actualizado_por_id=gasto.actualizado_por_id,
                created_at=creado_en,
                updated_at=actualizado_en,
            )
        finally:
            conexion.close()

    def eliminar(self, gasto_id: int) -> None:
        """Elimina físicamente un gasto borrando en cascada sus vínculos en gasto_etiquetas."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                cursor = conexion.execute("DELETE FROM gastos WHERE id = ?", (gasto_id,))
                if cursor.rowcount == 0:
                    raise NoEncontradoError(
                        f"El gasto con id {gasto_id} no existe.",
                        campo="id",
                    )
        finally:
            conexion.close()

    def listar(self, filtro: FiltroGastos | None = None) -> tuple[Gasto, ...]:
        """Consulta gastos filtrados ordenados por fecha e id descendente sin agregaciones SQL."""
        condiciones: list[str] = []
        parametros: list[object] = []

        if filtro is not None:
            if filtro.desde is not None:
                condiciones.append("g.fecha >= ?")
                parametros.append(filtro.desde.isoformat())
            if filtro.hasta is not None:
                condiciones.append("g.fecha <= ?")
                parametros.append(filtro.hasta.isoformat())
            if filtro.categoria is not None:
                condiciones.append("g.categoria = ?")
                parametros.append(filtro.categoria.value)
            if filtro.beneficiario is not None:
                condiciones.append("g.beneficiario = ?")
                parametros.append(filtro.beneficiario.value)
            if filtro.pagado_por is not None:
                condiciones.append("g.pagado_por = ?")
                parametros.append(filtro.pagado_por.value)
            if filtro.metodo_pago is not None:
                condiciones.append("g.metodo_pago = ?")
                parametros.append(filtro.metodo_pago.value)
            if filtro.es_hormiga is not None:
                condiciones.append("g.es_hormiga = ?")
                parametros.append(1 if filtro.es_hormiga else 0)
            if filtro.es_fijo is not None:
                condiciones.append("g.es_fijo = ?")
                parametros.append(1 if filtro.es_fijo else 0)
            if filtro.etiqueta is not None:
                slug = normalizar_slug(filtro.etiqueta, campo="etiqueta")
                condiciones.append(
                    """
                    EXISTS (
                        SELECT 1
                        FROM gasto_etiquetas ge
                        INNER JOIN etiquetas e ON e.id = ge.etiqueta_id
                        WHERE ge.gasto_id = g.id AND e.slug = ?
                    )
                    """
                )
                parametros.append(slug)

        clausula_where = f"WHERE {' AND '.join(condiciones)}" if condiciones else ""
        sql = f"""
            SELECT
                g.id, g.fecha, g.descripcion, g.monto_cop, g.categoria, g.beneficiario,
                g.pagado_por, g.metodo_pago, g.es_hormiga, g.es_fijo, g.notas,
                g.creado_por_id, g.actualizado_por_id, g.created_at, g.updated_at
            FROM gastos g
            {clausula_where}
            ORDER BY g.fecha DESC, g.id DESC
        """

        conexion = abrir_conexion(self._ruta_db)
        try:
            filas = conexion.execute(sql, tuple(parametros)).fetchall()
            gasto_ids = [int(fila["id"]) for fila in filas]
            mapa_etiquetas = _cargar_etiquetas_por_gasto(conexion, gasto_ids)
            return tuple(
                _fila_a_gasto(fila, mapa_etiquetas.get(int(fila["id"]), ())) for fila in filas
            )
        finally:
            conexion.close()

    def obtener_ultimo_metodo_pago(self, usuario_id: int) -> MetodoPago | None:
        """Retorna el método de pago del gasto más reciente creado por usuario_id."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            fila = conexion.execute(
                """
                SELECT metodo_pago
                FROM gastos
                WHERE creado_por_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (usuario_id,),
            ).fetchone()
            return None if fila is None else MetodoPago(str(fila["metodo_pago"]))
        finally:
            conexion.close()
