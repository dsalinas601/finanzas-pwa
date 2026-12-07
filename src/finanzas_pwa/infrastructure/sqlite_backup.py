"""Adaptador SQLite para DatabaseBackupPort mediante sqlite3.Connection.backup()."""

import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from finanzas_pwa.domain import NoEncontradoError


class SqliteDatabaseBackup:
    """Genera respaldos consistentes en caliente compatibles con SQLite WAL."""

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

    def crear_respaldo(
        self,
        directorio_destino: str | Path,
        *,
        ahora_utc: datetime | None = None,
    ) -> str:
        """Crea finanzas_YYYYMMDD_HHMMSS.db usando sqlite3.Connection.backup()."""
        if not self._ruta_db.exists():
            raise NoEncontradoError(
                f"La base de datos de origen '{self._ruta_db}' no existe.",
                campo="database_path",
            )

        marca_utc = ahora_utc.astimezone(UTC) if ahora_utc is not None else self._ahora_utc()
        directorio = Path(directorio_destino)
        directorio.mkdir(parents=True, exist_ok=True)
        nombre_archivo = f"finanzas_{marca_utc.strftime('%Y%m%d_%H%M%S')}.db"
        ruta_destino = directorio / nombre_archivo

        origen = sqlite3.connect(str(self._ruta_db))
        try:
            destino = sqlite3.connect(str(ruta_destino))
            try:
                origen.backup(destino)
            finally:
                destino.close()
        finally:
            origen.close()

        return str(ruta_destino)
