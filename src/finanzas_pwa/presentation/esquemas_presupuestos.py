"""Esquemas Pydantic HTTP estrictos para la API REST /api/presupuestos."""

from datetime import date
from typing import Self

from pydantic import BaseModel, Field, field_validator

from finanzas_pwa.application import DatosPresupuesto, DatosRepeticionPresupuesto
from finanzas_pwa.domain import (
    MAX_LONGITUD_NOMBRE_ETIQUETA,
    MAX_LONGITUD_NOMBRE_PRESUPUESTO,
    MAX_LONGITUD_SLUG,
    MONTO_MAX_COP,
    MONTO_MIN_COP,
    EstadoPresupuesto,
    FasePresupuesto,
    SemaforoPresupuesto,
)
from finanzas_pwa.presentation.esquemas import (
    CONFIG_HTTP_ESTRICTO,
    MODO_VALIDATOR_AFTER,
    FieldParams,
    construir_parametros_field,
)
from finanzas_pwa.presentation.esquemas_recursos import (
    MODO_VALIDATOR_BEFORE,
    _validar_entero_no_booleano,
    _validar_fecha_estricta_iso,
)

ESPECIFICACIONES_FIELD_PRESUPUESTOS: dict[str, FieldParams] = {
    "presupuesto_id": construir_parametros_field(
        ge=1,
        description="Identificador numérico único del presupuesto.",
    ),
    "nombre": construir_parametros_field(
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_PRESUPUESTO,
        description="Nombre descriptivo del presupuesto (1 a 80 caracteres).",
    ),
    "nombre_opcional": construir_parametros_field(
        default=None,
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_PRESUPUESTO,
        description="Nombre opcional sobrescrito al repetir el presupuesto.",
    ),
    "etiqueta": construir_parametros_field(
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_ETIQUETA,
        description="Etiqueta asociada al presupuesto (se normaliza a slug).",
    ),
    "etiqueta_slug": construir_parametros_field(
        min_length=1,
        max_length=MAX_LONGITUD_SLUG,
        description="Slug normalizado único de la etiqueta del presupuesto.",
    ),
    "etiqueta_nombre_visible": construir_parametros_field(
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_ETIQUETA,
        description="Nombre visible legible de la etiqueta asociada.",
    ),
    "monto_cop": construir_parametros_field(
        ge=MONTO_MIN_COP,
        le=MONTO_MAX_COP,
        strict=True,
        description="Tope entero en pesos colombianos (COP) entre 1 y 100.000.000.",
    ),
    "monto_cop_opcional": construir_parametros_field(
        default=None,
        ge=MONTO_MIN_COP,
        le=MONTO_MAX_COP,
        strict=True,
        description="Tope opcional en COP entre 1 y 100.000.000 al repetir el presupuesto.",
    ),
    "fecha_periodo": construir_parametros_field(
        description="Fecha del rango del presupuesto en formato ISO YYYY-MM-DD.",
    ),
    "fecha_periodo_opcional": construir_parametros_field(
        default=None,
        description="Fecha opcional del nuevo rango en formato ISO YYYY-MM-DD.",
    ),
    "gastado_cop": construir_parametros_field(
        ge=0,
        description="Suma en COP de los gastos imputados al presupuesto.",
    ),
    "restante_cop": construir_parametros_field(
        description="Saldo restante en COP (negativo si el presupuesto está excedido).",
    ),
    "porcentaje_consumido": construir_parametros_field(
        ge=0,
        description="Porcentaje consumido respecto al monto presupuestado.",
    ),
    "dias_totales": construir_parametros_field(
        ge=1,
        description="Duración total del presupuesto en días (extremos inclusive).",
    ),
    "dias_transcurridos": construir_parametros_field(
        ge=0,
        description="Días transcurridos del presupuesto según America/Bogota.",
    ),
    "dias_restantes": construir_parametros_field(
        ge=0,
        description="Días restantes para el cierre del presupuesto.",
    ),
    "porcentaje_tiempo": construir_parametros_field(
        ge=0,
        le=100,
        description="Porcentaje del tiempo transcurrido del periodo.",
    ),
    "proyeccion_cierre_cop": construir_parametros_field(
        default=None,
        ge=0,
        description="Proyección lineal de gasto al cierre en COP (solo en fase en_curso).",
    ),
    "conteo_gastos": construir_parametros_field(
        ge=0,
        description="Cantidad de gastos imputados al presupuesto.",
    ),
}


def _validar_fecha_opcional_iso(valor: object) -> object:
    """Permite None o exige una fecha estricta ISO YYYY-MM-DD / date puro."""
    if valor is None:
        return None
    return _validar_fecha_estricta_iso(valor)


class PresupuestoRequest(BaseModel):
    """Payload JSON estricto para crear o editar un presupuesto en /api/presupuestos."""

    model_config = CONFIG_HTTP_ESTRICTO

    nombre: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_PRESUPUESTO,
        description="Nombre descriptivo del presupuesto (1 a 80 caracteres).",
    )
    etiqueta: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_ETIQUETA,
        description="Etiqueta asociada al presupuesto (se normaliza a slug).",
    )
    monto_cop: int = Field(
        ge=MONTO_MIN_COP,
        le=MONTO_MAX_COP,
        strict=True,
        description="Tope entero en pesos colombianos (COP) entre 1 y 100.000.000.",
    )
    desde: date = Field(
        description="Fecha inicial del periodo del presupuesto (YYYY-MM-DD).",
    )
    hasta: date = Field(
        description="Fecha final del periodo del presupuesto (YYYY-MM-DD).",
    )

    @field_validator("monto_cop", mode=MODO_VALIDATOR_BEFORE, check_fields=True)
    @classmethod
    def rechazar_bool_en_monto(cls, valor: object) -> object:
        """Rechaza explícitamente booleanos en monto_cop antes de validar entero estricto."""
        return _validar_entero_no_booleano(valor, permitir_none=False)

    @field_validator("desde", "hasta", mode=MODO_VALIDATOR_BEFORE, check_fields=True)
    @classmethod
    def validar_formato_fechas(cls, valor: object) -> object:
        """Exige formato ISO YYYY-MM-DD rechazando timestamps numéricos o booleanos."""
        return _validar_fecha_estricta_iso(valor)

    @field_validator("nombre", mode=MODO_VALIDATOR_AFTER, check_fields=True)
    @classmethod
    def validar_nombre_no_vacio(cls, valor: str) -> str:
        """Recorta espacios laterales y rechaza nombres vacíos."""
        limpio = valor.strip()
        if not limpio:
            raise ValueError("El nombre del presupuesto es obligatorio y no puede estar vacío.")
        return limpio

    @field_validator("etiqueta", mode=MODO_VALIDATOR_AFTER, check_fields=True)
    @classmethod
    def validar_etiqueta_no_vacia(cls, valor: str) -> str:
        """Recorta espacios laterales y rechaza etiquetas vacías."""
        limpio = valor.strip()
        if not limpio:
            raise ValueError("La etiqueta del presupuesto es obligatoria y no puede estar vacía.")
        return limpio

    def a_datos_presupuesto(self) -> DatosPresupuesto:
        """Convierte el payload HTTP validado al DTO de aplicación DatosPresupuesto."""
        return DatosPresupuesto(
            nombre=self.nombre,
            etiqueta=self.etiqueta,
            monto_cop=self.monto_cop,
            desde=self.desde,
            hasta=self.hasta,
        )


class RepetirPresupuestoRequest(BaseModel):
    """Payload JSON opcional para ajustar un presupuesto al repetirlo en el siguiente periodo."""

    model_config = CONFIG_HTTP_ESTRICTO

    nombre: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_PRESUPUESTO,
        description="Nombre opcional sobrescrito al repetir el presupuesto.",
    )
    monto_cop: int | None = Field(
        default=None,
        ge=MONTO_MIN_COP,
        le=MONTO_MAX_COP,
        strict=True,
        description="Tope opcional en COP entre 1 y 100.000.000 al repetir el presupuesto.",
    )
    desde: date | None = Field(
        default=None,
        description="Fecha inicial opcional para el siguiente periodo (YYYY-MM-DD).",
    )
    hasta: date | None = Field(
        default=None,
        description="Fecha final opcional para el siguiente periodo (YYYY-MM-DD).",
    )

    @field_validator("monto_cop", mode=MODO_VALIDATOR_BEFORE, check_fields=True)
    @classmethod
    def rechazar_bool_en_monto_opcional(cls, valor: object) -> object:
        """Rechaza explícitamente booleanos en monto_cop permitiendo None."""
        return _validar_entero_no_booleano(valor, permitir_none=True)

    @field_validator("desde", "hasta", mode=MODO_VALIDATOR_BEFORE, check_fields=True)
    @classmethod
    def validar_formato_fechas_opcionales(cls, valor: object) -> object:
        """Permite None o exige formato ISO YYYY-MM-DD estricto."""
        return _validar_fecha_opcional_iso(valor)

    @field_validator("nombre", mode=MODO_VALIDATOR_AFTER, check_fields=True)
    @classmethod
    def validar_nombre_opcional_no_vacio(cls, valor: str | None) -> str | None:
        """Si se envía nombre, recorta espacios y rechaza texto vacío."""
        if valor is None:
            return None
        limpio = valor.strip()
        if not limpio:
            raise ValueError("El nombre del presupuesto no puede estar vacío.")
        return limpio

    def a_datos_repeticion(self) -> DatosRepeticionPresupuesto:
        """Convierte los ajustes HTTP validados al DTO DatosRepeticionPresupuesto."""
        return DatosRepeticionPresupuesto(
            nombre=self.nombre,
            monto_cop=self.monto_cop,
            desde=self.desde,
            hasta=self.hasta,
        )


class EstadoPresupuestoResponse(BaseModel):
    """Representación HTTP completa de un presupuesto con sus métricas calculadas en dominio."""

    model_config = CONFIG_HTTP_ESTRICTO

    id: int = Field(ge=1, description="Identificador numérico único del presupuesto.")
    nombre: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_PRESUPUESTO,
        description="Nombre descriptivo del presupuesto.",
    )
    etiqueta: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_SLUG,
        description="Slug normalizado único de la etiqueta del presupuesto.",
    )
    etiqueta_nombre_visible: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_ETIQUETA,
        description="Nombre visible legible de la etiqueta asociada.",
    )
    monto_cop: int = Field(
        ge=MONTO_MIN_COP,
        le=MONTO_MAX_COP,
        description="Tope entero presupuestado en pesos colombianos (COP).",
    )
    desde: date = Field(description="Fecha inicial del periodo del presupuesto.")
    hasta: date = Field(description="Fecha final del periodo del presupuesto.")
    gastado_cop: int = Field(ge=0, description="Total gastado en COP dentro del periodo.")
    restante_cop: int = Field(description="Saldo restante en COP (negativo si excedido).")
    porcentaje_consumido: float = Field(ge=0, description="Porcentaje consumido del tope.")
    dias_totales: int = Field(ge=1, description="Duración total del presupuesto en días.")
    dias_transcurridos: int = Field(ge=0, description="Días transcurridos del periodo.")
    dias_restantes: int = Field(ge=0, description="Días restantes para el cierre.")
    porcentaje_tiempo: float = Field(
        ge=0,
        le=100,
        description="Porcentaje de tiempo transcurrido del periodo.",
    )
    proyeccion_cierre_cop: int | None = Field(
        default=None,
        ge=0,
        description="Proyección lineal de gasto al cierre en COP (solo en fase en_curso).",
    )
    fase: FasePresupuesto = Field(description="Fase temporal del presupuesto.")
    semaforo: SemaforoPresupuesto = Field(description="Semáforo de cumplimiento del presupuesto.")
    conteo_gastos: int = Field(ge=0, description="Cantidad de gastos imputados al presupuesto.")

    @classmethod
    def desde_estado(
        cls,
        estado: EstadoPresupuesto,
        *,
        etiqueta_nombre_visible: str | None = None,
    ) -> Self:
        """Proyecta un EstadoPresupuesto del dominio hacia la respuesta HTTP tipada."""
        presupuesto = estado.presupuesto
        if presupuesto.id is None:
            raise ValueError("La entidad Presupuesto debe tener 'id' asignado para serializarse.")
        nombre_visible = (
            etiqueta_nombre_visible if etiqueta_nombre_visible else presupuesto.etiqueta
        )
        return cls(
            id=presupuesto.id,
            nombre=presupuesto.nombre,
            etiqueta=presupuesto.etiqueta,
            etiqueta_nombre_visible=nombre_visible,
            monto_cop=presupuesto.monto_cop,
            desde=presupuesto.desde,
            hasta=presupuesto.hasta,
            gastado_cop=estado.gastado_cop,
            restante_cop=estado.restante_cop,
            porcentaje_consumido=estado.porcentaje_consumido,
            dias_totales=estado.dias_totales,
            dias_transcurridos=estado.dias_transcurridos,
            dias_restantes=estado.dias_restantes,
            porcentaje_tiempo=estado.porcentaje_tiempo,
            proyeccion_cierre_cop=estado.proyeccion_cierre_cop,
            fase=estado.fase,
            semaforo=estado.semaforo,
            conteo_gastos=estado.conteo_gastos,
        )
