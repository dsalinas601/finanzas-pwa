"""Pruebas unitarias en memoria de AutenticarUsuario (#5)."""

from datetime import UTC, datetime, timedelta

import pytest

from finanzas_pwa.application import AutenticarUsuario
from finanzas_pwa.domain import (
    AutenticacionError,
    RateLimitError,
    Usuario,
    ValidacionDominioError,
)
from tests.application.dobles import (
    FakeLoginRateLimiter,
    FakePasswordHasher,
    FakeSessionTokenAdapter,
    InMemoryUsuarioRepository,
    RelojControlado,
)


def _crear_servicio(
    usuarios: tuple[Usuario, ...] = (),
) -> tuple[
    AutenticarUsuario,
    InMemoryUsuarioRepository,
    FakeSessionTokenAdapter,
    FakeLoginRateLimiter,
    RelojControlado,
]:
    hasher = FakePasswordHasher()
    repo = InMemoryUsuarioRepository(usuarios)
    tokens = FakeSessionTokenAdapter()
    reloj = RelojControlado(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
    rate_limiter = FakeLoginRateLimiter(reloj=reloj)
    servicio = AutenticarUsuario(repo, hasher, tokens, rate_limiter)
    return servicio, repo, tokens, rate_limiter, reloj


def test_autenticar_usuario_login_exitoso_reinicia_rate_limit_y_emite_token_5() -> None:
    """Verifica login válido, reinicio de fallos previos y emisión de token de sesión (#5)."""
    hasher = FakePasswordHasher()
    daniel = Usuario(
        id=1,
        username="daniel",
        nombre_visible="Daniel",
        password_hash=hasher.hashear("clave-segura"),
        activo=True,
    )
    servicio, _, tokens, rate_limiter, _ = _crear_servicio((daniel,))

    # 2 fallos previos no bloquean todavía y deben limpiarse tras un login exitoso.
    for _ in range(2):
        with pytest.raises(AutenticacionError):
            servicio.iniciar_sesion("Daniel", "incorrecta")
    assert not rate_limiter.esta_bloqueado("daniel")

    resultado = servicio.iniciar_sesion("  DANIEL  ", "clave-segura")

    assert resultado.usuario == daniel
    assert tokens.validar(resultado.token) == 1
    assert not rate_limiter.esta_bloqueado("daniel")

    # Tras el reinicio, 4 fallos adicionales siguen sin bloquear (contador volvió a 0).
    for _ in range(4):
        with pytest.raises(AutenticacionError):
            servicio.iniciar_sesion("daniel", "otra-mala")
    assert not rate_limiter.esta_bloqueado("daniel")


def test_autenticar_usuario_fuerza_bruta_lanza_rate_limit_error_tras_5_fallos_5() -> None:
    """Verifica bloqueo RateLimitError tras 5 fallos en 15 min sin afectar a otro usuario (#5)."""
    hasher = FakePasswordHasher()
    daniel = Usuario(
        id=1,
        username="daniel",
        nombre_visible="Daniel",
        password_hash=hasher.hashear("clave-daniel"),
    )
    lina = Usuario(
        id=2,
        username="lina",
        nombre_visible="Lina",
        password_hash=hasher.hashear("clave-lina"),
    )
    servicio, _, _, _, reloj = _crear_servicio((daniel, lina))

    for _ in range(5):
        with pytest.raises(AutenticacionError):
            servicio.iniciar_sesion("daniel", "mala")

    # El 6to intento (incluso con contraseña correcta) lanza RateLimitError antes de validar.
    with pytest.raises(RateLimitError) as exc_info:
        servicio.iniciar_sesion("daniel", "clave-daniel")
    assert exc_info.value.campo == "username"

    # Lina no se ve afectada por el bloqueo de Daniel.
    res_lina = servicio.iniciar_sesion("lina", "clave-lina")
    assert res_lina.usuario.username == "lina"

    # Al vencer la ventana de 15 minutos, Daniel puede autenticarse nuevamente.
    reloj.avanzar(timedelta(minutes=15, seconds=1))
    res_daniel = servicio.iniciar_sesion("daniel", "clave-daniel")
    assert res_daniel.usuario.username == "daniel"


def test_autenticar_usuario_rechaza_inactivo_inexistente_o_password_vacia_5() -> None:
    """Rechaza usuarios inactivos, inexistentes o contraseñas vacías registrando fallo (#5)."""
    hasher = FakePasswordHasher()
    inactivo = Usuario(
        id=3,
        username="inactivo",
        nombre_visible="Inactivo",
        password_hash=hasher.hashear("secreta"),
        activo=False,
    )
    servicio, _, _, rate_limiter, _ = _crear_servicio((inactivo,))

    with pytest.raises(AutenticacionError):
        servicio.iniciar_sesion("inactivo", "secreta")

    with pytest.raises(AutenticacionError):
        servicio.iniciar_sesion("fantasma", "cualquiera")

    with pytest.raises(AutenticacionError):
        servicio.iniciar_sesion("inactivo", "")

    # Acumular 5 fallos sobre usuario inactivo también dispara RateLimitError.
    for _ in range(3):
        with pytest.raises(AutenticacionError):
            servicio.iniciar_sesion("inactivo", "secreta")
    assert rate_limiter.esta_bloqueado("inactivo")


def test_autenticar_usuario_valida_tipos_y_username_vacio_5() -> None:
    """Rechaza username vacío o tipos no textuales con ValidacionDominioError (#5)."""
    servicio, _, _, _, _ = _crear_servicio()

    with pytest.raises(ValidacionDominioError) as exc_user:
        servicio.iniciar_sesion("   ", "clave")
    assert exc_user.value.campo == "username"

    with pytest.raises(ValidacionDominioError) as exc_pass:
        servicio.iniciar_sesion("daniel", None)  # type: ignore[arg-type]
    assert exc_pass.value.campo == "password"


def test_autenticar_usuario_validar_y_renovar_sesion_deslizante_5() -> None:
    """Valida token vigente, verifica usuario activo y emite token renovado (#5)."""
    hasher = FakePasswordHasher()
    daniel = Usuario(
        id=1,
        username="daniel",
        nombre_visible="Daniel",
        password_hash=hasher.hashear("clave-daniel"),
        activo=True,
    )
    inactivo = Usuario(
        id=2,
        username="lina",
        nombre_visible="Lina",
        password_hash=hasher.hashear("clave-lina"),
        activo=False,
    )
    servicio, _, tokens, _, _ = _crear_servicio((daniel, inactivo))

    login = servicio.iniciar_sesion("daniel", "clave-daniel")
    renovada = servicio.validar_y_renovar_sesion(login.token)

    assert renovada.usuario == daniel
    assert renovada.token != login.token
    assert tokens.validar(renovada.token) == 1

    # Token vacío o inválido / expirado falla con AutenticacionError.
    with pytest.raises(AutenticacionError):
        servicio.validar_y_renovar_sesion("")
    with pytest.raises(AutenticacionError):
        servicio.validar_y_renovar_sesion("token-invalido")

    tokens.revocar(renovada.token)
    with pytest.raises(AutenticacionError):
        servicio.validar_y_renovar_sesion(renovada.token)

    # Token perteneciente a usuario inactivo o eliminado en repositorio falla.
    token_inactivo = tokens.emitir(2)
    with pytest.raises(AutenticacionError):
        servicio.validar_y_renovar_sesion(token_inactivo)

    token_inexistente = tokens.emitir(99)
    with pytest.raises(AutenticacionError):
        servicio.validar_y_renovar_sesion(token_inexistente)


def test_autenticar_usuario_fallo_al_renovar_token_lanza_autenticacion_error_5() -> None:
    """Lanza AutenticacionError si SessionTokenPort retorna None al renovar (#5)."""

    class _SessionSinRenovacion(FakeSessionTokenAdapter):
        def renovar(self, token: str) -> str | None:
            return None

    hasher = FakePasswordHasher()
    daniel = Usuario(
        id=1,
        username="daniel",
        nombre_visible="Daniel",
        password_hash=hasher.hashear("clave"),
    )
    repo = InMemoryUsuarioRepository((daniel,))
    tokens = _SessionSinRenovacion()
    servicio = AutenticarUsuario(repo, hasher, tokens, FakeLoginRateLimiter())

    token = tokens.emitir(1)
    with pytest.raises(AutenticacionError):
        servicio.validar_y_renovar_sesion(token)
