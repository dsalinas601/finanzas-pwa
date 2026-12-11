"""Reglas puras de validación, normalización de slugs, fechas y paleta fija."""

import re
import unicodedata
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from finanzas_pwa.domain.excepciones import ValidacionDominioError

MONTO_MIN_COP = 1
MONTO_MAX_COP = 100_000_000
MAX_LONGITUD_DESCRIPCION = 160
MAX_LONGITUD_NOTAS = 500
MAX_ETIQUETAS_POR_GASTO = 10
MAX_LONGITUD_SLUG = 40
MAX_LONGITUD_NOMBRE_ETIQUETA = 60
MAX_LONGITUD_NOMBRE_USUARIO = 80
MAX_LONGITUD_NOMBRE_PLANTILLA = 80
MAX_LONGITUD_NOMBRE_PRESUPUESTO = 80
MAX_DIAS_PRESUPUESTO = 366
MAX_DIAS_FUTURO_GASTO = 1

ZONA_HORARIA_BOGOTA = ZoneInfo("America/Bogota")

PALETA_COLORES_ETIQUETAS: tuple[str, ...] = (
    "#2563EB",
    "#059669",
    "#D97706",
    "#DC2626",
    "#7C3AED",
    "#0891B2",
    "#DB2777",
    "#4F46E5",
    "#65A30D",
    "#EA580C",
)

_PATRON_ESPACIOS = re.compile(r"\s+")
_PATRON_NO_SLUG = re.compile(r"[^a-z0-9-]")
_PATRON_GUIONES_MULTIPLES = re.compile(r"-{2,}")
_PATRON_COLOR_HEX = re.compile(r"^#[0-9A-F]{6}$")
_PATRON_USERNAME = re.compile(r"^[a-z0-9._-]{2,50}$")


def normalizar_slug(texto: str, *, campo: str = "slug") -> str:
    """Normaliza un texto al formato de slug estricto ^[a-z0-9-]{1,40}$."""
    if not isinstance(texto, str):
        raise ValidacionDominioError(
            "El texto de la etiqueta debe ser una cadena válida.",
            campo=campo,
        )

    sin_tildes = "".join(
        caracter
        for caracter in unicodedata.normalize("NFKD", texto.strip().lower())
        if not unicodedata.combining(caracter)
    )
    con_guiones = _PATRON_ESPACIOS.sub("-", sin_tildes)
    solo_permitidos = _PATRON_NO_SLUG.sub("", con_guiones)
    slug = _PATRON_GUIONES_MULTIPLES.sub("-", solo_permitidos).strip("-")

    if not slug:
        raise ValidacionDominioError(
            "El slug de la etiqueta no puede quedar vacío tras normalizar.",
            campo=campo,
        )
    if len(slug) > MAX_LONGITUD_SLUG:
        raise ValidacionDominioError(
            f"El slug de la etiqueta no puede superar {MAX_LONGITUD_SLUG} caracteres.",
            campo=campo,
        )
    return slug


def asignar_color_etiqueta(clave: str | int) -> str:
    """Asigna de forma determinista un color hexadecimal de la paleta fija."""
    if isinstance(clave, int) and not isinstance(clave, bool):
        return PALETA_COLORES_ETIQUETAS[clave % len(PALETA_COLORES_ETIQUETAS)]
    if not isinstance(clave, str):
        raise ValidacionDominioError(
            "La clave para asignar color debe ser texto o un índice entero.",
            campo="slug",
        )
    slug = normalizar_slug(clave, campo="slug")
    indice = sum((pos + 1) * ord(ch) for pos, ch in enumerate(slug)) % len(PALETA_COLORES_ETIQUETAS)
    return PALETA_COLORES_ETIQUETAS[indice]


def validar_color_hex(color: str, *, campo: str = "color") -> str:
    """Valida y normaliza un color hexadecimal #RRGGBB."""
    if not isinstance(color, str):
        raise ValidacionDominioError(
            "El color debe ser una cadena hexadecimal con formato #RRGGBB.",
            campo=campo,
        )
    limpio = color.strip().upper()
    if _PATRON_COLOR_HEX.fullmatch(limpio) is None:
        raise ValidacionDominioError(
            "El color debe tener formato hexadecimal válido #RRGGBB.",
            campo=campo,
        )
    return limpio


def validar_monto_cop(monto: int, *, campo: str = "monto_cop") -> int:
    """Valida que el monto en COP sea entero (no bool) dentro de 1..100.000.000."""
    if isinstance(monto, bool) or not isinstance(monto, int):
        raise ValidacionDominioError(
            "El monto en COP debe ser un número entero.",
            campo=campo,
        )
    if monto < MONTO_MIN_COP or monto > MONTO_MAX_COP:
        raise ValidacionDominioError(
            f"El monto en COP debe estar entre {MONTO_MIN_COP} y {MONTO_MAX_COP}.",
            campo=campo,
        )
    return monto


def validar_texto_requerido(texto: str, *, campo: str, max_longitud: int) -> str:
    """Recorta espacios y valida que un texto requerido no sea vacío ni exceda el máximo."""
    if not isinstance(texto, str):
        raise ValidacionDominioError(
            f"El campo '{campo}' debe ser texto.",
            campo=campo,
        )
    limpio = texto.strip()
    if not limpio:
        raise ValidacionDominioError(
            f"El campo '{campo}' es obligatorio y no puede estar vacío.",
            campo=campo,
        )
    if len(limpio) > max_longitud:
        raise ValidacionDominioError(
            f"El campo '{campo}' no puede superar {max_longitud} caracteres.",
            campo=campo,
        )
    return limpio


def validar_notas(notas: str | None, *, campo: str = "notas") -> str | None:
    """Valida notas opcionales (máximo 500 caracteres tras recorte)."""
    if notas is None:
        return None
    if not isinstance(notas, str):
        raise ValidacionDominioError(
            "Las notas deben ser texto.",
            campo=campo,
        )
    limpio = notas.strip()
    if not limpio:
        return None
    if len(limpio) > MAX_LONGITUD_NOTAS:
        raise ValidacionDominioError(
            f"Las notas no pueden superar {MAX_LONGITUD_NOTAS} caracteres.",
            campo=campo,
        )
    return limpio


def validar_etiquetas_slugs(
    etiquetas: Sequence[str],
    *,
    campo: str = "etiquetas",
) -> tuple[str, ...]:
    """Valida la cantidad máxima (10), normaliza slugs y deduplica preservando orden."""
    if isinstance(etiquetas, (str, bytes)) or not isinstance(etiquetas, Sequence):
        raise ValidacionDominioError(
            "Las etiquetas deben ser una lista o tupla de textos.",
            campo=campo,
        )
    if len(etiquetas) > MAX_ETIQUETAS_POR_GASTO:
        raise ValidacionDominioError(
            f"No se permiten más de {MAX_ETIQUETAS_POR_GASTO} etiquetas.",
            campo=campo,
        )
    normalizadas = [normalizar_slug(etiqueta, campo=campo) for etiqueta in etiquetas]
    return tuple(dict.fromkeys(normalizadas))


def validar_catalogo[T: StrEnum](valor: object, catalogo: type[T], *, campo: str) -> T:
    """Valida que el valor pertenezca al catálogo cerrado Enum indicado."""
    if isinstance(valor, catalogo):
        return valor
    if isinstance(valor, str):
        try:
            return catalogo(valor)
        except ValueError as err:
            raise ValidacionDominioError(
                f"El valor '{valor}' no pertenece al catálogo permitido para '{campo}'.",
                campo=campo,
            ) from err
    raise ValidacionDominioError(
        f"El campo '{campo}' debe pertenecer a su catálogo permitido.",
        campo=campo,
    )


def validar_booleano(valor: bool, *, campo: str) -> bool:
    """Valida que el valor sea estrictamente booleano."""
    if not isinstance(valor, bool):
        raise ValidacionDominioError(
            f"El campo '{campo}' debe ser un valor booleano.",
            campo=campo,
        )
    return valor


def validar_id_positivo(valor: int, *, campo: str) -> int:
    """Valida que un identificador sea un entero positivo (rechazando bool)."""
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        raise ValidacionDominioError(
            f"El campo '{campo}' debe ser un entero positivo.",
            campo=campo,
        )
    return valor


def validar_datetime_utc(valor: datetime, *, campo: str) -> datetime:
    """Valida que una marca temporal sea datetime con zona horaria."""
    if not isinstance(valor, datetime) or valor.tzinfo is None:
        raise ValidacionDominioError(
            f"El campo '{campo}' debe incluir zona horaria explícita.",
            campo=campo,
        )
    return valor


def fecha_actual_bogota(ahora: datetime) -> date:
    """Convierte un instante inyectado con zona horaria a fecha local America/Bogota."""
    if not isinstance(ahora, datetime) or ahora.tzinfo is None:
        raise ValidacionDominioError(
            "La marca temporal de referencia debe incluir zona horaria.",
            campo="fecha_referencia",
        )
    return ahora.astimezone(ZONA_HORARIA_BOGOTA).date()


def validar_fecha_gasto(
    fecha: date,
    *,
    fecha_referencia: date | None = None,
    campo: str = "fecha",
) -> date:
    """Valida fecha local y, si se inyecta fecha_referencia, impide superar +1 día."""
    if not isinstance(fecha, date) or isinstance(fecha, datetime):
        raise ValidacionDominioError(
            "La fecha del gasto debe ser una fecha válida en formato YYYY-MM-DD.",
            campo=campo,
        )
    if fecha_referencia is not None:
        if not isinstance(fecha_referencia, date) or isinstance(fecha_referencia, datetime):
            raise ValidacionDominioError(
                "La fecha de referencia en America/Bogota debe ser una fecha válida.",
                campo="fecha_referencia",
            )
        fecha_maxima = fecha_referencia + timedelta(days=MAX_DIAS_FUTURO_GASTO)
        if fecha > fecha_maxima:
            raise ValidacionDominioError(
                "La fecha del gasto no puede superar 1 día en el futuro respecto a America/Bogota.",
                campo=campo,
            )
    return fecha


def validar_fecha_pura(fecha: date, *, campo: str) -> date:
    """Valida que un valor sea una fecha pura (date y no datetime)."""
    if not isinstance(fecha, date) or isinstance(fecha, datetime):
        raise ValidacionDominioError(
            f"El campo '{campo}' debe ser una fecha válida en formato YYYY-MM-DD.",
            campo=campo,
        )
    return fecha


def validar_rango_presupuesto(desde: date, hasta: date) -> tuple[date, date]:
    """Valida el rango [desde, hasta] de un presupuesto (hasta >= desde, máx. 366 días)."""
    desde_valido = validar_fecha_pura(desde, campo="desde")
    hasta_valido = validar_fecha_pura(hasta, campo="hasta")
    if hasta_valido < desde_valido:
        raise ValidacionDominioError(
            "La fecha 'hasta' no puede ser anterior a 'desde'.",
            campo="hasta",
        )
    dias_totales = (hasta_valido - desde_valido).days + 1
    if dias_totales > MAX_DIAS_PRESUPUESTO:
        raise ValidacionDominioError(
            f"El rango del presupuesto no puede superar {MAX_DIAS_PRESUPUESTO} días.",
            campo="hasta",
        )
    return desde_valido, hasta_valido


def validar_username(username: str, *, campo: str = "username") -> str:
    """Valida y normaliza un nombre de usuario a minúsculas sin espacios."""
    if not isinstance(username, str):
        raise ValidacionDominioError(
            "El nombre de usuario debe ser texto.",
            campo=campo,
        )
    limpio = username.strip().lower()
    if _PATRON_USERNAME.fullmatch(limpio) is None:
        raise ValidacionDominioError(
            "El nombre de usuario debe tener entre 2 y 50 caracteres válidos (a-z, 0-9, ., _, -).",
            campo=campo,
        )
    return limpio
