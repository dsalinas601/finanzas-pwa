"""Catálogos cerrados del dominio modelados como Enum."""

from enum import StrEnum


class Categoria(StrEnum):
    """Categorías cerradas permitidas para un gasto o plantilla."""

    ALIMENTACION = "Alimentación"
    TRANSPORTE = "Transporte"
    SALUD = "Salud"
    HOGAR = "Hogar"
    OFICINA_TRABAJO = "Oficina / Trabajo"
    OBLIGACIONES_DEUDAS = "Obligaciones / Deudas"
    EDUCACION = "Educación"
    OCIO_FAMILIA = "Ocio / Familia"
    CUIDADO_PERSONAL = "Cuidado Personal"
    OTROS = "Otros"


class Beneficiario(StrEnum):
    """Beneficiarios cerrados de un gasto."""

    DANIEL = "Daniel"
    LINA = "Lina"
    HOGAR = "Hogar"
    FAMILIA = "Familia"
    LIAM = "Liam"
    NEGOCIO = "Negocio"
    OTRO = "Otro"


class Pagador(StrEnum):
    """Origen de fondos / pagador de un gasto."""

    DANIEL = "Daniel"
    LINA = "Lina"
    COMPARTIDO = "Compartido"


class MetodoPago(StrEnum):
    """Métodos de pago cerrados disponibles."""

    EFECTIVO = "Efectivo"
    DEBITO = "Débito"
    CREDITO = "Crédito"
    TRANSFERENCIA = "Transferencia"


class FasePresupuesto(StrEnum):
    """Fase temporal de un presupuesto respecto a la fecha de referencia."""

    PROGRAMADO = "programado"
    EN_CURSO = "en_curso"
    CERRADO = "cerrado"


class SemaforoPresupuesto(StrEnum):
    """Estado de salud presupuestal calculado según consumo y ritmo temporal."""

    OK = "ok"
    EN_RIESGO = "en_riesgo"
    EXCEDIDO = "excedido"
