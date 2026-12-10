"""Esquemas Pydantic HTTP estrictos para catálogos, gastos, etiquetas y plantillas rápidas."""

import re
from datetime import date, datetime
from typing import Literal, Self

from pydantic import BaseModel, Field, field_validator

from finanzas_pwa.application import DatosGasto, DatosPlantilla, DefaultsFormularioGasto
from finanzas_pwa.domain import (
    MAX_ETIQUETAS_POR_GASTO,
    MAX_LONGITUD_DESCRIPCION,
    MAX_LONGITUD_NOMBRE_ETIQUETA,
    MAX_LONGITUD_NOMBRE_PLANTILLA,
    MAX_LONGITUD_NOTAS,
    MAX_LONGITUD_SLUG,
    MONTO_MAX_COP,
    MONTO_MIN_COP,
    Beneficiario,
    Categoria,
    Etiqueta,
    Gasto,
    MetodoPago,
    Pagador,
    PlantillaRapida,
)
from finanzas_pwa.presentation.esquemas import (
    CONFIG_HTTP_ESTRICTO,
    MODO_VALIDATOR_AFTER,
    FieldParams,
    FieldValidatorParams,
    construir_parametros_field,
    construir_parametros_field_validator,
)

MODO_VALIDATOR_BEFORE: Literal["before"] = "before"

_PATRON_FECHA_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")

ESPECIFICACION_VALIDATOR_BEFORE: FieldValidatorParams = construir_parametros_field_validator(
    mode=MODO_VALIDATOR_BEFORE,
    check_fields=True,
)

ESPECIFICACIONES_FIELD_RECURSOS: dict[str, FieldParams] = {
    "recurso_id": construir_parametros_field(
        ge=1,
        description="Identificador numérico único del recurso.",
    ),
    "fecha": construir_parametros_field(
        description="Fecha local del gasto en zona horaria America/Bogota (YYYY-MM-DD).",
    ),
    "descripcion": construir_parametros_field(
        min_length=1,
        max_length=MAX_LONGITUD_DESCRIPCION,
        description="Descripción breve y obligatoria del gasto.",
    ),
    "monto_cop": construir_parametros_field(
        ge=MONTO_MIN_COP,
        le=MONTO_MAX_COP,
        strict=True,
        description="Monto entero en pesos colombianos (COP) entre 1 y 100.000.000.",
    ),
    "monto_sugerido_cop": construir_parametros_field(
        default=None,
        ge=MONTO_MIN_COP,
        le=MONTO_MAX_COP,
        strict=True,
        description="Monto sugerido opcional en COP entre 1 y 100.000.000.",
    ),
    "etiquetas": construir_parametros_field(
        default_factory=list,
        max_length=MAX_ETIQUETAS_POR_GASTO,
        description="Lista de hasta 10 etiquetas asociadas (se normalizan a slug).",
    ),
    "es_hormiga": construir_parametros_field(
        default=False,
        strict=True,
        description="Marca explícita de gasto hormiga independiente de categoría/etiquetas.",
    ),
    "es_fijo": construir_parametros_field(
        default=False,
        strict=True,
        description="Marca explícita de gasto fijo recurrente (arriendo, servicios, etc.).",
    ),
    "notas": construir_parametros_field(
        default=None,
        max_length=MAX_LONGITUD_NOTAS,
        description="Notas opcionales del gasto (máximo 500 caracteres).",
    ),
    "nombre_visible_etiqueta": construir_parametros_field(
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_ETIQUETA,
        description="Nombre legible de la etiqueta.",
    ),
    "slug_etiqueta": construir_parametros_field(
        min_length=1,
        max_length=MAX_LONGITUD_SLUG,
        description="Identificador slug normalizado único de la etiqueta.",
    ),
    "color_etiqueta": construir_parametros_field(
        min_length=7,
        max_length=7,
        description="Color hexadecimal #RRGGBB de la etiqueta.",
    ),
    "nombre_plantilla": construir_parametros_field(
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_PLANTILLA,
        description="Nombre descriptivo de la plantilla rápida compartida.",
    ),
    "creado_por_nombre": construir_parametros_field(
        default=None,
        description="Nombre visible del usuario que registró originalmente el gasto.",
    ),
}


def _validar_entero_no_booleano(valor: object, *, permitir_none: bool) -> object:
    """Rechaza explícitamente valores booleanos antes de la validación estricta de int."""
    if permitir_none and valor is None:
        return None
    if isinstance(valor, bool):
        raise ValueError("El monto en COP debe ser un número entero.")
    return valor


def _validar_booleano_estricto(valor: object) -> bool:
    """Rechaza cualquier valor que no sea estrictamente booleano en payloads JSON."""
    if not isinstance(valor, bool):
        raise ValueError("El valor debe ser booleano (true o false).")
    return valor


def _validar_fecha_estricta_iso(valor: object) -> object:
    """Exige que la fecha recibida sea una cadena ISO YYYY-MM-DD o una instancia pura de date."""
    if isinstance(valor, (bool, int, float, datetime)):
        raise ValueError("La fecha debe tener formato ISO válido YYYY-MM-DD.")
    if isinstance(valor, str):
        limpio = valor.strip()
        if _PATRON_FECHA_ISO.fullmatch(limpio) is None:
            raise ValueError("La fecha debe tener formato ISO válido YYYY-MM-DD.")
        return limpio
    return valor


class DefaultsFormularioResponse(BaseModel):
    """Valores por defecto del formulario móvil de captura de gastos (§6.2)."""

    model_config = CONFIG_HTTP_ESTRICTO

    fecha: date = Field(
        description="Fecha local actual en America/Bogota (YYYY-MM-DD).",
    )
    pagado_por: Pagador = Field(
        description="Pagador por defecto del formulario (Compartido).",
    )
    metodo_pago: MetodoPago = Field(
        description="Último método de pago usado por el usuario autenticado o Efectivo.",
    )
    es_hormiga: bool = Field(
        description="Valor inicial de la marca de gasto hormiga (false).",
    )

    @classmethod
    def desde_modelo(cls, defaults: DefaultsFormularioGasto) -> Self:
        """Proyecta los defaults de aplicación hacia la respuesta HTTP."""
        return cls(
            fecha=defaults.fecha,
            pagado_por=defaults.pagado_por,
            metodo_pago=defaults.metodo_pago,
            es_hormiga=defaults.es_hormiga,
        )


class CatalogosResponse(BaseModel):
    """Catálogos cerrados del dominio y defaults personalizados del usuario autenticado."""

    model_config = CONFIG_HTTP_ESTRICTO

    categorias: list[Categoria] = Field(
        description="Catálogo cerrado de categorías permitidas.",
    )
    beneficiarios: list[Beneficiario] = Field(
        description="Catálogo cerrado de beneficiarios permitidos.",
    )
    pagadores: list[Pagador] = Field(
        description="Catálogo cerrado de pagadores permitidos.",
    )
    metodos_pago: list[MetodoPago] = Field(
        description="Catálogo cerrado de métodos de pago permitidos.",
    )
    defaults: DefaultsFormularioResponse = Field(
        description="Valores por defecto del formulario para el usuario autenticado.",
    )

    @classmethod
    def construir(cls, defaults: DefaultsFormularioGasto) -> Self:
        """Construye la respuesta completa con los 4 catálogos cerrados exactos y defaults."""
        return cls(
            categorias=list(Categoria),
            beneficiarios=list(Beneficiario),
            pagadores=list(Pagador),
            metodos_pago=list(MetodoPago),
            defaults=DefaultsFormularioResponse.desde_modelo(defaults),
        )


class GastoRequest(BaseModel):
    """Payload JSON estricto para crear o editar un gasto en /api/gastos."""

    model_config = CONFIG_HTTP_ESTRICTO

    fecha: date = Field(
        description="Fecha local del gasto en zona horaria America/Bogota (YYYY-MM-DD).",
    )
    descripcion: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_DESCRIPCION,
        description="Descripción breve y obligatoria del gasto.",
    )
    monto_cop: int = Field(
        ge=MONTO_MIN_COP,
        le=MONTO_MAX_COP,
        strict=True,
        description="Monto entero en pesos colombianos (COP) entre 1 y 100.000.000.",
    )
    categoria: Categoria = Field(
        description="Categoría única del catálogo cerrado.",
    )
    etiquetas: list[str] = Field(
        default_factory=list,
        max_length=MAX_ETIQUETAS_POR_GASTO,
        description="Lista de hasta 10 etiquetas asociadas (se normalizan a slug).",
    )
    beneficiario: Beneficiario = Field(
        description="Beneficiario del catálogo cerrado.",
    )
    pagado_por: Pagador = Field(
        description="Origen de fondos / pagador del catálogo cerrado.",
    )
    metodo_pago: MetodoPago = Field(
        description="Método de pago del catálogo cerrado.",
    )
    es_hormiga: bool = Field(
        default=False,
        strict=True,
        description="Marca explícita de gasto hormiga.",
    )
    es_fijo: bool = Field(
        default=False,
        strict=True,
        description="Marca explícita de gasto fijo recurrente.",
    )
    notas: str | None = Field(
        default=None,
        max_length=MAX_LONGITUD_NOTAS,
        description="Notas opcionales del gasto (máximo 500 caracteres).",
    )

    @field_validator("es_fijo", mode=MODO_VALIDATOR_BEFORE, check_fields=True)
    @classmethod
    def validar_es_fijo_booleano(cls, valor: object) -> bool:
        """Exige que es_fijo sea estrictamente booleano."""
        return _validar_booleano_estricto(valor)

    @field_validator("monto_cop", mode=MODO_VALIDATOR_BEFORE, check_fields=True)
    @classmethod
    def rechazar_bool_en_monto(cls, valor: object) -> object:
        """Rechaza explícitamente booleanos en monto_cop antes de validar entero estricto."""
        return _validar_entero_no_booleano(valor, permitir_none=False)

    @field_validator("fecha", mode=MODO_VALIDATOR_BEFORE, check_fields=True)
    @classmethod
    def validar_formato_fecha(cls, valor: object) -> object:
        """Exige formato ISO YYYY-MM-DD rechazando timestamps numéricos o booleanos."""
        return _validar_fecha_estricta_iso(valor)

    @field_validator("descripcion", mode=MODO_VALIDATOR_AFTER, check_fields=True)
    @classmethod
    def validar_descripcion_no_vacia(cls, valor: str) -> str:
        """Recorta espacios laterales y rechaza descripciones vacías."""
        limpio = valor.strip()
        if not limpio:
            raise ValueError("La descripción es obligatoria y no puede estar vacía.")
        return limpio

    def a_datos_gasto(self) -> DatosGasto:
        """Convierte el payload HTTP validado al DTO de aplicación DatosGasto."""
        return DatosGasto(
            fecha=self.fecha,
            descripcion=self.descripcion,
            monto_cop=self.monto_cop,
            categoria=self.categoria,
            beneficiario=self.beneficiario,
            pagado_por=self.pagado_por,
            metodo_pago=self.metodo_pago,
            etiquetas=tuple(self.etiquetas),
            es_hormiga=self.es_hormiga,
            es_fijo=self.es_fijo,
            notas=self.notas,
        )


class GastoResponse(BaseModel):
    """Representación HTTP de un gasto persistido con trazabilidad de auditoría."""

    model_config = CONFIG_HTTP_ESTRICTO

    id: int = Field(ge=1, description="Identificador numérico del gasto.")
    fecha: date = Field(description="Fecha local del gasto en America/Bogota.")
    descripcion: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_DESCRIPCION,
        description="Descripción recortada del gasto.",
    )
    monto_cop: int = Field(
        ge=MONTO_MIN_COP,
        le=MONTO_MAX_COP,
        description="Monto entero en pesos colombianos (COP).",
    )
    categoria: Categoria = Field(description="Categoría cerrada del gasto.")
    etiquetas: list[str] = Field(description="Slugs normalizados de las etiquetas asociadas.")
    beneficiario: Beneficiario = Field(description="Beneficiario cerrado del gasto.")
    pagado_por: Pagador = Field(description="Pagador cerrado del gasto.")
    metodo_pago: MetodoPago = Field(description="Método de pago cerrado del gasto.")
    es_hormiga: bool = Field(description="Marca booleana de gasto hormiga.")
    es_fijo: bool = Field(default=False, description="Marca booleana de gasto fijo.")
    notas: str | None = Field(default=None, description="Notas opcionales del gasto.")
    creado_por_id: int | None = Field(
        default=None,
        ge=1,
        description="Identificador del usuario que registró originalmente el gasto.",
    )
    creado_por_nombre: str | None = Field(
        default=None,
        description="Nombre visible del usuario que registró originalmente el gasto.",
    )
    actualizado_por_id: int | None = Field(
        default=None,
        ge=1,
        description="Identificador del último usuario que editó el gasto.",
    )
    created_at: datetime | None = Field(
        default=None,
        description="Marca temporal UTC ISO-8601 de creación.",
    )
    updated_at: datetime | None = Field(
        default=None,
        description="Marca temporal UTC ISO-8601 de última actualización.",
    )

    @classmethod
    def desde_entidad(
        cls,
        gasto: Gasto,
        *,
        creado_por_nombre: str | None = None,
    ) -> Self:
        """Proyecta una entidad Gasto del dominio hacia la respuesta HTTP."""
        if gasto.id is None:
            raise ValueError("La entidad Gasto debe tener 'id' asignado para serializarse.")
        return cls(
            id=gasto.id,
            fecha=gasto.fecha,
            descripcion=gasto.descripcion,
            monto_cop=gasto.monto_cop,
            categoria=gasto.categoria,
            etiquetas=list(gasto.etiquetas),
            beneficiario=gasto.beneficiario,
            pagado_por=gasto.pagado_por,
            metodo_pago=gasto.metodo_pago,
            es_hormiga=gasto.es_hormiga,
            es_fijo=gasto.es_fijo,
            notas=gasto.notas,
            creado_por_id=gasto.creado_por_id,
            creado_por_nombre=creado_por_nombre,
            actualizado_por_id=gasto.actualizado_por_id,
            created_at=gasto.created_at,
            updated_at=gasto.updated_at,
        )


class EtiquetaCrearRequest(BaseModel):
    """Payload JSON estricto para crear o reutilizar una etiqueta en POST /api/etiquetas."""

    model_config = CONFIG_HTTP_ESTRICTO

    nombre_visible: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_ETIQUETA,
        description="Nombre legible de la etiqueta.",
    )
    color: str | None = Field(
        default=None,
        description="Color hexadecimal opcional #RRGGBB; si se omite se asigna de la paleta fija.",
    )

    @field_validator("nombre_visible", mode=MODO_VALIDATOR_AFTER, check_fields=True)
    @classmethod
    def validar_nombre_visible(cls, valor: str) -> str:
        """Recorta espacios y rechaza nombres vacíos."""
        limpio = valor.strip()
        if not limpio:
            raise ValueError("El nombre visible de la etiqueta es obligatorio.")
        return limpio


class EtiquetaActualizarRequest(BaseModel):
    """Payload JSON estricto para renombrar o cambiar color en PUT /api/etiquetas/{id}."""

    model_config = CONFIG_HTTP_ESTRICTO

    nombre_visible: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_ETIQUETA,
        description="Nuevo nombre legible de la etiqueta (opcional).",
    )
    color: str | None = Field(
        default=None,
        description="Nuevo color hexadecimal #RRGGBB de la etiqueta (opcional).",
    )

    @field_validator("nombre_visible", mode=MODO_VALIDATOR_AFTER, check_fields=True)
    @classmethod
    def validar_nombre_visible_opcional(cls, valor: str | None) -> str | None:
        """Si se envía nombre_visible, recorta espacios y rechaza texto vacío."""
        if valor is None:
            return None
        limpio = valor.strip()
        if not limpio:
            raise ValueError("El nombre visible de la etiqueta no puede estar vacío.")
        return limpio


class EtiquetaResponse(BaseModel):
    """Representación HTTP de una etiqueta normalizada."""

    model_config = CONFIG_HTTP_ESTRICTO

    id: int = Field(ge=1, description="Identificador numérico de la etiqueta.")
    slug: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_SLUG,
        description="Slug normalizado único de la etiqueta.",
    )
    nombre_visible: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_ETIQUETA,
        description="Nombre legible de la etiqueta.",
    )
    color: str = Field(
        min_length=7,
        max_length=7,
        description="Color hexadecimal #RRGGBB asignado.",
    )

    @classmethod
    def desde_entidad(cls, etiqueta: Etiqueta) -> Self:
        """Proyecta una entidad Etiqueta del dominio hacia la respuesta HTTP."""
        if etiqueta.id is None:
            raise ValueError("La entidad Etiqueta debe tener 'id' asignado para serializarse.")
        return cls(
            id=etiqueta.id,
            slug=etiqueta.slug,
            nombre_visible=etiqueta.nombre_visible,
            color=etiqueta.color,
        )


class PlantillaRequest(BaseModel):
    """Payload JSON estricto para crear o actualizar una plantilla rápida en /api/plantillas."""

    model_config = CONFIG_HTTP_ESTRICTO

    nombre: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_PLANTILLA,
        description="Nombre descriptivo de la plantilla rápida compartida.",
    )
    monto_sugerido_cop: int | None = Field(
        default=None,
        ge=MONTO_MIN_COP,
        le=MONTO_MAX_COP,
        strict=True,
        description="Monto sugerido opcional en COP entre 1 y 100.000.000.",
    )
    categoria: Categoria = Field(description="Categoría cerrada sugerida.")
    etiquetas: list[str] = Field(
        default_factory=list,
        max_length=MAX_ETIQUETAS_POR_GASTO,
        description="Lista de hasta 10 etiquetas sugeridas.",
    )
    beneficiario: Beneficiario = Field(description="Beneficiario cerrado sugerido.")
    metodo_pago: MetodoPago = Field(description="Método de pago cerrado sugerido.")
    es_hormiga: bool = Field(
        default=False,
        strict=True,
        description="Marca booleana sugerida de gasto hormiga.",
    )
    es_fijo: bool = Field(
        default=False,
        strict=True,
        description="Marca booleana sugerida de gasto fijo.",
    )

    @field_validator("es_fijo", mode=MODO_VALIDATOR_BEFORE, check_fields=True)
    @classmethod
    def validar_es_fijo_booleano(cls, valor: object) -> bool:
        """Exige que es_fijo sea estrictamente booleano."""
        return _validar_booleano_estricto(valor)

    @field_validator("monto_sugerido_cop", mode=MODO_VALIDATOR_BEFORE, check_fields=True)
    @classmethod
    def rechazar_bool_en_monto_sugerido(cls, valor: object) -> object:
        """Rechaza explícitamente booleanos en monto_sugerido_cop permitiendo None."""
        return _validar_entero_no_booleano(valor, permitir_none=True)

    @field_validator("nombre", mode=MODO_VALIDATOR_AFTER, check_fields=True)
    @classmethod
    def validar_nombre_no_vacio(cls, valor: str) -> str:
        """Recorta espacios laterales y rechaza nombres de plantilla vacíos."""
        limpio = valor.strip()
        if not limpio:
            raise ValueError("El nombre de la plantilla es obligatorio y no puede estar vacío.")
        return limpio

    def a_datos_plantilla(self) -> DatosPlantilla:
        """Convierte el payload HTTP validado al DTO de aplicación DatosPlantilla."""
        return DatosPlantilla(
            nombre=self.nombre,
            monto_sugerido_cop=self.monto_sugerido_cop,
            categoria=self.categoria,
            beneficiario=self.beneficiario,
            metodo_pago=self.metodo_pago,
            etiquetas=tuple(self.etiquetas),
            es_hormiga=self.es_hormiga,
            es_fijo=self.es_fijo,
        )


class PlantillaResponse(BaseModel):
    """Representación HTTP de una plantilla rápida compartida."""

    model_config = CONFIG_HTTP_ESTRICTO

    id: int = Field(ge=1, description="Identificador numérico de la plantilla rápida.")
    nombre: str = Field(
        min_length=1,
        max_length=MAX_LONGITUD_NOMBRE_PLANTILLA,
        description="Nombre descriptivo de la plantilla.",
    )
    monto_sugerido_cop: int | None = Field(
        default=None,
        ge=MONTO_MIN_COP,
        le=MONTO_MAX_COP,
        description="Monto sugerido opcional en COP.",
    )
    categoria: Categoria = Field(description="Categoría cerrada sugerida.")
    etiquetas: list[str] = Field(description="Slugs normalizados de las etiquetas sugeridas.")
    beneficiario: Beneficiario = Field(description="Beneficiario cerrado sugerido.")
    metodo_pago: MetodoPago = Field(description="Método de pago cerrado sugerido.")
    es_hormiga: bool = Field(description="Marca booleana sugerida de gasto hormiga.")
    es_fijo: bool = Field(default=False, description="Marca booleana sugerida de gasto fijo.")

    @classmethod
    def desde_entidad(cls, plantilla: PlantillaRapida) -> Self:
        """Proyecta una entidad PlantillaRapida del dominio hacia la respuesta HTTP."""
        if plantilla.id is None:
            raise ValueError(
                "La entidad PlantillaRapida debe tener 'id' asignado para serializarse."
            )
        return cls(
            id=plantilla.id,
            nombre=plantilla.nombre,
            monto_sugerido_cop=plantilla.monto_sugerido_cop,
            categoria=plantilla.categoria,
            etiquetas=list(plantilla.etiquetas),
            beneficiario=plantilla.beneficiario,
            metodo_pago=plantilla.metodo_pago,
            es_hormiga=plantilla.es_hormiga,
            es_fijo=plantilla.es_fijo,
        )
