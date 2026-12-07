"""Adaptador criptográfico Argon2id para PasswordHasherPort (argon2-cffi==25.1.0)."""

from typing import TypedDict

import argon2
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

DEFAULT_ARGON2_TIME_COST = 3
DEFAULT_ARGON2_MEMORY_COST = 65536
DEFAULT_ARGON2_PARALLELISM = 4
DEFAULT_ARGON2_HASH_LEN = 32
DEFAULT_ARGON2_SALT_LEN = 16
DEFAULT_ARGON2_ENCODING = "utf-8"
DEFAULT_ARGON2_TYPE: argon2.Type = argon2.Type.ID


class Argon2HasherParams(TypedDict):
    """Parámetros tipados para construir argon2.PasswordHasher según contrato verificado."""

    time_cost: int
    memory_cost: int
    parallelism: int
    hash_len: int
    salt_len: int
    encoding: str
    type: argon2.Type


def _validar_entero_minimo(valor: int, *, nombre: str, minimo: int) -> int:
    """Valida que un parámetro numérico sea un entero estricto mayor o igual al mínimo."""
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < minimo:
        raise ValueError(f"El parámetro '{nombre}' debe ser un entero >= {minimo}.")
    return valor


def construir_parametros_argon2(
    *,
    time_cost: int = DEFAULT_ARGON2_TIME_COST,
    memory_cost: int = DEFAULT_ARGON2_MEMORY_COST,
    parallelism: int = DEFAULT_ARGON2_PARALLELISM,
    hash_len: int = DEFAULT_ARGON2_HASH_LEN,
    salt_len: int = DEFAULT_ARGON2_SALT_LEN,
    encoding: str = DEFAULT_ARGON2_ENCODING,
    tipo: argon2.Type = DEFAULT_ARGON2_TYPE,
) -> Argon2HasherParams:
    """Construye y valida de forma pura los argumentos de argon2.PasswordHasher."""
    time_cost_val = _validar_entero_minimo(time_cost, nombre="time_cost", minimo=1)
    memory_cost_val = _validar_entero_minimo(memory_cost, nombre="memory_cost", minimo=8)
    parallelism_val = _validar_entero_minimo(parallelism, nombre="parallelism", minimo=1)
    hash_len_val = _validar_entero_minimo(hash_len, nombre="hash_len", minimo=4)
    salt_len_val = _validar_entero_minimo(salt_len, nombre="salt_len", minimo=8)

    if not encoding.strip():
        raise ValueError("El parámetro 'encoding' no puede estar vacío.")
    if tipo is not argon2.Type.ID:
        raise ValueError("Solo se permite el algoritmo Argon2id (argon2.Type.ID).")

    return {
        "time_cost": time_cost_val,
        "memory_cost": memory_cost_val,
        "parallelism": parallelism_val,
        "hash_len": hash_len_val,
        "salt_len": salt_len_val,
        "encoding": encoding,
        "type": tipo,
    }


class Argon2PasswordHasher:
    """Implementación de PasswordHasherPort sobre argon2.PasswordHasher (Argon2id)."""

    def __init__(
        self,
        *,
        time_cost: int = DEFAULT_ARGON2_TIME_COST,
        memory_cost: int = DEFAULT_ARGON2_MEMORY_COST,
        parallelism: int = DEFAULT_ARGON2_PARALLELISM,
        hash_len: int = DEFAULT_ARGON2_HASH_LEN,
        salt_len: int = DEFAULT_ARGON2_SALT_LEN,
        encoding: str = DEFAULT_ARGON2_ENCODING,
    ) -> None:
        self._parametros = construir_parametros_argon2(
            time_cost=time_cost,
            memory_cost=memory_cost,
            parallelism=parallelism,
            hash_len=hash_len,
            salt_len=salt_len,
            encoding=encoding,
            tipo=argon2.Type.ID,
        )
        self._hasher = argon2.PasswordHasher(**self._parametros)

    @property
    def parametros(self) -> Argon2HasherParams:
        """Retorna una copia de los parámetros efectivos aplicados a argon2.PasswordHasher."""
        return {
            "time_cost": self._parametros["time_cost"],
            "memory_cost": self._parametros["memory_cost"],
            "parallelism": self._parametros["parallelism"],
            "hash_len": self._parametros["hash_len"],
            "salt_len": self._parametros["salt_len"],
            "encoding": self._parametros["encoding"],
            "type": self._parametros["type"],
        }

    def hashear(self, password: str) -> str:
        """Genera un hash Argon2id con salt aleatorio para una contraseña no vacía."""
        if not password:
            raise ValueError("La contraseña no puede estar vacía.")
        return self._hasher.hash(password)

    def verificar(self, password_hash: str, password: str) -> bool:
        """Verifica una contraseña contra su hash Argon2 retornando False si falla."""
        if not password_hash or not password:
            return False
        try:
            return bool(self._hasher.verify(password_hash, password))
        except (VerifyMismatchError, InvalidHashError, VerificationError):
            return False
