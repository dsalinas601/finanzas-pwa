"""Raíz de composición CLI local de finanzas_pwa (``python -m finanzas_pwa.cli``).

Orquesta únicamente parseo de argumentos, entrada oculta de contraseñas vía ``getpass``,
cableado de adaptadores de infraestructura y delegación en servicios de aplicación.
"""

import argparse
import getpass
import sys
from collections.abc import Callable, Mapping, Sequence
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from typing import TextIO

from finanzas_pwa.application import AdministrarUsuarios, RespaldarBaseDatos
from finanzas_pwa.config import ConfiguracionCli, ConfiguracionError, cargar_configuracion_cli
from finanzas_pwa.domain import DominioError
from finanzas_pwa.infrastructure import (
    Argon2PasswordHasher,
    JsonEventLogger,
    SqliteDatabaseBackup,
    SqliteUsuarioRepository,
    inicializar_base_datos,
)

LectorPassword = Callable[[str], str]
RelojUtc = Callable[[], datetime]


class ErrorEntradaCli(ValueError):
    """Error de entrada interactiva en terminal (contraseña vacía o confirmación distinta)."""


def construir_parser() -> argparse.ArgumentParser:
    """Construye el parser CLI con los comandos locales de administración."""
    parser = argparse.ArgumentParser(
        prog="python -m finanzas_pwa.cli",
        description="CLI local de administración para usuarios y respaldos de finanzas_pwa.",
    )
    subparsers = parser.add_subparsers(dest="comando", required=True)

    parser_crear = subparsers.add_parser(
        "crear-usuario",
        help="Crea un usuario local solicitando su contraseña oculta por terminal.",
    )
    parser_crear.add_argument(
        "username",
        help="Nombre de usuario único (minúsculas, letras, dígitos, '.', '_' o '-').",
    )
    parser_crear.add_argument(
        "--nombre",
        required=True,
        help="Nombre visible del usuario (por ejemplo, 'Daniel' o 'Lina').",
    )

    parser_cambiar = subparsers.add_parser(
        "cambiar-password",
        help="Actualiza la contraseña de un usuario existente solicitándola por terminal.",
    )
    parser_cambiar.add_argument(
        "username",
        help="Nombre de usuario cuya contraseña se actualizará.",
    )

    subparsers.add_parser(
        "backup",
        help="Crea un respaldo consistente de la base de datos SQLite en ./data/backups/.",
    )
    return parser


def ensamblar_password_hasher_cli() -> Argon2PasswordHasher:
    """Ensambla el adaptador Argon2PasswordHasher usado por los comandos CLI."""
    return Argon2PasswordHasher()


def ensamblar_servicio_usuarios_cli(ruta_db: Path) -> AdministrarUsuarios:
    """Ensambla AdministrarUsuarios sobre SQLite y Argon2id sin lógica de negocio."""
    return AdministrarUsuarios(
        usuario_repo=SqliteUsuarioRepository(ruta_db),
        password_hasher=ensamblar_password_hasher_cli(),
    )


def _solicitar_password_confirmada(
    *,
    prompt_principal: str,
    prompt_confirmacion: str,
    lector_password: LectorPassword,
) -> str:
    """Solicita una contraseña oculta con confirmación sin imprimir ni almacenar en entorno."""
    password = lector_password(prompt_principal)
    if not password.strip():
        raise ErrorEntradaCli("La contraseña es obligatoria y no puede estar vacía.")
    confirmacion = lector_password(prompt_confirmacion)
    if password != confirmacion:
        raise ErrorEntradaCli("Las contraseñas ingresadas no coinciden.")
    return password


def _ejecutar_crear_usuario(
    *,
    config: ConfiguracionCli,
    username: str,
    nombre_visible: str,
    lector_password: LectorPassword,
    stdout: TextIO,
) -> int:
    password = _solicitar_password_confirmada(
        prompt_principal=f"Contraseña para '{username}': ",
        prompt_confirmacion=f"Confirme la contraseña para '{username}': ",
        lector_password=lector_password,
    )
    inicializar_base_datos(config.database_path)
    servicio = ensamblar_servicio_usuarios_cli(config.database_path)
    usuario = servicio.crear_usuario(
        username=username,
        nombre_visible=nombre_visible,
        password=password,
    )
    stdout.write(f"Usuario '{usuario.username}' ({usuario.nombre_visible}) creado correctamente.\n")
    stdout.flush()
    return 0


def _ejecutar_cambiar_password(
    *,
    config: ConfiguracionCli,
    username: str,
    lector_password: LectorPassword,
    stdout: TextIO,
) -> int:
    nueva_password = _solicitar_password_confirmada(
        prompt_principal=f"Nueva contraseña para '{username}': ",
        prompt_confirmacion=f"Confirme la nueva contraseña para '{username}': ",
        lector_password=lector_password,
    )
    inicializar_base_datos(config.database_path)
    servicio = ensamblar_servicio_usuarios_cli(config.database_path)
    usuario = servicio.cambiar_password(username=username, nueva_password=nueva_password)
    stdout.write(f"Contraseña actualizada correctamente para el usuario '{usuario.username}'.\n")
    stdout.flush()
    return 0


def _ejecutar_backup(
    *,
    config: ConfiguracionCli,
    stdout: TextIO,
    reloj_utc: RelojUtc | None,
) -> int:
    adaptador_backup = SqliteDatabaseBackup(config.database_path, reloj_utc=reloj_utc)
    servicio_backup = RespaldarBaseDatos(adaptador_backup, reloj_utc=reloj_utc)
    ruta_respaldo = servicio_backup.ejecutar(str(config.directorio_backups))

    logger = JsonEventLogger(
        nivel_minimo=config.log_level,
        stream=stdout,
        reloj_utc=reloj_utc,
    )
    logger.registrar(
        "backup_creado",
        detalles={
            "archivo": Path(ruta_respaldo).name,
            "ruta": ruta_respaldo,
        },
    )
    return 0


def ejecutar_cli(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    lector_password: LectorPassword = getpass.getpass,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    reloj_utc: RelojUtc | None = None,
) -> int:
    """Parsea argumentos, carga configuración CLI y delega en el caso de uso correspondiente."""
    salida = sys.stdout if stdout is None else stdout
    errores = sys.stderr if stderr is None else stderr
    parser = construir_parser()

    try:
        with redirect_stdout(salida), redirect_stderr(errores):
            args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as salida_parser:
        codigo = salida_parser.code
        return int(codigo) if isinstance(codigo, int) else 1

    try:
        config = cargar_configuracion_cli(env)
        comando = str(args.comando)
        if comando == "crear-usuario":
            return _ejecutar_crear_usuario(
                config=config,
                username=str(args.username),
                nombre_visible=str(args.nombre),
                lector_password=lector_password,
                stdout=salida,
            )
        if comando == "cambiar-password":
            return _ejecutar_cambiar_password(
                config=config,
                username=str(args.username),
                lector_password=lector_password,
                stdout=salida,
            )
        return _ejecutar_backup(
            config=config,
            stdout=salida,
            reloj_utc=reloj_utc,
        )
    except (ConfiguracionError, DominioError, ErrorEntradaCli) as err:
        errores.write(f"Error: {err}\n")
        errores.flush()
        return 1
    except (KeyboardInterrupt, EOFError):
        errores.write("Error: Operación cancelada durante la lectura de la contraseña.\n")
        errores.flush()
        return 1


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada estándar para invocación como módulo o script."""
    return ejecutar_cli(argv)


if __name__ == "__main__":
    raise SystemExit(main())
