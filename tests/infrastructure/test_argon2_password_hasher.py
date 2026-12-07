"""Pruebas unitarias y contract tests de Argon2PasswordHasher (#4)."""

import inspect

import argon2
import pytest

from finanzas_pwa.application.puertos import PasswordHasherPort
from finanzas_pwa.infrastructure.argon2_password_hasher import (
    DEFAULT_ARGON2_ENCODING,
    DEFAULT_ARGON2_HASH_LEN,
    DEFAULT_ARGON2_MEMORY_COST,
    DEFAULT_ARGON2_PARALLELISM,
    DEFAULT_ARGON2_SALT_LEN,
    DEFAULT_ARGON2_TIME_COST,
    Argon2PasswordHasher,
    construir_parametros_argon2,
)


def test_argon2_contract_parametros_contra_inspect_signature_4() -> None:
    """Verifica sin mocks que el constructor puro coincide con argon2.PasswordHasher (#4)."""
    parametros_defecto = construir_parametros_argon2()
    parametros_custom = construir_parametros_argon2(
        time_cost=2,
        memory_cost=16384,
        parallelism=2,
        hash_len=32,
        salt_len=16,
        encoding="utf-8",
        tipo=argon2.Type.ID,
    )

    firma = inspect.signature(argon2.PasswordHasher)
    firma_hash = inspect.signature(argon2.PasswordHasher.hash)
    firma_verify = inspect.signature(argon2.PasswordHasher.verify)

    for parametros in (parametros_defecto, parametros_custom):
        assert set(parametros).issubset(set(firma.parameters))
        bound = firma.bind(**parametros)
        bound.apply_defaults()
        hasher_real = argon2.PasswordHasher(**parametros)
        hash_real = hasher_real.hash("ClaveContrato2026!")
        assert hash_real.startswith("$argon2id$")
        assert hasher_real.verify(hash_real, "ClaveContrato2026!") is True

    assert "password" in firma_hash.parameters
    assert {"hash", "password"}.issubset(set(firma_verify.parameters))
    assert parametros_defecto == {
        "time_cost": DEFAULT_ARGON2_TIME_COST,
        "memory_cost": DEFAULT_ARGON2_MEMORY_COST,
        "parallelism": DEFAULT_ARGON2_PARALLELISM,
        "hash_len": DEFAULT_ARGON2_HASH_LEN,
        "salt_len": DEFAULT_ARGON2_SALT_LEN,
        "encoding": DEFAULT_ARGON2_ENCODING,
        "type": argon2.Type.ID,
    }


def test_argon2_hashear_usa_argon2id_salt_aleatorio_y_verifica_valido_4() -> None:
    """Verifica hashing Argon2id con salt aleatorio y verificación exitosa (#4)."""
    hasher: PasswordHasherPort = Argon2PasswordHasher()
    clave = "ClaveSeguraFamilia#2026"

    hash_1 = hasher.hashear(clave)
    hash_2 = hasher.hashear(clave)

    assert hash_1 != clave
    assert hash_2 != clave
    assert hash_1 != hash_2
    assert hash_1.startswith("$argon2id$")
    assert hash_2.startswith("$argon2id$")
    assert hasher.verificar(hash_1, clave) is True
    assert hasher.verificar(hash_2, clave) is True


def test_argon2_verificar_captura_verify_mismatch_y_hash_malformado_4() -> None:
    """Verifica captura de VerifyMismatchError e InvalidHashError retornando False (#4)."""
    hasher = Argon2PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)
    hash_generado = hasher.hashear("MiClaveCorrecta!")

    assert hasher.verificar(hash_generado, "MiClaveIncorrecta!") is False
    assert hasher.verificar("hash-corrupto-sin-formato-argon2", "MiClaveCorrecta!") is False
    assert hasher.verificar("", "MiClaveCorrecta!") is False
    assert hasher.verificar(hash_generado, "") is False
    assert hasher.parametros["type"] is argon2.Type.ID


def test_argon2_rechaza_parametros_o_contrasena_invalidos_4() -> None:
    """Verifica validación estricta de parámetros del constructor puro y contraseña vacía (#4)."""
    hasher = Argon2PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1)

    with pytest.raises(ValueError, match="vacía"):
        hasher.hashear("")

    with pytest.raises(ValueError, match="time_cost"):
        construir_parametros_argon2(time_cost=0)

    with pytest.raises(ValueError, match="time_cost"):
        construir_parametros_argon2(time_cost=True)

    with pytest.raises(ValueError, match="memory_cost"):
        construir_parametros_argon2(memory_cost=4)

    with pytest.raises(ValueError, match="parallelism"):
        construir_parametros_argon2(parallelism=0)

    with pytest.raises(ValueError, match="hash_len"):
        construir_parametros_argon2(hash_len=2)

    with pytest.raises(ValueError, match="salt_len"):
        construir_parametros_argon2(salt_len=4)

    with pytest.raises(ValueError, match="encoding"):
        construir_parametros_argon2(encoding="   ")

    with pytest.raises(ValueError, match="Argon2id"):
        construir_parametros_argon2(tipo=argon2.Type.I)
