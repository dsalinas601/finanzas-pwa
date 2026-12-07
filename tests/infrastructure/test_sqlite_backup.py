"""Pruebas de respaldo consistente en caliente SqliteDatabaseBackup (#3)."""

import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from finanzas_pwa.application import DatabaseBackupPort
from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    Gasto,
    MetodoPago,
    NoEncontradoError,
    Pagador,
    Usuario,
)
from finanzas_pwa.infrastructure import (
    SqliteDatabaseBackup,
    SqliteGastoRepository,
    SqliteUsuarioRepository,
    abrir_conexion,
    inicializar_base_datos,
)


def test_sqlite_database_backup_wal_consistente_y_formato_nombre_3(tmp_path: Path) -> None:
    """Verifica respaldo consistente finanzas_YYYYMMDD_HHMMSS.db sobre WAL vía backup() (#3)."""
    ruta_db = tmp_path / "data" / "finanzas.db"
    dir_backups = tmp_path / "data" / "backups"
    inicializar_base_datos(ruta_db, cargar_semilla=True)

    repo_usuarios = SqliteUsuarioRepository(ruta_db)
    daniel = repo_usuarios.crear(
        Usuario(username="daniel", nombre_visible="Daniel", password_hash="$argon2id$hash")
    )
    repo_gastos = SqliteGastoRepository(ruta_db)
    gasto = repo_gastos.crear(
        Gasto(
            fecha=date(2026, 12, 7),
            descripcion="Mercado respaldo WAL",
            monto_cop=250000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("mercado",),
            creado_por_id=daniel.id,
            actualizado_por_id=daniel.id,
        )
    )

    # Mantener una conexión lectora abierta en WAL mientras ocurre el respaldo en caliente
    conn_activa = abrir_conexion(ruta_db)
    try:
        marca = datetime(2026, 12, 7, 18, 30, 45, tzinfo=UTC)
        backup_adapter: DatabaseBackupPort = SqliteDatabaseBackup(ruta_db, reloj_utc=lambda: marca)
        ruta_respaldo_str = backup_adapter.crear_respaldo(str(dir_backups))
        ruta_respaldo = Path(ruta_respaldo_str)

        assert ruta_respaldo.exists()
        assert ruta_respaldo.parent == dir_backups
        assert ruta_respaldo.name == "finanzas_20261207_183045.db"

        # Verificar integridad y datos en el archivo respaldado
        conn_backup = sqlite3.connect(str(ruta_respaldo))
        try:
            integridad = conn_backup.execute("PRAGMA integrity_check").fetchone()[0]
            assert integridad == "ok"
            fila = conn_backup.execute(
                "SELECT id, descripcion, monto_cop FROM gastos WHERE id = ?",
                (gasto.id,),
            ).fetchone()
            assert fila == (gasto.id, "Mercado respaldo WAL", 250000)
            etiquetas_cnt = conn_backup.execute("SELECT COUNT(*) FROM etiquetas").fetchone()[0]
            assert etiquetas_cnt == 8
        finally:
            conn_backup.close()
    finally:
        conn_activa.close()


def test_sqlite_database_backup_origen_inexistente_lanza_error_3(tmp_path: Path) -> None:
    """Verifica error controlado cuando el archivo SQLite de origen no existe (#3)."""
    backup_adapter = SqliteDatabaseBackup(tmp_path / "no_existe.db")
    with pytest.raises(NoEncontradoError):
        backup_adapter.crear_respaldo(tmp_path / "backups")


def test_sqlite_database_backup_con_reloj_por_defecto_3(tmp_path: Path) -> None:
    """Verifica respaldo usando reloj UTC por defecto y formato finanzas_YYYYMMDD_HHMMSS.db (#3)."""
    ruta_db = tmp_path / "default_clock.db"
    inicializar_base_datos(ruta_db, cargar_semilla=False)
    backup_adapter = SqliteDatabaseBackup(ruta_db)
    ruta_respaldo = Path(backup_adapter.crear_respaldo(tmp_path / "backups"))
    assert ruta_respaldo.exists()
    assert ruta_respaldo.name.startswith("finanzas_")
    assert ruta_respaldo.name.endswith(".db")
