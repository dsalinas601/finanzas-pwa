"""Gestión de conexiones SQLite (WAL, foreign_keys), migraciones y semilla idempotente."""

import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from finanzas_pwa.domain import PALETA_COLORES_ETIQUETAS

DIRECTORIO_MIGRACIONES_POR_DEFECTO = Path(__file__).resolve().parent / "migrations"
_PATRON_MIGRACION = re.compile(r"^(\d{3,})_[a-z0-9_]+\.sql$")

# [@supuesto §8.1] Lista semilla inicial asumida para arranque de la aplicación.
ETIQUETAS_SEMILLA: tuple[tuple[str, str], ...] = (
    ("oficina", "Oficina"),
    ("mercado", "Mercado"),
    ("medicina", "Medicina"),
    ("cafe", "Café"),
    ("almuerzo", "Almuerzo"),
    ("domicilio", "Domicilio"),
    ("transporte", "Transporte"),
    ("servicios", "Servicios"),
)


def abrir_conexion(ruta_db: str | Path) -> sqlite3.Connection:
    """Abre una conexión SQLite activando foreign_keys, WAL y control transaccional explícito."""
    ruta = Path(ruta_db)
    if str(ruta_db) != ":memory:":
        ruta.parent.mkdir(parents=True, exist_ok=True)

    # isolation_level=None permite manejar BEGIN/COMMIT/ROLLBACK explícitamente sin commits ocultos.
    conexion = sqlite3.connect(str(ruta), isolation_level=None)
    conexion.row_factory = sqlite3.Row
    conexion.execute("PRAGMA foreign_keys = ON;")
    conexion.execute("PRAGMA journal_mode = WAL;")
    conexion.execute("PRAGMA busy_timeout = 5000;")
    return conexion


@contextmanager
def transaccion(conexion: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Ejecuta un bloque dentro de una única transacción SQLite con ROLLBACK ante error."""
    conexion.execute("BEGIN IMMEDIATE;")
    try:
        yield conexion
    except BaseException:
        if conexion.in_transaction:
            conexion.execute("ROLLBACK;")
        raise
    else:
        conexion.execute("COMMIT;")


def _dividir_sentencias_sql(contenido_sql: str) -> tuple[str, ...]:
    """Divide un archivo SQL en sentencias completas ejecutables dentro de una transacción."""
    sentencias: list[str] = []
    acumulador: list[str] = []
    for linea in contenido_sql.splitlines():
        linea_sin_espacios = linea.strip()
        if not acumulador and (not linea_sin_espacios or linea_sin_espacios.startswith("--")):
            continue
        acumulador.append(linea)
        candidata = "\n".join(acumulador)
        if sqlite3.complete_statement(candidata):
            sentencia_limpia = candidata.strip()
            if sentencia_limpia:
                sentencias.append(sentencia_limpia)
            acumulador = []
    if acumulador:
        remanente = "\n".join(acumulador).strip()
        if remanente:
            sentencias.append(remanente)
    return tuple(sentencias)


def _listar_migraciones(directorio: Path) -> tuple[tuple[int, Path], ...]:
    """Descubre y ordena los scripts SQL numerados NNN_<descripcion>.sql."""
    encontradas: list[tuple[int, Path]] = []
    for archivo in sorted(directorio.glob("*.sql")):
        coincidencia = _PATRON_MIGRACION.fullmatch(archivo.name)
        if coincidencia is None:
            raise ValueError(
                f"Nombre de archivo de migración inválido '{archivo.name}'. "
                "Debe seguir el patrón NNN_<descripcion>.sql."
            )
        version = int(coincidencia.group(1))
        encontradas.append((version, archivo))
    encontradas.sort(key=lambda item: item[0])
    return tuple(encontradas)


def aplicar_migraciones(
    conexion: sqlite3.Connection,
    *,
    directorio_migraciones: Path | None = None,
) -> int:
    """Aplica de forma idempotente migraciones SQL pendientes vía PRAGMA user_version."""
    directorio = (
        DIRECTORIO_MIGRACIONES_POR_DEFECTO
        if directorio_migraciones is None
        else directorio_migraciones
    )
    version_actual = int(conexion.execute("PRAGMA user_version;").fetchone()[0])

    for version, archivo in _listar_migraciones(directorio):
        if version <= version_actual:
            continue
        sentencias = _dividir_sentencias_sql(archivo.read_text(encoding="utf-8"))
        with transaccion(conexion):
            for sentencia in sentencias:
                conexion.execute(sentencia)
            conexion.execute(f"PRAGMA user_version = {version};")
        version_actual = version

    return version_actual


def cargar_etiquetas_semilla(conexion: sqlite3.Connection) -> int:
    """Inserta de forma idempotente las 8 etiquetas semilla (@supuesto §8.1) sin sobrescribir."""
    insertadas = 0
    with transaccion(conexion):
        for indice, (slug, nombre_visible) in enumerate(ETIQUETAS_SEMILLA):
            color = PALETA_COLORES_ETIQUETAS[indice % len(PALETA_COLORES_ETIQUETAS)]
            cursor = conexion.execute(
                """
                INSERT OR IGNORE INTO etiquetas (slug, nombre_visible, color)
                VALUES (?, ?, ?)
                """,
                (slug, nombre_visible, color),
            )
            if cursor.rowcount > 0:
                insertadas += cursor.rowcount
    return insertadas


def inicializar_base_datos(
    ruta_db: str | Path,
    *,
    cargar_semilla: bool = True,
    directorio_migraciones: Path | None = None,
) -> int:
    """Abre la base SQLite, aplica migraciones pendientes y opcionalmente carga la semilla."""
    conexion = abrir_conexion(ruta_db)
    try:
        version = aplicar_migraciones(
            conexion,
            directorio_migraciones=directorio_migraciones,
        )
        if cargar_semilla:
            cargar_etiquetas_semilla(conexion)
        return version
    finally:
        conexion.close()
