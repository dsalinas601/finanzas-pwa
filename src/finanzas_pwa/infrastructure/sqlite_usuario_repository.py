"""Adaptador SQLite para UsuarioRepositoryPort."""

import sqlite3
from pathlib import Path

from finanzas_pwa.domain import (
    ConflictoError,
    NoEncontradoError,
    Usuario,
    validar_texto_requerido,
)
from finanzas_pwa.infrastructure.sqlite_db import abrir_conexion, transaccion


def _fila_a_usuario(fila: sqlite3.Row) -> Usuario:
    """Construye la entidad Usuario a partir de una fila SQLite."""
    return Usuario(
        id=int(fila["id"]),
        username=str(fila["username"]),
        nombre_visible=str(fila["nombre_visible"]),
        password_hash=str(fila["password_hash"]),
        activo=bool(fila["activo"]),
    )


class SqliteUsuarioRepository:
    """Repositorio transaccional de usuarios sobre SQLite."""

    def __init__(self, ruta_db: str | Path) -> None:
        self._ruta_db = Path(ruta_db)

    def crear(self, usuario: Usuario) -> Usuario:
        """Inserta un usuario nuevo o lanza ConflictoError si el username ya existe."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                try:
                    cursor = conexion.execute(
                        """
                        INSERT INTO usuarios (username, nombre_visible, password_hash, activo)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            usuario.username,
                            usuario.nombre_visible,
                            usuario.password_hash,
                            1 if usuario.activo else 0,
                        ),
                    )
                except sqlite3.IntegrityError as err:
                    raise ConflictoError(
                        f"Ya existe un usuario con el nombre '{usuario.username}'.",
                        campo="username",
                    ) from err
                usuario_id = cursor.lastrowid
                assert usuario_id is not None
            return Usuario(
                id=int(usuario_id),
                username=usuario.username,
                nombre_visible=usuario.nombre_visible,
                password_hash=usuario.password_hash,
                activo=usuario.activo,
            )
        finally:
            conexion.close()

    def obtener_por_id(self, usuario_id: int) -> Usuario | None:
        """Obtiene un usuario por su identificador o None si no existe."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            fila = conexion.execute(
                """
                SELECT id, username, nombre_visible, password_hash, activo
                FROM usuarios
                WHERE id = ?
                """,
                (usuario_id,),
            ).fetchone()
            return None if fila is None else _fila_a_usuario(fila)
        finally:
            conexion.close()

    def obtener_por_username(self, username: str) -> Usuario | None:
        """Obtiene un usuario por su username normalizado en minúsculas o None."""
        normalizado = username.strip().lower()
        conexion = abrir_conexion(self._ruta_db)
        try:
            fila = conexion.execute(
                """
                SELECT id, username, nombre_visible, password_hash, activo
                FROM usuarios
                WHERE username = ?
                """,
                (normalizado,),
            ).fetchone()
            return None if fila is None else _fila_a_usuario(fila)
        finally:
            conexion.close()

    def listar(self) -> tuple[Usuario, ...]:
        """Lista todos los usuarios ordenados por id ascendente."""
        conexion = abrir_conexion(self._ruta_db)
        try:
            filas = conexion.execute(
                """
                SELECT id, username, nombre_visible, password_hash, activo
                FROM usuarios
                ORDER BY id ASC
                """
            ).fetchall()
            return tuple(_fila_a_usuario(fila) for fila in filas)
        finally:
            conexion.close()

    def actualizar_password_hash(self, usuario_id: int, password_hash: str) -> Usuario:
        """Actualiza el hash de contraseña de un usuario existente en transacción."""
        hash_limpio = validar_texto_requerido(
            password_hash,
            campo="password_hash",
            max_longitud=512,
        )
        conexion = abrir_conexion(self._ruta_db)
        try:
            with transaccion(conexion):
                cursor = conexion.execute(
                    """
                    UPDATE usuarios
                    SET password_hash = ?
                    WHERE id = ?
                    """,
                    (hash_limpio, usuario_id),
                )
                if cursor.rowcount == 0:
                    raise NoEncontradoError(
                        f"El usuario con id {usuario_id} no existe.",
                        campo="usuario_id",
                    )
                fila = conexion.execute(
                    """
                    SELECT id, username, nombre_visible, password_hash, activo
                    FROM usuarios
                    WHERE id = ?
                    """,
                    (usuario_id,),
                ).fetchone()
                assert fila is not None
            return _fila_a_usuario(fila)
        finally:
            conexion.close()
