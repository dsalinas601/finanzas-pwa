"""Pruebas de inicialización SQLite, pragmas, migraciones, índices y semilla (#3)."""

import ast
import sqlite3
from pathlib import Path

import pytest

from finanzas_pwa.domain import (
    PALETA_COLORES_ETIQUETAS,
    Beneficiario,
    Categoria,
    MetodoPago,
    Pagador,
)
from finanzas_pwa.infrastructure.sqlite_db import (
    ETIQUETAS_SEMILLA,
    abrir_conexion,
    aplicar_migraciones,
    cargar_etiquetas_semilla,
    inicializar_base_datos,
)


def test_sqlite_inicializacion_pragmas_tablas_indices_y_user_version_idempotente_3(
    tmp_path: Path,
) -> None:
    """Verifica WAL, foreign_keys, user_version idempotente, tablas y los 5 índices (#3)."""
    ruta_db = tmp_path / "datos" / "finanzas.db"

    version_1 = inicializar_base_datos(ruta_db, cargar_semilla=False)
    assert version_1 == 3

    # Re-ejecución idempotente
    version_2 = inicializar_base_datos(ruta_db, cargar_semilla=False)
    assert version_2 == 3

    conn = abrir_conexion(ruta_db)
    try:
        foreign_keys = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        journal_mode = str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower()
        user_version = conn.execute("PRAGMA user_version").fetchone()[0]

        assert foreign_keys == 1
        assert journal_mode == "wal"
        assert user_version == 3

        tablas = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        assert tablas == {
            "usuarios",
            "etiquetas",
            "gastos",
            "gasto_etiquetas",
            "plantillas_rapidas",
            "plantilla_etiquetas",
            "presupuestos",
        }

        indices = {
            row[0]: (row[1], row[2])
            for row in conn.execute(
                """
                SELECT name, tbl_name, sql
                FROM sqlite_master
                WHERE type = 'index' AND sql IS NOT NULL
                """
            ).fetchall()
        }
        columnas_indexadas: set[tuple[str, str]] = set()
        for nombre_idx, (tabla, _sql) in indices.items():
            cols = tuple(
                info[2] for info in conn.execute(f"PRAGMA index_info('{nombre_idx}')").fetchall()
            )
            if len(cols) == 1:
                columnas_indexadas.add((tabla, cols[0]))

        assert ("gastos", "fecha") in columnas_indexadas
        assert ("gastos", "categoria") in columnas_indexadas
        assert ("gastos", "beneficiario") in columnas_indexadas
        assert ("gastos", "es_hormiga") in columnas_indexadas
        assert ("gastos", "es_fijo") in columnas_indexadas
        assert ("gasto_etiquetas", "etiqueta_id") in columnas_indexadas
        assert ("presupuestos", "etiqueta_id") in columnas_indexadas
        assert "idx_presupuestos_rango" in indices
    finally:
        conn.close()


def test_sqlite_check_constraints_catalogos_y_monto_en_gastos_3(tmp_path: Path) -> None:
    """Verifica que SQLite rechaza valores fuera de los 4 catálogos cerrados y monto_cop (#3)."""
    ruta_db = tmp_path / "checks.db"
    inicializar_base_datos(ruta_db, cargar_semilla=False)

    conn = abrir_conexion(ruta_db)
    try:
        sql_base = """
            INSERT INTO gastos (
                fecha, descripcion, monto_cop, categoria, beneficiario,
                pagado_por, metodo_pago, es_hormiga, notas,
                creado_por_id, actualizado_por_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?)
        """
        casos_invalidos = [
            # categoria inválida
            (
                "2026-12-07",
                "Prueba",
                10000,
                "Invalida",
                "Daniel",
                "Compartido",
                "Efectivo",
                0,
                None,
                "2026-12-07T12:00:00Z",
                "2026-12-07T12:00:00Z",
            ),
            # beneficiario inválido
            (
                "2026-12-07",
                "Prueba",
                10000,
                "Alimentación",
                "Desconocido",
                "Compartido",
                "Efectivo",
                0,
                None,
                "2026-12-07T12:00:00Z",
                "2026-12-07T12:00:00Z",
            ),
            # pagado_por inválido
            (
                "2026-12-07",
                "Prueba",
                10000,
                "Alimentación",
                "Daniel",
                "Tercero",
                "Efectivo",
                0,
                None,
                "2026-12-07T12:00:00Z",
                "2026-12-07T12:00:00Z",
            ),
            # metodo_pago inválido
            (
                "2026-12-07",
                "Prueba",
                10000,
                "Alimentación",
                "Daniel",
                "Compartido",
                "Cripto",
                0,
                None,
                "2026-12-07T12:00:00Z",
                "2026-12-07T12:00:00Z",
            ),
            # monto_cop = 0
            (
                "2026-12-07",
                "Prueba",
                0,
                "Alimentación",
                "Daniel",
                "Compartido",
                "Efectivo",
                0,
                None,
                "2026-12-07T12:00:00Z",
                "2026-12-07T12:00:00Z",
            ),
            # monto_cop > 100_000_000
            (
                "2026-12-07",
                "Prueba",
                100_000_001,
                "Alimentación",
                "Daniel",
                "Compartido",
                "Efectivo",
                0,
                None,
                "2026-12-07T12:00:00Z",
                "2026-12-07T12:00:00Z",
            ),
        ]
        for params in casos_invalidos:
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(sql_base, params)

        # Todos los valores válidos de los 4 catálogos cerrados del dominio son aceptados por CHECK
        for cat in Categoria:
            conn.execute(
                sql_base,
                (
                    "2026-12-07",
                    f"Cat {cat.value}",
                    1000,
                    cat.value,
                    Beneficiario.HOGAR.value,
                    Pagador.COMPARTIDO.value,
                    MetodoPago.EFECTIVO.value,
                    0,
                    None,
                    "2026-12-07T12:00:00Z",
                    "2026-12-07T12:00:00Z",
                ),
            )
        for ben in Beneficiario:
            conn.execute(
                sql_base,
                (
                    "2026-12-07",
                    f"Ben {ben.value}",
                    1000,
                    Categoria.OTROS.value,
                    ben.value,
                    Pagador.COMPARTIDO.value,
                    MetodoPago.EFECTIVO.value,
                    0,
                    None,
                    "2026-12-07T12:00:00Z",
                    "2026-12-07T12:00:00Z",
                ),
            )
        for pag in Pagador:
            conn.execute(
                sql_base,
                (
                    "2026-12-07",
                    f"Pag {pag.value}",
                    1000,
                    Categoria.OTROS.value,
                    Beneficiario.HOGAR.value,
                    pag.value,
                    MetodoPago.EFECTIVO.value,
                    0,
                    None,
                    "2026-12-07T12:00:00Z",
                    "2026-12-07T12:00:00Z",
                ),
            )
        for met in MetodoPago:
            conn.execute(
                sql_base,
                (
                    "2026-12-07",
                    f"Met {met.value}",
                    1000,
                    Categoria.OTROS.value,
                    Beneficiario.HOGAR.value,
                    Pagador.COMPARTIDO.value,
                    met.value,
                    0,
                    None,
                    "2026-12-07T12:00:00Z",
                    "2026-12-07T12:00:00Z",
                ),
            )
    finally:
        conn.close()


def test_sqlite_migracion_fallida_hace_rollback_y_conserva_user_version_3(tmp_path: Path) -> None:
    """Verifica que una migración con error hace ROLLBACK y conserva user_version (#3)."""
    ruta_db = tmp_path / "migracion_error.db"
    dir_migraciones = tmp_path / "migrations"
    dir_migraciones.mkdir()

    (dir_migraciones / "001_primera.sql").write_text(
        "CREATE TABLE prueba_ok (id INTEGER PRIMARY KEY);\n",
        encoding="utf-8",
    )
    (dir_migraciones / "002_fallida.sql").write_text(
        "CREATE TABLE prueba_parcial (id INTEGER PRIMARY KEY);\nSQL INVALIDO AQUI;\n",
        encoding="utf-8",
    )

    conn = abrir_conexion(ruta_db)
    try:
        with pytest.raises(sqlite3.OperationalError):
            aplicar_migraciones(conn, directorio_migraciones=dir_migraciones)

        # La migración 1 quedó aplicada, pero la 2 se revirtió por completo
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
        tablas = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        assert "prueba_ok" in tablas
        assert "prueba_parcial" not in tablas
    finally:
        conn.close()


def test_sqlite_migracion_nombre_invalido_lanza_value_error_3(tmp_path: Path) -> None:
    """Verifica validación de nombres de archivos SQL en el directorio de migraciones (#3)."""
    ruta_db = tmp_path / "migracion_invalida.db"
    dir_migraciones = tmp_path / "migrations"
    dir_migraciones.mkdir()
    (dir_migraciones / "sin_numero.sql").write_text("SELECT 1;\n", encoding="utf-8")

    conn = abrir_conexion(ruta_db)
    try:
        with pytest.raises(ValueError, match="migración"):
            aplicar_migraciones(conn, directorio_migraciones=dir_migraciones)
    finally:
        conn.close()


def test_sqlite_semilla_etiquetas_idempotente_supuesto_8_1_3(tmp_path: Path) -> None:
    """Verifica [@supuesto §8.1] carga idempotente de las 8 etiquetas semilla (#3)."""
    ruta_db = tmp_path / "semilla.db"
    inicializar_base_datos(ruta_db, cargar_semilla=True)

    esperados = {
        "oficina",
        "mercado",
        "medicina",
        "cafe",
        "almuerzo",
        "domicilio",
        "transporte",
        "servicios",
    }
    assert {slug for slug, _nombre in ETIQUETAS_SEMILLA} == esperados

    conn = abrir_conexion(ruta_db)
    try:
        filas = conn.execute("SELECT slug, nombre_visible, color FROM etiquetas").fetchall()
        assert len(filas) == 8
        assert {fila["slug"] for fila in filas} == esperados
        for fila in filas:
            assert fila["color"] in PALETA_COLORES_ETIQUETAS

        # Simular modificación manual de una etiqueta semilla (color y nombre_visible)
        conn.execute(
            "UPDATE etiquetas SET nombre_visible = ?, color = ? WHERE slug = ?",
            ("Café Especial", "#000000", "cafe"),
        )

        # Segunda ejecución: idempotente, no duplica ni sobrescribe cambios previos
        insertadas = cargar_etiquetas_semilla(conn)
        assert insertadas == 0

        filas_despues = conn.execute(
            "SELECT slug, nombre_visible, color FROM etiquetas ORDER BY slug"
        ).fetchall()
        assert len(filas_despues) == 8
        cafe = next(fila for fila in filas_despues if fila["slug"] == "cafe")
        assert cafe["nombre_visible"] == "Café Especial"
        assert cafe["color"] == "#000000"
    finally:
        conn.close()


def test_infrastructure_no_importa_presentation_ni_raices_composicion_3() -> None:
    """Verifica por AST que infrastructure/ respeta la matriz de dependencias (#3)."""
    infra_dir = Path(__file__).resolve().parents[2] / "src" / "finanzas_pwa" / "infrastructure"
    prohibidos = {
        "finanzas_pwa.presentation",
        "finanzas_pwa.main",
        "finanzas_pwa.cli",
        "fastapi",
        "pydantic",
        "uvicorn",
    }
    for archivo in sorted(infra_dir.glob("*.py")):
        arbol = ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                for alias in nodo.names:
                    assert alias.name.split(".")[0] not in prohibidos
                    assert alias.name not in prohibidos
            elif isinstance(nodo, ast.ImportFrom) and nodo.module is not None:
                assert nodo.module.split(".")[0] not in prohibidos
                for prohibido in prohibidos:
                    assert not (nodo.module == prohibido or nodo.module.startswith(f"{prohibido}."))


def test_sqlite_migracion_002_es_fijo_idempotente_y_preserva_registros_previos_20(
    tmp_path: Path,
) -> None:
    """Migra desde v1 a v2 añadiendo es_fijo, CHECK (0/1), idx_gastos_es_fijo y default 0 (#20)."""
    import shutil

    ruta_db = tmp_path / "upgrade.db"
    dir_v1 = tmp_path / "migs_v1"
    dir_v1.mkdir()
    migrations_reales = (
        Path(__file__).resolve().parents[2]
        / "src"
        / "finanzas_pwa"
        / "infrastructure"
        / "migrations"
    )
    shutil.copy(migrations_reales / "001_esquema_inicial.sql", dir_v1 / "001_esquema_inicial.sql")

    v1 = inicializar_base_datos(ruta_db, cargar_semilla=False, directorio_migraciones=dir_v1)
    assert v1 == 1

    conn = abrir_conexion(ruta_db)
    try:
        conn.execute(
            """
            INSERT INTO gastos (
                fecha, descripcion, monto_cop, categoria, beneficiario,
                pagado_por, metodo_pago, es_hormiga, notas,
                creado_por_id, actualizado_por_id, created_at, updated_at
            ) VALUES (
                '2026-12-01', 'Registro previo', 20000, 'Hogar', 'Hogar',
                'Compartido', 'Efectivo', 0, NULL,
                NULL, NULL, '2026-12-01T12:00:00Z', '2026-12-01T12:00:00Z'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO plantillas_rapidas (
                nombre, monto_sugerido_cop, categoria, beneficiario, metodo_pago, es_hormiga
            ) VALUES ('Plantilla previa', 10000, 'Hogar', 'Hogar', 'Efectivo', 0)
            """
        )
    finally:
        conn.close()

    dir_v2 = tmp_path / "migs_v2"
    dir_v2.mkdir()
    shutil.copy(migrations_reales / "001_esquema_inicial.sql", dir_v2 / "001_esquema_inicial.sql")
    shutil.copy(migrations_reales / "002_es_fijo.sql", dir_v2 / "002_es_fijo.sql")

    v2 = inicializar_base_datos(ruta_db, cargar_semilla=False, directorio_migraciones=dir_v2)
    assert v2 == 2
    assert inicializar_base_datos(ruta_db, cargar_semilla=False, directorio_migraciones=dir_v2) == 2

    conn = abrir_conexion(ruta_db)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
        cols_gastos = {
            row["name"] for row in conn.execute("PRAGMA table_info('gastos')").fetchall()
        }
        cols_plantillas = {
            row["name"]
            for row in conn.execute("PRAGMA table_info('plantillas_rapidas')").fetchall()
        }
        assert "es_fijo" in cols_gastos
        assert "es_fijo" in cols_plantillas

        assert conn.execute("SELECT es_fijo FROM gastos").fetchone()[0] == 0
        assert conn.execute("SELECT es_fijo FROM plantillas_rapidas").fetchone()[0] == 0

        idx = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' AND name = 'idx_gastos_es_fijo'"
        ).fetchone()
        assert idx is not None

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO gastos (
                    fecha, descripcion, monto_cop, categoria, beneficiario,
                    pagado_por, metodo_pago, es_hormiga, es_fijo, notas,
                    creado_por_id, actualizado_por_id, created_at, updated_at
                ) VALUES (
                    '2026-12-01', 'Invalido', 10000, 'Hogar', 'Hogar',
                    'Compartido', 'Efectivo', 0, 2, NULL,
                    NULL, NULL, '2026-12-01T12:00:00Z', '2026-12-01T12:00:00Z'
                )
                """
            )
    finally:
        conn.close()
