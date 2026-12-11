"""Pruebas de integración SQLite para migración 003 y SqlitePresupuestoRepository (#23)."""

import shutil
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from finanzas_pwa.application import PresupuestoRepositoryPort
from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    ConflictoError,
    Etiqueta,
    Gasto,
    MetodoPago,
    NoEncontradoError,
    Pagador,
    Presupuesto,
    Usuario,
    ValidacionDominioError,
)
from finanzas_pwa.infrastructure import (
    SqliteEtiquetaRepository,
    SqliteGastoRepository,
    SqlitePresupuestoRepository,
    SqliteUsuarioRepository,
    abrir_conexion,
    inicializar_base_datos,
)


def test_sqlite_migracion_003_presupuestos_idempotente_y_restricciones_23(
    tmp_path: Path,
) -> None:
    """Migra desde v2 a v3 creando presupuestos con CHECKs, FK RESTRICT e índices (#23)."""
    ruta_db = tmp_path / "upgrade_v3.db"
    dir_v2 = tmp_path / "migs_v2"
    dir_v2.mkdir()
    migrations_reales = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "finanzas_pwa"
        / "infrastructure"
        / "migrations"
    )
    shutil.copy(migrations_reales / "001_esquema_inicial.sql", dir_v2 / "001_esquema_inicial.sql")
    shutil.copy(migrations_reales / "002_es_fijo.sql", dir_v2 / "002_es_fijo.sql")

    v2 = inicializar_base_datos(ruta_db, cargar_semilla=True, directorio_migraciones=dir_v2)
    assert v2 == 2

    # Aplicar migración 003 y verificar idempotencia
    v3 = inicializar_base_datos(ruta_db, cargar_semilla=True)
    assert v3 == 3
    assert inicializar_base_datos(ruta_db, cargar_semilla=True) == 3

    conn = abrir_conexion(ruta_db)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 3

        columnas = {
            row["name"] for row in conn.execute("PRAGMA table_info('presupuestos')").fetchall()
        }
        assert columnas == {
            "id",
            "nombre",
            "etiqueta_id",
            "monto_cop",
            "desde",
            "hasta",
            "created_at",
            "updated_at",
        }

        fks = conn.execute("PRAGMA foreign_key_list('presupuestos')").fetchall()
        assert len(fks) == 1
        assert fks[0]["table"] == "etiquetas"
        assert fks[0]["from"] == "etiqueta_id"
        assert fks[0]["to"] == "id"
        assert str(fks[0]["on_delete"]).upper() == "RESTRICT"

        idx_etiqueta = [
            row["name"]
            for row in conn.execute("PRAGMA index_info('idx_presupuestos_etiqueta_id')").fetchall()
        ]
        idx_rango = [
            row["name"]
            for row in conn.execute("PRAGMA index_info('idx_presupuestos_rango')").fetchall()
        ]
        assert idx_etiqueta == ["etiqueta_id"]
        assert idx_rango == ["desde", "hasta"]

        etiqueta_id = int(
            conn.execute("SELECT id FROM etiquetas WHERE slug = 'mercado'").fetchone()["id"]
        )
        sql_insert = """
            INSERT INTO presupuestos (
                nombre, etiqueta_id, monto_cop, desde, hasta, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """
        casos_invalidos = [
            # nombre vacío / solo espacios
            (
                "   ",
                etiqueta_id,
                500_000,
                "2026-12-01",
                "2026-12-31",
                "2026-12-01T12:00:00Z",
                "2026-12-01T12:00:00Z",
            ),
            # nombre > 80 caracteres
            (
                "x" * 81,
                etiqueta_id,
                500_000,
                "2026-12-01",
                "2026-12-31",
                "2026-12-01T12:00:00Z",
                "2026-12-01T12:00:00Z",
            ),
            # monto_cop = 0
            (
                "Mercado",
                etiqueta_id,
                0,
                "2026-12-01",
                "2026-12-31",
                "2026-12-01T12:00:00Z",
                "2026-12-01T12:00:00Z",
            ),
            # monto_cop > 100_000_000
            (
                "Mercado",
                etiqueta_id,
                100_000_001,
                "2026-12-01",
                "2026-12-31",
                "2026-12-01T12:00:00Z",
                "2026-12-01T12:00:00Z",
            ),
            # hasta < desde
            (
                "Mercado",
                etiqueta_id,
                500_000,
                "2026-12-20",
                "2026-12-05",
                "2026-12-01T12:00:00Z",
                "2026-12-01T12:00:00Z",
            ),
            # FK etiqueta_id inexistente
            (
                "Mercado",
                99999,
                500_000,
                "2026-12-01",
                "2026-12-31",
                "2026-12-01T12:00:00Z",
                "2026-12-01T12:00:00Z",
            ),
        ]
        for params in casos_invalidos:
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(sql_insert, params)
    finally:
        conn.close()


def test_sqlite_presupuesto_repository_crud_solapados_renombrado_y_restrict_23(
    tmp_path: Path,
) -> None:
    """Verifica CRUD, solapados, renombrado automático y ON DELETE RESTRICT (#23)."""
    ruta_db = tmp_path / "presupuestos.db"
    inicializar_base_datos(ruta_db, cargar_semilla=True)

    reloj_base = datetime(2026, 12, 5, 14, 0, 0, tzinfo=UTC)
    contador = [0]

    def reloj() -> datetime:
        instante = reloj_base + timedelta(seconds=contador[0])
        contador[0] += 1
        return instante

    repo_usuarios = SqliteUsuarioRepository(ruta_db)
    repo_etiquetas = SqliteEtiquetaRepository(ruta_db)
    repo_gastos = SqliteGastoRepository(ruta_db, reloj_utc=reloj)
    repo_presupuestos = SqlitePresupuestoRepository(ruta_db, reloj_utc=reloj)

    puerto: PresupuestoRepositoryPort = repo_presupuestos
    assert puerto is repo_presupuestos

    daniel = repo_usuarios.crear(
        Usuario(username="daniel", nombre_visible="Daniel", password_hash="$argon2id$hash")
    )
    etiqueta_mercado = repo_etiquetas.obtener_por_slug("mercado")
    assert etiqueta_mercado is not None and etiqueta_mercado.id is not None

    # Presupuestos solapados sobre la misma etiqueta
    p_quincena = repo_presupuestos.crear(
        Presupuesto(
            nombre="Mercado 5-20 dic",
            etiqueta="mercado",
            monto_cop=700_000,
            desde=date(2026, 12, 5),
            hasta=date(2026, 12, 20),
        )
    )
    p_mensual = repo_presupuestos.crear(
        Presupuesto(
            nombre="Mercado diciembre",
            etiqueta="mercado",
            monto_cop=1_400_000,
            desde=date(2026, 12, 1),
            hasta=date(2026, 12, 31),
        )
    )
    p_enero = repo_presupuestos.crear(
        Presupuesto(
            nombre="Café enero",
            etiqueta="cafe",
            monto_cop=150_000,
            desde=date(2027, 1, 1),
            hasta=date(2027, 1, 31),
        )
    )
    assert p_quincena.id is not None and p_mensual.id is not None and p_enero.id is not None
    assert p_quincena.created_at is not None and p_quincena.updated_at is not None
    assert repo_presupuestos.obtener_por_id(p_quincena.id) == p_quincena
    assert repo_presupuestos.obtener_por_id(9999) is None

    # Listado y filtros por etiqueta y solapamiento
    assert len(repo_presupuestos.listar()) == 3
    por_mercado = repo_presupuestos.listar(etiqueta="Mercado")
    assert {p.id for p in por_mercado} == {p_quincena.id, p_mensual.id}
    en_10_dic = repo_presupuestos.listar(
        solapa_desde=date(2026, 12, 10),
        solapa_hasta=date(2026, 12, 10),
    )
    assert {p.id for p in en_10_dic} == {p_quincena.id, p_mensual.id}
    en_25_dic = repo_presupuestos.listar(
        solapa_desde=date(2026, 12, 25),
        solapa_hasta=date(2026, 12, 25),
    )
    assert [p.id for p in en_25_dic] == [p_mensual.id]

    # Etiqueta inexistente al crear -> NoEncontradoError sin insertar
    with pytest.raises(NoEncontradoError):
        repo_presupuestos.crear(
            Presupuesto(
                nombre="Sin etiqueta",
                etiqueta="inexistente",
                monto_cop=100_000,
                desde=date(2026, 12, 1),
                hasta=date(2026, 12, 31),
            )
        )
    assert len(repo_presupuestos.listar()) == 3

    # Actualizar preservando created_at y actualizando updated_at
    editado = repo_presupuestos.actualizar(
        Presupuesto(
            id=p_quincena.id,
            nombre="Mercado 5-20 dic ajustado",
            etiqueta="mercado",
            monto_cop=750_000,
            desde=date(2026, 12, 5),
            hasta=date(2026, 12, 20),
        )
    )
    assert editado.nombre == "Mercado 5-20 dic ajustado"
    assert editado.monto_cop == 750_000
    assert editado.created_at == p_quincena.created_at
    assert editado.updated_at is not None and p_quincena.updated_at is not None
    assert editado.updated_at > p_quincena.updated_at

    # Errores de actualización
    with pytest.raises(ValidacionDominioError):
        repo_presupuestos.actualizar(
            Presupuesto(
                nombre="Sin ID",
                etiqueta="mercado",
                monto_cop=100_000,
                desde=date(2026, 12, 1),
                hasta=date(2026, 12, 31),
            )
        )
    with pytest.raises(NoEncontradoError):
        repo_presupuestos.actualizar(
            Presupuesto(
                id=9999,
                nombre="Fantasma",
                etiqueta="mercado",
                monto_cop=100_000,
                desde=date(2026, 12, 1),
                hasta=date(2026, 12, 31),
            )
        )
    with pytest.raises(NoEncontradoError):
        repo_presupuestos.actualizar(
            Presupuesto(
                id=p_quincena.id,
                nombre="Etiqueta rota",
                etiqueta="no-existe",
                monto_cop=100_000,
                desde=date(2026, 12, 1),
                hasta=date(2026, 12, 31),
            )
        )

    # Renombrar etiqueta en etiquetas refleja automáticamente el nuevo slug en presupuestos
    repo_etiquetas.actualizar(
        Etiqueta(
            id=etiqueta_mercado.id,
            slug="supermercado",
            nombre_visible="Supermercado",
            color=etiqueta_mercado.color,
        )
    )
    recuperado = repo_presupuestos.obtener_por_id(p_quincena.id)
    assert recuperado is not None
    assert recuperado.etiqueta == "supermercado"
    assert len(repo_presupuestos.listar(etiqueta="supermercado")) == 2

    # Intentar eliminar etiqueta referenciada por presupuesto -> ConflictoError (ON DELETE RESTRICT)
    with pytest.raises(ConflictoError):
        repo_etiquetas.eliminar(etiqueta_mercado.id)

    # Registrar un gasto con esa etiqueta y verificar que eliminar presupuestos no borra gastos
    gasto = repo_gastos.crear(
        Gasto(
            fecha=date(2026, 12, 10),
            descripcion="Compra semanal",
            monto_cop=200_000,
            categoria=Categoria.ALIMENTACION,
            beneficiario=Beneficiario.HOGAR,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=MetodoPago.DEBITO,
            etiquetas=("supermercado",),
            creado_por_id=daniel.id,
            actualizado_por_id=daniel.id,
        )
    )
    assert gasto.id is not None

    repo_presupuestos.eliminar(p_quincena.id)
    assert repo_presupuestos.obtener_por_id(p_quincena.id) is None
    assert repo_gastos.obtener_por_id(gasto.id) == gasto

    with pytest.raises(NoEncontradoError):
        repo_presupuestos.eliminar(p_quincena.id)

    # Eliminar el presupuesto de "cafe" (sin gastos ni plantillas) libera la etiqueta "cafe"
    etiqueta_cafe = repo_etiquetas.obtener_por_slug("cafe")
    assert etiqueta_cafe is not None and etiqueta_cafe.id is not None
    with pytest.raises(ConflictoError):
        repo_etiquetas.eliminar(etiqueta_cafe.id)
    repo_presupuestos.eliminar(p_enero.id)
    repo_etiquetas.eliminar(etiqueta_cafe.id)
    assert repo_etiquetas.obtener_por_id(etiqueta_cafe.id) is None


def test_sqlite_presupuesto_repository_sin_agregaciones_sql_23() -> None:
    """Verifica que SqlitePresupuestoRepository no ejecuta agregaciones SQL (#23)."""
    archivo = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "finanzas_pwa"
        / "infrastructure"
        / "sqlite_presupuesto_repository.py"
    )
    contenido = archivo.read_text(encoding="utf-8").upper()
    for prohibido in ("SUM(", "AVG(", "COUNT(", "GROUP BY"):
        assert prohibido not in contenido
