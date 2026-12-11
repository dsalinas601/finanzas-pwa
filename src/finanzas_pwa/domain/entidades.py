"""Entidades puras e inmutables del núcleo de dominio."""

from dataclasses import InitVar, dataclass
from datetime import date, datetime
from typing import Self

from finanzas_pwa.domain.catalogos import Beneficiario, Categoria, MetodoPago, Pagador
from finanzas_pwa.domain.validaciones import (
    MAX_LONGITUD_DESCRIPCION,
    MAX_LONGITUD_NOMBRE_ETIQUETA,
    MAX_LONGITUD_NOMBRE_PLANTILLA,
    MAX_LONGITUD_NOMBRE_PRESUPUESTO,
    MAX_LONGITUD_NOMBRE_USUARIO,
    asignar_color_etiqueta,
    normalizar_slug,
    validar_booleano,
    validar_catalogo,
    validar_color_hex,
    validar_datetime_utc,
    validar_etiquetas_slugs,
    validar_fecha_gasto,
    validar_id_positivo,
    validar_monto_cop,
    validar_notas,
    validar_rango_presupuesto,
    validar_texto_requerido,
    validar_username,
)


@dataclass(frozen=True)
class Usuario:
    """Cuenta autorizada del hogar para operar la aplicación."""

    username: str
    nombre_visible: str
    password_hash: str
    activo: bool = True
    id: int | None = None

    def __post_init__(self) -> None:
        if self.id is not None:
            object.__setattr__(self, "id", validar_id_positivo(self.id, campo="id"))
        object.__setattr__(self, "username", validar_username(self.username, campo="username"))
        object.__setattr__(
            self,
            "nombre_visible",
            validar_texto_requerido(
                self.nombre_visible,
                campo="nombre_visible",
                max_longitud=MAX_LONGITUD_NOMBRE_USUARIO,
            ),
        )
        object.__setattr__(
            self,
            "password_hash",
            validar_texto_requerido(
                self.password_hash,
                campo="password_hash",
                max_longitud=512,
            ),
        )
        object.__setattr__(self, "activo", validar_booleano(self.activo, campo="activo"))


@dataclass(frozen=True)
class Etiqueta:
    """Contexto transversal normalizado por slug para clasificar gastos."""

    slug: str
    nombre_visible: str
    color: str
    id: int | None = None

    def __post_init__(self) -> None:
        if self.id is not None:
            object.__setattr__(self, "id", validar_id_positivo(self.id, campo="id"))
        object.__setattr__(
            self,
            "nombre_visible",
            validar_texto_requerido(
                self.nombre_visible,
                campo="nombre_visible",
                max_longitud=MAX_LONGITUD_NOMBRE_ETIQUETA,
            ),
        )
        object.__setattr__(self, "slug", normalizar_slug(self.slug, campo="slug"))
        object.__setattr__(self, "color", validar_color_hex(self.color, campo="color"))

    @classmethod
    def crear(
        cls,
        nombre_visible: str,
        *,
        color: str | None = None,
        id: int | None = None,
    ) -> Self:
        """Crea una etiqueta derivando su slug y color automático de la paleta fija."""
        nombre_limpio = validar_texto_requerido(
            nombre_visible,
            campo="nombre_visible",
            max_longitud=MAX_LONGITUD_NOMBRE_ETIQUETA,
        )
        slug = normalizar_slug(nombre_limpio, campo="slug")
        color_final = asignar_color_etiqueta(slug) if color is None else color
        return cls(id=id, slug=slug, nombre_visible=nombre_limpio, color=color_final)


@dataclass(frozen=True)
class Gasto:
    """Movimiento económico registrado en pesos colombianos (COP)."""

    fecha: date
    descripcion: str
    monto_cop: int
    categoria: Categoria
    beneficiario: Beneficiario
    pagado_por: Pagador
    metodo_pago: MetodoPago
    etiquetas: tuple[str, ...] = ()
    es_hormiga: bool = False
    es_fijo: bool = False
    notas: str | None = None
    id: int | None = None
    creado_por_id: int | None = None
    actualizado_por_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    fecha_referencia: InitVar[date | None] = None

    def __post_init__(self, fecha_referencia: date | None) -> None:
        if self.id is not None:
            object.__setattr__(self, "id", validar_id_positivo(self.id, campo="id"))
        object.__setattr__(
            self,
            "fecha",
            validar_fecha_gasto(self.fecha, fecha_referencia=fecha_referencia, campo="fecha"),
        )
        object.__setattr__(
            self,
            "descripcion",
            validar_texto_requerido(
                self.descripcion,
                campo="descripcion",
                max_longitud=MAX_LONGITUD_DESCRIPCION,
            ),
        )
        object.__setattr__(
            self,
            "monto_cop",
            validar_monto_cop(self.monto_cop, campo="monto_cop"),
        )
        object.__setattr__(
            self,
            "categoria",
            validar_catalogo(self.categoria, Categoria, campo="categoria"),
        )
        object.__setattr__(
            self,
            "beneficiario",
            validar_catalogo(self.beneficiario, Beneficiario, campo="beneficiario"),
        )
        object.__setattr__(
            self,
            "pagado_por",
            validar_catalogo(self.pagado_por, Pagador, campo="pagado_por"),
        )
        object.__setattr__(
            self,
            "metodo_pago",
            validar_catalogo(self.metodo_pago, MetodoPago, campo="metodo_pago"),
        )
        object.__setattr__(
            self,
            "etiquetas",
            validar_etiquetas_slugs(self.etiquetas, campo="etiquetas"),
        )
        object.__setattr__(
            self,
            "es_hormiga",
            validar_booleano(self.es_hormiga, campo="es_hormiga"),
        )
        object.__setattr__(
            self,
            "es_fijo",
            validar_booleano(self.es_fijo, campo="es_fijo"),
        )
        object.__setattr__(self, "notas", validar_notas(self.notas, campo="notas"))
        if self.creado_por_id is not None:
            object.__setattr__(
                self,
                "creado_por_id",
                validar_id_positivo(self.creado_por_id, campo="creado_por_id"),
            )
        if self.actualizado_por_id is not None:
            object.__setattr__(
                self,
                "actualizado_por_id",
                validar_id_positivo(self.actualizado_por_id, campo="actualizado_por_id"),
            )
        if self.created_at is not None:
            object.__setattr__(
                self,
                "created_at",
                validar_datetime_utc(self.created_at, campo="created_at"),
            )
        if self.updated_at is not None:
            object.__setattr__(
                self,
                "updated_at",
                validar_datetime_utc(self.updated_at, campo="updated_at"),
            )


@dataclass(frozen=True)
class PlantillaRapida:
    """Atajo compartido para pre-rellenar gastos frecuentes desde la PWA."""

    nombre: str
    monto_sugerido_cop: int | None
    categoria: Categoria
    beneficiario: Beneficiario
    metodo_pago: MetodoPago
    etiquetas: tuple[str, ...] = ()
    es_hormiga: bool = False
    es_fijo: bool = False
    id: int | None = None

    def __post_init__(self) -> None:
        if self.id is not None:
            object.__setattr__(self, "id", validar_id_positivo(self.id, campo="id"))
        object.__setattr__(
            self,
            "nombre",
            validar_texto_requerido(
                self.nombre,
                campo="nombre",
                max_longitud=MAX_LONGITUD_NOMBRE_PLANTILLA,
            ),
        )
        if self.monto_sugerido_cop is not None:
            object.__setattr__(
                self,
                "monto_sugerido_cop",
                validar_monto_cop(self.monto_sugerido_cop, campo="monto_sugerido_cop"),
            )
        object.__setattr__(
            self,
            "categoria",
            validar_catalogo(self.categoria, Categoria, campo="categoria"),
        )
        object.__setattr__(
            self,
            "beneficiario",
            validar_catalogo(self.beneficiario, Beneficiario, campo="beneficiario"),
        )
        object.__setattr__(
            self,
            "metodo_pago",
            validar_catalogo(self.metodo_pago, MetodoPago, campo="metodo_pago"),
        )
        object.__setattr__(
            self,
            "etiquetas",
            validar_etiquetas_slugs(self.etiquetas, campo="etiquetas"),
        )
        object.__setattr__(
            self,
            "es_hormiga",
            validar_booleano(self.es_hormiga, campo="es_hormiga"),
        )
        object.__setattr__(
            self,
            "es_fijo",
            validar_booleano(self.es_fijo, campo="es_fijo"),
        )


@dataclass(frozen=True)
class Presupuesto:
    """Presupuesto asignado a una etiqueta normalizada durante un rango de fechas."""

    nombre: str
    etiqueta: str
    monto_cop: int
    desde: date
    hasta: date
    id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.id is not None:
            object.__setattr__(self, "id", validar_id_positivo(self.id, campo="id"))
        object.__setattr__(
            self,
            "nombre",
            validar_texto_requerido(
                self.nombre,
                campo="nombre",
                max_longitud=MAX_LONGITUD_NOMBRE_PRESUPUESTO,
            ),
        )
        object.__setattr__(
            self,
            "etiqueta",
            normalizar_slug(self.etiqueta, campo="etiqueta"),
        )
        object.__setattr__(
            self,
            "monto_cop",
            validar_monto_cop(self.monto_cop, campo="monto_cop"),
        )
        desde_valido, hasta_valido = validar_rango_presupuesto(self.desde, self.hasta)
        object.__setattr__(self, "desde", desde_valido)
        object.__setattr__(self, "hasta", hasta_valido)
        if self.created_at is not None:
            object.__setattr__(
                self,
                "created_at",
                validar_datetime_utc(self.created_at, campo="created_at"),
            )
        if self.updated_at is not None:
            object.__setattr__(
                self,
                "updated_at",
                validar_datetime_utc(self.updated_at, campo="updated_at"),
            )
