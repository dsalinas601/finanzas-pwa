"""Pruebas de los catálogos cerrados Enum del dominio (#1)."""

from enum import Enum

from finanzas_pwa.domain import Beneficiario, Categoria, MetodoPago, Pagador


def test_categoria_valores_exactos_y_orden_1() -> None:
    """Verifica los 10 valores exactos del catálogo cerrado Categoria (#1)."""
    assert issubclass(Categoria, Enum)
    assert [item.value for item in Categoria] == [
        "Alimentación",
        "Transporte",
        "Salud",
        "Hogar",
        "Oficina / Trabajo",
        "Obligaciones / Deudas",
        "Educación",
        "Ocio / Familia",
        "Cuidado Personal",
        "Otros",
    ]
    assert len(Categoria) == 10


def test_beneficiario_pagador_metodo_pago_valores_exactos_1() -> None:
    """Verifica los valores exactos de Beneficiario, Pagador y MetodoPago (#1)."""
    assert [item.value for item in Beneficiario] == [
        "Daniel",
        "Lina",
        "Hogar",
        "Familia",
        "Liam",
        "Negocio",
        "Otro",
    ]
    assert len(Beneficiario) == 7

    assert [item.value for item in Pagador] == [
        "Daniel",
        "Lina",
        "Compartido",
    ]
    assert len(Pagador) == 3

    assert [item.value for item in MetodoPago] == [
        "Efectivo",
        "Débito",
        "Crédito",
        "Transferencia",
    ]
    assert len(MetodoPago) == 4
