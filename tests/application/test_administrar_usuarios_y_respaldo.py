"""Pruebas unitarias en memoria de AdministrarUsuarios y RespaldarBaseDatos (#5)."""

from datetime import UTC, datetime

import pytest

from finanzas_pwa.application import AdministrarUsuarios, RespaldarBaseDatos
from finanzas_pwa.domain import ConflictoError, NoEncontradoError, ValidacionDominioError
from tests.application.dobles import (
    FakeDatabaseBackup,
    FakePasswordHasher,
    InMemoryUsuarioRepository,
    RelojControlado,
)


def test_administrar_usuarios_crear_hashea_y_rechaza_duplicado_o_invalido_5() -> None:
    """Crea usuarios con hash seguro y valida username único y contraseña no vacía (#5)."""
    repo = InMemoryUsuarioRepository()
    hasher = FakePasswordHasher()
    servicio = AdministrarUsuarios(repo, hasher)

    daniel = servicio.crear_usuario(
        username="  Daniel  ",
        nombre_visible="  Daniel Pérez  ",
        password="mi-clave-segura",
    )

    assert daniel.id == 1
    assert daniel.username == "daniel"
    assert daniel.nombre_visible == "Daniel Pérez"
    assert daniel.password_hash != "mi-clave-segura"
    assert hasher.verificar(daniel.password_hash, "mi-clave-segura") is True
    assert servicio.listar_usuarios() == (daniel,)

    # Duplicado lanza ConflictoError.
    with pytest.raises(ConflictoError) as exc_dup:
        servicio.crear_usuario(
            username="DANIEL",
            nombre_visible="Otro Daniel",
            password="otra-clave",
        )
    assert exc_dup.value.campo == "username"

    # Contraseña vacía o solo espacios lanza ValidacionDominioError.
    with pytest.raises(ValidacionDominioError) as exc_pass:
        servicio.crear_usuario(
            username="lina",
            nombre_visible="Lina",
            password="   ",
        )
    assert exc_pass.value.campo == "password"

    # Username vacío o inválido lanza ValidacionDominioError.
    with pytest.raises(ValidacionDominioError) as exc_user:
        servicio.crear_usuario(
            username=" ",
            nombre_visible="Lina",
            password="clave",
        )
    assert exc_user.value.campo == "username"


def test_administrar_usuarios_cambiar_password_y_no_encontrado_5() -> None:
    """Actualiza el hash de un usuario existente y lanza NoEncontradoError si no existe (#5)."""
    repo = InMemoryUsuarioRepository()
    hasher = FakePasswordHasher()
    servicio = AdministrarUsuarios(repo, hasher)

    creado = servicio.crear_usuario(
        username="lina",
        nombre_visible="Lina",
        password="clave-inicial",
    )
    actualizado = servicio.cambiar_password(username="LINA", nueva_password="nueva-clave-con-esp ")

    assert actualizado.id == creado.id
    assert actualizado.password_hash != creado.password_hash
    assert hasher.verificar(actualizado.password_hash, "nueva-clave-con-esp ") is True
    assert hasher.verificar(actualizado.password_hash, "clave-inicial") is False

    with pytest.raises(NoEncontradoError) as exc_no:
        servicio.cambiar_password(username="inexistente", nueva_password="clave")
    assert exc_no.value.campo == "username"

    with pytest.raises(ValidacionDominioError) as exc_vacia:
        servicio.cambiar_password(username="lina", nueva_password="")
    assert exc_vacia.value.campo == "password"


def test_respaldar_base_datos_delega_en_database_backup_port_5() -> None:
    """Delega en DatabaseBackupPort con reloj UTC inyectado y retorna la ruta generada (#5)."""
    backup_double = FakeDatabaseBackup()
    reloj = RelojControlado(datetime(2026, 12, 7, 15, 30, 45, tzinfo=UTC))
    servicio = RespaldarBaseDatos(backup_double, reloj_utc=reloj)

    ruta = servicio.ejecutar("  ./data/backups  ")

    assert ruta == "./data/backups/finanzas_20261207_153045.db"
    assert backup_double.llamadas == [("./data/backups", reloj())]

    with pytest.raises(ValidacionDominioError) as exc_dest:
        servicio.ejecutar("   ")
    assert exc_dest.value.campo == "directorio_destino"


def test_reloj_utc_por_defecto_y_reloj_naive_en_application_5() -> None:
    """Verifica el reloj UTC por defecto y el rechazo de relojes naive en servicios (#5)."""
    backup_double = FakeDatabaseBackup()
    servicio_default = RespaldarBaseDatos(backup_double)

    ruta = servicio_default.ejecutar("./data/backups")
    assert ruta.startswith("./data/backups/finanzas_")
    assert backup_double.llamadas[0][1] is not None
    assert backup_double.llamadas[0][1].tzinfo is not None

    servicio_naive = RespaldarBaseDatos(
        backup_double,
        reloj_utc=lambda: datetime(2026, 12, 7, 15, 0),
    )
    with pytest.raises(ValidacionDominioError) as exc_naive:
        servicio_naive.ejecutar("./data/backups")
    assert exc_naive.value.campo == "reloj_utc"
