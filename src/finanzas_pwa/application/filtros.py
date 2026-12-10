"""Utilidades puras de filtros, resolución de rangos de fecha y etiquetas en application/."""

import calendar
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum

from finanzas_pwa.application.puertos import EtiquetaRepositoryPort, FiltroGastos
from finanzas_pwa.domain import (
    MAX_LONGITUD_NOMBRE_ETIQUETA,
    Beneficiario,
    Categoria,
    Etiqueta,
    MetodoPago,
    Pagador,
    ValidacionDominioError,
    fecha_actual_bogota,
    normalizar_slug,
    validar_booleano,
    validar_catalogo,
)

type RelojUtc = Callable[[], datetime]

_PATRON_MES = re.compile(r"^(\d{4})-(\d{2})$")


class RangoRapido(StrEnum):
    """Filtros rápidos soportados para el dashboard y exportación (@supuesto §8.2)."""

    MES_ACTUAL = "mes_actual"
    MES_ANTERIOR = "mes_anterior"
    ULTIMOS_30_DIAS = "ultimos_30_dias"


@dataclass(frozen=True)
class ConsultaAnalitica:
    """Criterios de rango y filtros combinables para analítica y exportación."""

    rango_rapido: RangoRapido | str | None = None
    mes: str | None = None
    desde: date | None = None
    hasta: date | None = None
    etiqueta: str | None = None
    categoria: Categoria | None = None
    beneficiario: Beneficiario | None = None
    pagado_por: Pagador | None = None
    metodo_pago: MetodoPago | None = None
    es_hormiga: bool | None = None
    es_fijo: bool | None = None


def obtener_ahora_utc(reloj_utc: RelojUtc | None) -> datetime:
    """Retorna el instante actual en UTC usando el reloj inyectado o el reloj del sistema."""
    if reloj_utc is not None:
        instante = reloj_utc()
        if instante.tzinfo is None:
            raise ValidacionDominioError(
                "El reloj inyectado debe emitir fechas con zona horaria explícita.",
                campo="reloj_utc",
            )
        return instante.astimezone(UTC)
    return datetime.now(UTC)


def _validar_fecha_opcional(valor: date | None, *, campo: str) -> date | None:
    """Valida que un límite de fecha opcional sea una instancia pura de date."""
    if valor is None:
        return None
    if not isinstance(valor, date) or isinstance(valor, datetime):
        raise ValidacionDominioError(
            f"El campo '{campo}' debe ser una fecha válida en formato YYYY-MM-DD.",
            campo=campo,
        )
    return valor


def parsear_mes_yyyy_mm(mes: str, *, campo: str = "mes") -> tuple[date, date]:
    """Convierte un mes en formato YYYY-MM a su rango inclusivo (primer_dia, ultimo_dia)."""
    if not isinstance(mes, str):
        raise ValidacionDominioError(
            "El mes debe ser una cadena con formato YYYY-MM.",
            campo=campo,
        )
    coincidencia = _PATRON_MES.fullmatch(mes.strip())
    if coincidencia is None:
        raise ValidacionDominioError(
            "El mes debe tener el formato YYYY-MM (por ejemplo, 2026-12).",
            campo=campo,
        )
    anio = int(coincidencia.group(1))
    mes_num = int(coincidencia.group(2))
    if anio < 1 or not 1 <= mes_num <= 12:
        raise ValidacionDominioError(
            "El mes debe corresponder a un mes calendario válido entre 01 y 12.",
            campo=campo,
        )
    ultimo_dia = calendar.monthrange(anio, mes_num)[1]
    return date(anio, mes_num, 1), date(anio, mes_num, ultimo_dia)


def _rango_mes_calendario(anio: int, mes: int) -> tuple[date, date]:
    """Construye el rango inclusivo (primer día, último día) de un mes calendario."""
    ultimo_dia = calendar.monthrange(anio, mes)[1]
    return date(anio, mes, 1), date(anio, mes, ultimo_dia)


def calcular_periodo_anterior_equivalente(desde: date, hasta: date) -> tuple[date, date]:
    """Calcula el periodo anterior equivalente (mes anterior o ventana previa contigua)."""
    es_mes_completo = (
        desde.year == hasta.year
        and desde.month == hasta.month
        and desde.day == 1
        and hasta.day == calendar.monthrange(desde.year, desde.month)[1]
    )
    if es_mes_completo:
        if desde.month == 1:
            return _rango_mes_calendario(desde.year - 1, 12)
        return _rango_mes_calendario(desde.year, desde.month - 1)
    dias_periodo = (hasta - desde).days + 1
    return desde - timedelta(days=dias_periodo), desde - timedelta(days=1)


def calcular_ventana_ultimos_6_meses(hasta: date) -> tuple[date, date]:
    """Calcula (primer_dia_hace_5_meses, ultimo_dia_mes_hasta) cubriendo 6 meses calendario."""
    indice_fin = hasta.year * 12 + (hasta.month - 1)
    indice_inicio = indice_fin - 5
    anio_inicio, mes_inicio_cero = divmod(indice_inicio, 12)
    primer_dia, _ = _rango_mes_calendario(anio_inicio, mes_inicio_cero + 1)
    _, ultimo_dia = _rango_mes_calendario(hasta.year, hasta.month)
    return primer_dia, ultimo_dia


def resolver_rango_fechas(
    *,
    rango_rapido: RangoRapido | str | None = None,
    mes: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    ahora_utc: datetime,
) -> tuple[date, date]:
    """Resuelve filtros rápidos (@supuesto §8.2), mes o rangos manuales en America/Bogota."""
    desde_val = _validar_fecha_opcional(desde, campo="desde")
    hasta_val = _validar_fecha_opcional(hasta, campo="hasta")
    hoy_bogota = fecha_actual_bogota(ahora_utc)

    if rango_rapido is not None:
        if mes is not None or desde_val is not None or hasta_val is not None:
            raise ValidacionDominioError(
                "No se puede combinar 'rango_rapido' con 'mes' ni con fechas manuales "
                "'desde'/'hasta'.",
                campo="rango_rapido",
            )
        rango = validar_catalogo(rango_rapido, RangoRapido, campo="rango_rapido")
        if rango is RangoRapido.MES_ACTUAL:
            return _rango_mes_calendario(hoy_bogota.year, hoy_bogota.month)
        if rango is RangoRapido.MES_ANTERIOR:
            if hoy_bogota.month == 1:
                return _rango_mes_calendario(hoy_bogota.year - 1, 12)
            return _rango_mes_calendario(hoy_bogota.year, hoy_bogota.month - 1)
        return hoy_bogota - timedelta(days=29), hoy_bogota

    if mes is not None:
        if desde_val is not None or hasta_val is not None:
            raise ValidacionDominioError(
                "No se puede combinar 'mes' con fechas manuales 'desde'/'hasta'.",
                campo="mes",
            )
        return parsear_mes_yyyy_mm(mes, campo="mes")

    if desde_val is None and hasta_val is None:
        return _rango_mes_calendario(hoy_bogota.year, hoy_bogota.month)

    if desde_val is not None and hasta_val is None:
        hasta_val = hoy_bogota
    elif desde_val is None and hasta_val is not None:
        desde_val = date(hasta_val.year, hasta_val.month, 1)

    assert desde_val is not None and hasta_val is not None
    if desde_val > hasta_val:
        raise ValidacionDominioError(
            "La fecha inicial 'desde' no puede ser posterior a la fecha final 'hasta'.",
            campo="desde",
        )
    return desde_val, hasta_val


def resolver_filtro_consulta(
    consulta: ConsultaAnalitica,
    *,
    ahora_utc: datetime,
) -> tuple[FiltroGastos, date, date]:
    """Valida filtros combinables y resuelve el rango efectivo de consulta analítica/exportación."""
    periodo_desde, periodo_hasta = resolver_rango_fechas(
        rango_rapido=consulta.rango_rapido,
        mes=consulta.mes,
        desde=consulta.desde,
        hasta=consulta.hasta,
        ahora_utc=ahora_utc,
    )
    etiqueta_slug = (
        normalizar_slug(consulta.etiqueta, campo="etiqueta")
        if consulta.etiqueta is not None
        else None
    )
    categoria = (
        validar_catalogo(consulta.categoria, Categoria, campo="categoria")
        if consulta.categoria is not None
        else None
    )
    beneficiario = (
        validar_catalogo(consulta.beneficiario, Beneficiario, campo="beneficiario")
        if consulta.beneficiario is not None
        else None
    )
    pagado_por = (
        validar_catalogo(consulta.pagado_por, Pagador, campo="pagado_por")
        if consulta.pagado_por is not None
        else None
    )
    metodo_pago = (
        validar_catalogo(consulta.metodo_pago, MetodoPago, campo="metodo_pago")
        if consulta.metodo_pago is not None
        else None
    )
    es_hormiga = (
        validar_booleano(consulta.es_hormiga, campo="es_hormiga")
        if consulta.es_hormiga is not None
        else None
    )
    es_fijo = (
        validar_booleano(consulta.es_fijo, campo="es_fijo")
        if consulta.es_fijo is not None
        else None
    )
    filtro = FiltroGastos(
        desde=periodo_desde,
        hasta=periodo_hasta,
        etiqueta=etiqueta_slug,
        categoria=categoria,
        beneficiario=beneficiario,
        pagado_por=pagado_por,
        metodo_pago=metodo_pago,
        es_hormiga=es_hormiga,
        es_fijo=es_fijo,
    )
    return filtro, periodo_desde, periodo_hasta


def resolver_etiquetas_idempotente(
    etiquetas_crudas: Sequence[str],
    slugs_validados: tuple[str, ...],
    etiqueta_repo: EtiquetaRepositoryPort,
) -> None:
    """Garantiza la existencia en repositorio de cada slug preservando el nombre visible inicial."""
    nombres_por_slug: dict[str, str] = {}
    for cruda in etiquetas_crudas:
        slug = normalizar_slug(cruda, campo="etiquetas")
        if slug not in nombres_por_slug:
            nombres_por_slug[slug] = cruda.strip()[:MAX_LONGITUD_NOMBRE_ETIQUETA]

    for slug in slugs_validados:
        nombre_visible = nombres_por_slug.get(slug, slug)
        etiqueta_repo.obtener_o_crear(Etiqueta.crear(nombre_visible))
