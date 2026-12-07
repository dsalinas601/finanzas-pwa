"""Caso de uso AdministrarUsuarios: alta de cuentas y cambio de contraseña seguro."""

from finanzas_pwa.application.puertos import PasswordHasherPort, UsuarioRepositoryPort
from finanzas_pwa.domain import (
    MAX_LONGITUD_NOMBRE_USUARIO,
    ConflictoError,
    NoEncontradoError,
    Usuario,
    ValidacionDominioError,
    validar_booleano,
    validar_texto_requerido,
    validar_username,
)


def _validar_password_no_vacia(password: str, *, campo: str = "password") -> str:
    """Valida que la contraseña sea texto no vacío preservando todos sus caracteres."""
    if not isinstance(password, str) or not password.strip():
        raise ValidacionDominioError(
            "La contraseña es obligatoria y no puede estar vacía.",
            campo=campo,
        )
    return password


class AdministrarUsuarios:
    """Orquesta alta de usuarios con hashing seguro y actualización de contraseñas."""

    def __init__(
        self,
        usuario_repo: UsuarioRepositoryPort,
        password_hasher: PasswordHasherPort,
    ) -> None:
        self._usuario_repo = usuario_repo
        self._password_hasher = password_hasher

    def crear_usuario(
        self,
        *,
        username: str,
        nombre_visible: str,
        password: str,
        activo: bool = True,
    ) -> Usuario:
        """Crea un usuario validando username único y almacenando únicamente su hash seguro."""
        username_limpio = validar_username(username, campo="username")
        nombre_limpio = validar_texto_requerido(
            nombre_visible,
            campo="nombre_visible",
            max_longitud=MAX_LONGITUD_NOMBRE_USUARIO,
        )
        password_valida = _validar_password_no_vacia(password, campo="password")
        activo_valido = validar_booleano(activo, campo="activo")

        existente = self._usuario_repo.obtener_por_username(username_limpio)
        if existente is not None:
            raise ConflictoError(
                f"Ya existe un usuario con el nombre '{username_limpio}'.",
                campo="username",
            )

        password_hash = self._password_hasher.hashear(password_valida)
        nuevo_usuario = Usuario(
            username=username_limpio,
            nombre_visible=nombre_limpio,
            password_hash=password_hash,
            activo=activo_valido,
        )
        return self._usuario_repo.crear(nuevo_usuario)

    def cambiar_password(self, *, username: str, nueva_password: str) -> Usuario:
        """Actualiza el hash de contraseña de un usuario existente o lanza NoEncontradoError."""
        username_limpio = validar_username(username, campo="username")
        password_valida = _validar_password_no_vacia(nueva_password, campo="password")

        existente = self._usuario_repo.obtener_por_username(username_limpio)
        if existente is None or existente.id is None:
            raise NoEncontradoError(
                f"El usuario '{username_limpio}' no existe.",
                campo="username",
            )

        nuevo_hash = self._password_hasher.hashear(password_valida)
        return self._usuario_repo.actualizar_password_hash(existente.id, nuevo_hash)

    def listar_usuarios(self) -> tuple[Usuario, ...]:
        """Lista todos los usuarios registrados."""
        return self._usuario_repo.listar()
