"""Constructores puros de parámetros para objetos FastAPI, APIRouter y Response.

Concentran el armado y validación de kwargs contra las firmas verificadas en
``docs/deps/raw/fastapi.txt`` sin importar infraestructura ni ejecutar I/O.
"""

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from enum import Enum
from typing import TypedDict

from fastapi import FastAPI
from fastapi.params import Depends as DependsParam

DEFAULT_API_TITLE = "Finanzas PWA"
DEFAULT_API_VERSION = "0.1.0"
MAX_BODY_SIZE_BYTES = 65_536

LifespanFn = Callable[[FastAPI], AbstractAsyncContextManager[None]]


class FastAPIParams(TypedDict, total=False):
    """Parámetros tipados para construir ``fastapi.FastAPI``."""

    title: str
    version: str
    max_body_size: int | None
    strict_content_type: bool
    lifespan: LifespanFn | None


class APIRouterParams(TypedDict, total=False):
    """Parámetros tipados para construir ``fastapi.APIRouter``."""

    prefix: str
    tags: list[str | Enum] | None
    dependencies: Sequence[DependsParam] | None


class ResponseParams(TypedDict, total=False):
    """Parámetros tipados para construir ``fastapi.Response``."""

    content: str | bytes | None
    status_code: int
    headers: Mapping[str, str] | None
    media_type: str | None


def construir_parametros_fastapi(
    *,
    title: str = DEFAULT_API_TITLE,
    version: str = DEFAULT_API_VERSION,
    max_body_size: int | None = MAX_BODY_SIZE_BYTES,
    strict_content_type: bool = True,
    lifespan: LifespanFn | None = None,
) -> FastAPIParams:
    """Construye y valida de forma pura los parámetros de ``FastAPI``."""
    if not title.strip():
        raise ValueError("El parámetro 'title' de FastAPI no puede estar vacío.")
    if not version.strip():
        raise ValueError("El parámetro 'version' de FastAPI no puede estar vacío.")
    if max_body_size is not None and (isinstance(max_body_size, bool) or max_body_size < 0):
        raise ValueError("El parámetro 'max_body_size' debe ser un entero >= 0.")

    params: FastAPIParams = {
        "title": title.strip(),
        "version": version.strip(),
        "max_body_size": max_body_size,
        "strict_content_type": strict_content_type,
    }
    if lifespan is not None:
        params["lifespan"] = lifespan
    return params


def construir_parametros_router(
    *,
    prefix: str = "",
    tags: Sequence[str | Enum] | None = None,
    dependencies: Sequence[DependsParam] | None = None,
) -> APIRouterParams:
    """Construye y valida de forma pura los parámetros de ``APIRouter``."""
    if prefix and not prefix.startswith("/"):
        raise ValueError("El parámetro 'prefix' de APIRouter debe iniciar con '/'.")

    params: APIRouterParams = {"prefix": prefix}
    if tags is not None:
        params["tags"] = list(tags)
    if dependencies is not None:
        params["dependencies"] = list(dependencies)
    return params


def construir_parametros_response(
    *,
    content: str | bytes | None = None,
    status_code: int = 200,
    headers: Mapping[str, str] | None = None,
    media_type: str | None = None,
) -> ResponseParams:
    """Construye y valida de forma pura los parámetros de ``fastapi.Response``."""
    if isinstance(status_code, bool) or status_code < 100 or status_code > 599:
        raise ValueError("El parámetro 'status_code' debe ser un código HTTP entre 100 y 599.")

    params: ResponseParams = {"status_code": status_code}
    if content is not None:
        params["content"] = content
    if headers is not None:
        params["headers"] = dict(headers)
    if media_type is not None:
        params["media_type"] = media_type
    return params
