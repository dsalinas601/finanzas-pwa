"""Pruebas unitarias y contract tests de SignedCookieSessionAdapter (#4)."""

import inspect
from datetime import UTC, datetime, timedelta

import itsdangerous
import pytest

from finanzas_pwa.application.puertos import SessionTokenPort
from finanzas_pwa.infrastructure.signed_cookie_session import (
    DEFAULT_SESSION_DAYS,
    DEFAULT_SESSION_SALT,
    SEGUNDOS_POR_DIA,
    SignedCookieSessionAdapter,
    construir_parametros_serializer,
)

SECRET_KEY_VALIDA = "clave-secreta-super-segura-finanzas-pwa-2026!"
OTRA_SECRET_KEY = "otra-clave-secreta-completamente-distinta-2026!"


class _RelojControlado:
    """Reloj UTC mutable para pruebas deterministas de expiración y renovación."""

    def __init__(self, inicial: datetime) -> None:
        self.actual = inicial

    def __call__(self) -> datetime:
        return self.actual

    def avanzar(self, delta: timedelta) -> None:
        self.actual = self.actual + delta


def test_signed_cookie_contract_parametros_contra_inspect_signature_4() -> None:
    """Verifica sin mocks que el constructor puro coincide con URLSafeTimedSerializer (#4)."""
    params_basicos = construir_parametros_serializer(SECRET_KEY_VALIDA)
    reloj = _RelojControlado(datetime(2026, 12, 7, 12, 0, 0, tzinfo=UTC))
    adapter_con_reloj = SignedCookieSessionAdapter(
        SECRET_KEY_VALIDA,
        session_days=15,
        reloj_utc=reloj,
    )
    params_con_signer = adapter_con_reloj.parametros

    firma = inspect.signature(itsdangerous.URLSafeTimedSerializer)
    firma_dumps = inspect.signature(itsdangerous.URLSafeTimedSerializer.dumps)
    firma_loads = inspect.signature(itsdangerous.URLSafeTimedSerializer.loads)

    for parametros in (params_basicos, params_con_signer):
        assert set(parametros).issubset(set(firma.parameters))
        bound = firma.bind(**parametros)
        bound.apply_defaults()
        serializer_real = itsdangerous.URLSafeTimedSerializer(**parametros)
        token = serializer_real.dumps({"uid": 7})
        cargado = serializer_real.loads(token, max_age=SEGUNDOS_POR_DIA)
        assert cargado == {"uid": 7}

    assert {"obj", "salt"}.issubset(set(firma_dumps.parameters))
    assert {"s", "max_age", "return_timestamp", "salt"}.issubset(set(firma_loads.parameters))
    assert params_basicos == {
        "secret_key": SECRET_KEY_VALIDA,
        "salt": DEFAULT_SESSION_SALT,
    }


def test_signed_cookie_emitir_y_validar_con_reloj_real_4() -> None:
    """Verifica emisión y validación real de token firmado con session_days=30 (#4)."""
    adapter: SessionTokenPort = SignedCookieSessionAdapter(
        SECRET_KEY_VALIDA,
        session_days=DEFAULT_SESSION_DAYS,
    )
    assert isinstance(adapter, SignedCookieSessionAdapter)
    assert adapter.session_days == 30
    assert adapter.max_age_seconds == 30 * SEGUNDOS_POR_DIA
    assert adapter.parametros == {
        "secret_key": SECRET_KEY_VALIDA,
        "salt": DEFAULT_SESSION_SALT,
    }

    token = adapter.emitir(1)
    assert isinstance(token, str)
    assert len(token) > 10
    assert adapter.validar(token) == 1


def test_signed_cookie_captura_bad_signature_y_payload_invalido_4() -> None:
    """Verifica captura de BadSignature, clave distinta, salt distinto y payloads corruptos (#4)."""
    adapter = SignedCookieSessionAdapter(SECRET_KEY_VALIDA, session_days=30)
    otro_adapter_clave = SignedCookieSessionAdapter(OTRA_SECRET_KEY, session_days=30)
    otro_adapter_salt = SignedCookieSessionAdapter(
        SECRET_KEY_VALIDA,
        session_days=30,
        salt="finanzas_pwa.otro.salt",
    )

    token_valido = adapter.emitir(1)
    token_adulterado = token_valido[:-2] + ("AA" if not token_valido.endswith("AA") else "BB")

    assert adapter.validar(token_adulterado) is None
    assert adapter.validar("no-es-un-token-valido") is None
    assert adapter.validar("") is None
    assert otro_adapter_clave.validar(token_valido) is None
    assert otro_adapter_salt.validar(token_valido) is None

    # Token firmado válidamente con la misma clave/salt pero estructura de payload inesperada
    serializer_directo = itsdangerous.URLSafeTimedSerializer(
        secret_key=SECRET_KEY_VALIDA,
        salt=DEFAULT_SESSION_SALT,
    )
    assert adapter.validar(serializer_directo.dumps("texto")) is None
    assert adapter.validar(serializer_directo.dumps({"uid": True})) is None
    assert adapter.validar(serializer_directo.dumps({"uid": 0})) is None
    assert adapter.validar(serializer_directo.dumps({"otro": 1})) is None


def test_signed_cookie_captura_signature_expired_y_soporta_renovacion_deslizante_4() -> None:
    """Verifica expiración real (SignatureExpired) y renovación deslizante de sesión (#4)."""
    reloj = _RelojControlado(datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC))
    adapter = SignedCookieSessionAdapter(
        SECRET_KEY_VALIDA,
        session_days=30,
        reloj_utc=reloj,
    )

    token_inicial = adapter.emitir(1)
    assert adapter.validar(token_inicial) == 1

    # Tras 10 días de actividad, el usuario renueva la sesión (deslizante)
    reloj.avanzar(timedelta(days=10))
    token_renovado = adapter.renovar(token_inicial)
    assert token_renovado is not None
    assert token_renovado != token_inicial
    assert adapter.validar(token_renovado) == 1

    # Al día 30 + 1 segundo desde la emisión inicial, token_inicial expira pero
    # token_renovado sigue vigente por renovación deslizante
    reloj.avanzar(timedelta(days=20, seconds=1))
    assert adapter.validar(token_inicial) is None
    assert adapter.renovar(token_inicial) is None
    assert adapter.validar(token_renovado) == 1

    # Al superar 30 días desde la renovación (día 40 + 1 segundo), token_renovado también expira
    reloj.avanzar(timedelta(days=10))
    assert adapter.validar(token_renovado) is None
    assert adapter.renovar(token_renovado) is None
    assert adapter.renovar("token-adulterado") is None


def test_signed_cookie_rechaza_configuracion_o_usuario_invalido_4() -> None:
    """Verifica validaciones de SECRET_KEY, salt, session_days y usuario_id (#4)."""
    with pytest.raises(ValueError, match="SECRET_KEY"):
        construir_parametros_serializer("corta-menor-a-32")

    with pytest.raises(ValueError, match="salt"):
        construir_parametros_serializer(SECRET_KEY_VALIDA, salt="   ")

    with pytest.raises(ValueError, match="session_days"):
        SignedCookieSessionAdapter(SECRET_KEY_VALIDA, session_days=0)

    with pytest.raises(ValueError, match="session_days"):
        SignedCookieSessionAdapter(SECRET_KEY_VALIDA, session_days=True)

    adapter = SignedCookieSessionAdapter(SECRET_KEY_VALIDA, session_days=7)
    with pytest.raises(ValueError, match="usuario_id"):
        adapter.emitir(0)

    with pytest.raises(ValueError, match="usuario_id"):
        adapter.emitir(True)
