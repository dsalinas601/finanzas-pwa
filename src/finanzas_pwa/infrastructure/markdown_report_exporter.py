"""Adaptador en memoria MarkdownReportExporter determinista en 12 secciones para IA."""

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime

from finanzas_pwa.application.puertos import FiltroGastos
from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    DesgloseItem,
    EstadoPresupuesto,
    Gasto,
    MetodoPago,
    Pagador,
    ResumenAnalitico,
    ValidacionDominioError,
)

MARKDOWN_MEDIA_TYPE = "text/markdown; charset=utf-8"
MARKDOWN_EXTENSION = "md"
TIPO_REPORTE_MARKDOWN = "reporte_gastos_finanzas_pwa"
VERSION_FORMATO_MARKDOWN = "1.0"
ZONA_HORARIA_REPORTE = "America/Bogota"
MONEDA_REPORTE = "COP"

type RelojUtc = Callable[[], datetime]


def _normalizar_utc(instante: datetime, *, campo: str) -> datetime:
    """Valida que una marca temporal incluya zona horaria y la convierte a UTC."""
    if instante.tzinfo is None:
        raise ValidacionDominioError(
            "La marca temporal de generación debe incluir zona horaria explícita.",
            campo=campo,
        )
    return instante.astimezone(UTC)


def _formatear_utc(instante: datetime | None) -> str:
    """Serializa un datetime con zona horaria en formato UTC ISO-8601 terminando en Z."""
    if instante is None:
        return ""
    return instante.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _formatear_valor_yaml(valor: date | str | bool | None) -> str:
    """Formatea un escalar YAML de forma determinista y segura."""
    if valor is None:
        return "null"
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, date):
        return f'"{valor.isoformat()}"'
    escapado = valor.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escapado}"'


def _escapar_celda_markdown(texto: str) -> str:
    """Escapa pipes y saltos de línea para evitar que un valor rompa una tabla Markdown."""
    sin_crlf = texto.replace("\r\n", "\n").replace("\r", "\n")
    return sin_crlf.replace("|", r"\|").replace("\n", "<br>")


def _renderizar_front_matter(
    resumen: ResumenAnalitico,
    *,
    filtros: FiltroGastos | None,
    generado_en_utc: datetime,
    total_registros: int,
) -> list[str]:
    """Sección 1: Front matter YAML con metadatos y filtros aplicados."""
    filtro = filtros if filtros is not None else FiltroGastos()
    return [
        "---",
        f"tipo: {TIPO_REPORTE_MARKDOWN}",
        f'version_formato: "{VERSION_FORMATO_MARKDOWN}"',
        f'generado_en: "{_formatear_utc(generado_en_utc)}"',
        f"zona_horaria: {ZONA_HORARIA_REPORTE}",
        f"moneda: {MONEDA_REPORTE}",
        f'periodo_desde: "{resumen.periodo_desde.isoformat()}"',
        f'periodo_hasta: "{resumen.periodo_hasta.isoformat()}"',
        "filtros_aplicados:",
        f"  desde: {_formatear_valor_yaml(filtro.desde)}",
        f"  hasta: {_formatear_valor_yaml(filtro.hasta)}",
        f"  etiqueta: {_formatear_valor_yaml(filtro.etiqueta)}",
        (
            "  categoria: "
            f"{_formatear_valor_yaml(filtro.categoria.value if filtro.categoria else None)}"
        ),
        (
            "  beneficiario: "
            f"{_formatear_valor_yaml(filtro.beneficiario.value if filtro.beneficiario else None)}"
        ),
        (
            "  pagado_por: "
            f"{_formatear_valor_yaml(filtro.pagado_por.value if filtro.pagado_por else None)}"
        ),
        (
            "  metodo_pago: "
            f"{_formatear_valor_yaml(filtro.metodo_pago.value if filtro.metodo_pago else None)}"
        ),
        f"  es_hormiga: {_formatear_valor_yaml(filtro.es_hormiga)}",
        f"  es_fijo: {_formatear_valor_yaml(filtro.es_fijo)}",
        f"total_registros: {total_registros}",
        "---",
    ]


def _renderizar_contexto_y_diccionario() -> list[str]:
    """Sección 2: Contexto del hogar, diccionario de campos y semántica de catálogos."""
    categorias = ", ".join(item.value for item in Categoria)
    beneficiarios = ", ".join(item.value for item in Beneficiario)
    pagadores = ", ".join(item.value for item in Pagador)
    metodos = ", ".join(item.value for item in MetodoPago)
    return [
        "## Contexto y diccionario de datos",
        "",
        (
            "Este reporte resume gastos personales y familiares de Daniel y Lina en pesos "
            "colombianos (`COP`, enteros sin decimales). Todos los rangos y agrupaciones "
            "temporales se calculan sobre la fecha local `fecha` en `America/Bogota`, "
            "mientras que `created_at` y `updated_at` registran auditoría en UTC."
        ),
        "",
        "- `id`: identificador numérico del movimiento.",
        "- `fecha`: fecha local del gasto en `America/Bogota` (`YYYY-MM-DD`).",
        "- `descripcion`: descripción corta del gasto (1 a 160 caracteres).",
        "- `monto_cop`: valor entero del gasto en pesos colombianos (`COP`).",
        f"- `categoria`: clasificación única obligatoria ({categorias}).",
        (
            "- `etiquetas`: lista opcional de contextos transversales normalizados en slug "
            "(separados por `|` en tablas). Un mismo gasto puede tener múltiples etiquetas, "
            "por lo que una etiqueta puede sumar en varios desgloses a la vez y los totales "
            "por etiqueta no son excluyentes."
        ),
        (
            f"- `beneficiario`: destinatario del gasto ({beneficiarios}). "
            "`Familia` corresponde a familia externa al núcleo Daniel-Lina-Liam "
            "(padres, hermanos, etc.)."
        ),
        (
            f"- `pagado_por`: origen del pago ({pagadores}). "
            "`Compartido` indica pago realizado desde el bolsillo familiar común."
        ),
        f"- `metodo_pago`: medio de pago utilizado ({metodos}).",
        (
            "- `es_hormiga`: indicador booleano (`true`/`false`) para gasto pequeño recurrente "
            "marcado manualmente de forma independiente a la categoría y a las etiquetas."
        ),
        (
            "- `es_fijo`: indicador booleano (`true`/`false`) para distinguir compromisos "
            "fijos recurrentes (arriendo, servicios, colegio) de gastos variables."
        ),
        "- `notas`: observaciones opcionales adicionales del gasto.",
        "- `creado_por_id` / `actualizado_por_id`: trazabilidad de usuario creador y editor.",
        "- `created_at` / `updated_at`: marcas temporales de auditoría en UTC ISO-8601.",
    ]


def _renderizar_resumen_general(resumen: ResumenAnalitico) -> list[str]:
    """Sección 3: Indicadores generales del periodo y gastos hormiga."""
    return [
        "## Resumen general",
        "",
        "| metrica | valor |",
        "| --- | --- |",
        (
            f"| Periodo analizado | {resumen.periodo_desde.isoformat()} a "
            f"{resumen.periodo_hasta.isoformat()} ({resumen.dias_periodo} días) |"
        ),
        f"| Días transcurridos | {resumen.dias_transcurridos} |",
        f"| Total general (COP) | {resumen.total_cop} |",
        f"| Conteo de movimientos | {resumen.conteo} |",
        f"| Ticket promedio (COP) | {resumen.ticket_promedio_cop:.2f} |",
        f"| Gasto diario promedio (COP) | {resumen.gasto_diario_promedio_cop:.2f} |",
        f"| Total gastos hormiga (COP) | {resumen.total_hormiga_cop} |",
        f"| Conteo gastos hormiga | {resumen.conteo_hormiga} |",
        f"| Porcentaje gastos hormiga | {resumen.porcentaje_hormiga:.2f}% |",
        f"| Total gastos fijos (COP) | {resumen.total_fijo_cop} |",
        f"| Conteo gastos fijos | {resumen.conteo_fijo} |",
        f"| Porcentaje gastos fijos | {resumen.porcentaje_fijo:.2f}% |",
        f"| Total gastos variables (COP) | {resumen.total_variable_cop} |",
    ]


def _renderizar_tabla_desglose(
    columna: str,
    items: Sequence[DesgloseItem],
    *,
    mensaje_vacio: str,
) -> list[str]:
    """Construye una tabla estándar `clave | total | % | conteo | promedio`."""
    if not items:
        return [mensaje_vacio]
    lineas = [
        f"| {columna} | total | % | conteo | promedio |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for item in items:
        clave = _escapar_celda_markdown(item.clave)
        lineas.append(
            f"| {clave} | {item.total_cop} | {item.porcentaje:.2f}% | "
            f"{item.conteo} | {item.promedio_cop:.2f} |"
        )
    return lineas


def _renderizar_desglose_categoria(resumen: ResumenAnalitico) -> list[str]:
    """Sección 4: Desglose por categoría ordenado por total descendente."""
    lineas = ["## Desglose por categoría", ""]
    lineas.extend(
        _renderizar_tabla_desglose(
            "categoria",
            resumen.por_categoria,
            mensaje_vacio="_Sin registros en el periodo._",
        )
    )
    return lineas


def _renderizar_desglose_etiqueta(resumen: ResumenAnalitico) -> list[str]:
    """Sección 5: Desglose por etiqueta con nota explícita de totales no excluyentes."""
    lineas = [
        "## Desglose por etiqueta",
        "",
        (
            "> Nota: Los totales por etiqueta no son excluyentes; un gasto con múltiples "
            "etiquetas suma su monto completo en cada una de ellas sin duplicar el total general."
        ),
        "",
    ]
    lineas.extend(
        _renderizar_tabla_desglose(
            "etiqueta",
            resumen.por_etiqueta,
            mensaje_vacio="_Sin etiquetas registradas en los movimientos del periodo._",
        )
    )
    return lineas


def _renderizar_desgloses_dimensiones(resumen: ResumenAnalitico) -> list[str]:
    """Sección 6: Desgloses por beneficiario, por pagador y por método de pago."""
    lineas = [
        "## Desglose por beneficiario, pagador y método de pago",
        "",
        "### Por beneficiario",
        "",
    ]
    lineas.extend(
        _renderizar_tabla_desglose(
            "beneficiario",
            resumen.por_beneficiario,
            mensaje_vacio="_Sin registros en el periodo._",
        )
    )
    lineas.extend(
        [
            "",
            "### Por pagador",
            "",
            (
                "> Nota: Este desglose sirve de insumo para la conciliación externa del "
                "bolsillo familiar (`Compartido`); esta aplicación no calcula saldos ni "
                "devoluciones entre pagadores."
            ),
            "",
        ]
    )
    lineas.extend(
        _renderizar_tabla_desglose(
            "pagador",
            resumen.por_pagador,
            mensaje_vacio="_Sin registros en el periodo._",
        )
    )
    lineas.extend(["", "### Por método de pago", ""])
    lineas.extend(
        _renderizar_tabla_desglose(
            "metodo_pago",
            resumen.por_metodo_pago,
            mensaje_vacio="_Sin registros en el periodo._",
        )
    )
    return lineas


def _renderizar_serie_mensual(resumen: ResumenAnalitico) -> list[str]:
    """Sección 7: Serie mensual para todos los meses del rango con variación porcentual."""
    lineas = [
        "## Serie mensual",
        "",
        "| mes | total | conteo | total_hormiga | variacion_pct |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for item in resumen.serie_mensual:
        variacion = "N/A" if item.variacion_pct is None else f"{item.variacion_pct:.2f}%"
        lineas.append(
            f"| {item.mes} | {item.total_cop} | {item.conteo} | "
            f"{item.total_hormiga_cop} | {variacion} |"
        )
    return lineas


def _renderizar_gastos_hormiga(resumen: ResumenAnalitico) -> list[str]:
    """Sección 8: Resumen de gastos hormiga y top 10 descripciones por monto acumulado."""
    lineas = [
        "## Gastos hormiga",
        "",
        (
            f"- Total gastos hormiga (COP): {resumen.total_hormiga_cop}\n"
            f"- Conteo gastos hormiga: {resumen.conteo_hormiga}\n"
            f"- Porcentaje sobre total general: {resumen.porcentaje_hormiga:.2f}%"
        ),
        "",
    ]
    if not resumen.top_hormiga:
        lineas.append("_No se registraron gastos hormiga en el periodo._")
        return lineas

    lineas.extend(
        [
            "| # | descripcion | monto_acumulado | conteo |",
            "| ---: | --- | ---: | ---: |",
        ]
    )
    for indice, item in enumerate(resumen.top_hormiga, start=1):
        descripcion = _escapar_celda_markdown(item.descripcion)
        lineas.append(f"| {indice} | {descripcion} | {item.monto_acumulado_cop} | {item.conteo} |")
    return lineas


def _renderizar_gastos_recurrentes(resumen: ResumenAnalitico) -> list[str]:
    """Sección 9: Descripciones normalizadas repetidas >= 3 veces en el periodo."""
    lineas = ["## Gastos recurrentes", ""]
    if not resumen.gastos_recurrentes:
        lineas.append("_No se identificaron gastos recurrentes (>= 3 apariciones) en el periodo._")
        return lineas

    lineas.extend(
        [
            "| descripcion_normalizada | frecuencia | monto_acumulado | promedio |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for item in resumen.gastos_recurrentes:
        desc_norm = _escapar_celda_markdown(item.descripcion_normalizada)
        lineas.append(
            f"| {desc_norm} | {item.frecuencia} | {item.monto_acumulado_cop} | "
            f"{item.promedio_cop:.2f} |"
        )
    return lineas


def _renderizar_top_gastos_individuales(resumen: ResumenAnalitico) -> list[str]:
    """Sección 10: Top 10 gastos individuales más altos del periodo."""
    lineas = ["## Top 10 gastos individuales más altos", ""]
    if not resumen.top_gastos_individuales:
        lineas.append("_No se registraron movimientos en el periodo._")
        return lineas

    lineas.extend(
        [
            (
                "| # | fecha | descripcion | monto_cop | categoria | beneficiario | "
                "pagado_por | metodo_pago | etiquetas |"
            ),
            "| ---: | --- | --- | ---: | --- | --- | --- | --- | --- |",
        ]
    )
    for indice, gasto in enumerate(resumen.top_gastos_individuales, start=1):
        descripcion = _escapar_celda_markdown(gasto.descripcion)
        etiquetas = _escapar_celda_markdown("|".join(gasto.etiquetas))
        lineas.append(
            f"| {indice} | {gasto.fecha.isoformat()} | {descripcion} | {gasto.monto_cop} | "
            f"{_escapar_celda_markdown(gasto.categoria.value)} | "
            f"{_escapar_celda_markdown(gasto.beneficiario.value)} | "
            f"{_escapar_celda_markdown(gasto.pagado_por.value)} | "
            f"{_escapar_celda_markdown(gasto.metodo_pago.value)} | {etiquetas} |"
        )
    return lineas


def _renderizar_detalle_movimientos(gastos: Sequence[Gasto]) -> list[str]:
    """Sección 11: Detalle completo de movimientos filtrados en tabla Markdown."""
    lineas = ["## Detalle completo de movimientos", ""]
    if not gastos:
        lineas.append("_No se registraron movimientos en el periodo._")
        return lineas

    lineas.extend(
        [
            (
                "| id | fecha | descripcion | monto_cop | categoria | etiquetas | "
                "beneficiario | pagado_por | metodo_pago | es_hormiga | es_fijo | notas | "
                "creado_por_id | actualizado_por_id | created_at | updated_at |"
            ),
            (
                "| ---: | --- | --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- | "
                "---: | ---: | --- | --- |"
            ),
        ]
    )
    for gasto in gastos:
        celdas = (
            "" if gasto.id is None else str(gasto.id),
            gasto.fecha.isoformat(),
            _escapar_celda_markdown(gasto.descripcion),
            str(gasto.monto_cop),
            _escapar_celda_markdown(gasto.categoria.value),
            _escapar_celda_markdown("|".join(gasto.etiquetas)),
            _escapar_celda_markdown(gasto.beneficiario.value),
            _escapar_celda_markdown(gasto.pagado_por.value),
            _escapar_celda_markdown(gasto.metodo_pago.value),
            "true" if gasto.es_hormiga else "false",
            "true" if gasto.es_fijo else "false",
            "" if gasto.notas is None else _escapar_celda_markdown(gasto.notas),
            "" if gasto.creado_por_id is None else str(gasto.creado_por_id),
            "" if gasto.actualizado_por_id is None else str(gasto.actualizado_por_id),
            _formatear_utc(gasto.created_at),
            _formatear_utc(gasto.updated_at),
        )
        lineas.append("| " + " | ".join(celdas) + " |")
    return lineas


def _renderizar_presupuestos_periodo(
    presupuestos: Sequence[EstadoPresupuesto],
) -> list[str]:
    """Sección 12: Presupuestos que intersectan el periodo exportado en tabla determinista."""
    lineas = ["## Presupuestos del periodo", ""]
    if not presupuestos:
        lineas.append("_No se registraron presupuestos para el periodo._")
        return lineas

    lineas.extend(
        [
            (
                "| nombre | etiqueta | desde | hasta | monto_cop | gastado_cop | restante_cop | "
                "porcentaje_consumido | porcentaje_tiempo | fase | semaforo | conteo_gastos |"
            ),
            ("| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- | ---: |"),
        ]
    )
    for item in presupuestos:
        presupuesto = item.presupuesto
        celdas = (
            _escapar_celda_markdown(presupuesto.nombre),
            _escapar_celda_markdown(presupuesto.etiqueta),
            presupuesto.desde.isoformat(),
            presupuesto.hasta.isoformat(),
            str(presupuesto.monto_cop),
            str(item.gastado_cop),
            str(item.restante_cop),
            f"{item.porcentaje_consumido:.2f}%",
            f"{item.porcentaje_tiempo:.2f}%",
            item.fase.value,
            item.semaforo.value,
            str(item.conteo_gastos),
        )
        lineas.append("| " + " | ".join(celdas) + " |")
    return lineas


class MarkdownReportExporter:
    """Genera reportes Markdown deterministas en memoria con 12 secciones para análisis con IA."""

    def __init__(self, *, reloj_utc: RelojUtc | None = None) -> None:
        self._reloj_utc = reloj_utc

    @property
    def media_type(self) -> str:
        """Tipo MIME HTTP para descargas Markdown UTF-8."""
        return MARKDOWN_MEDIA_TYPE

    @property
    def extension(self) -> str:
        """Extensión de archivo sin punto para reportes Markdown."""
        return MARKDOWN_EXTENSION

    def _resolver_generado_en(self, generado_en: datetime | None) -> datetime:
        """Determina la marca temporal UTC de generación sin depender del reloj si se inyecta."""
        if generado_en is not None:
            return _normalizar_utc(generado_en, campo="generado_en")
        if self._reloj_utc is not None:
            return _normalizar_utc(self._reloj_utc(), campo="generado_en")
        return datetime.now(UTC)

    def exportar(
        self,
        gastos: Sequence[Gasto],
        resumen: ResumenAnalitico,
        *,
        filtros: FiltroGastos | None = None,
        generado_en: datetime | None = None,
        presupuestos: Sequence[EstadoPresupuesto] = (),
    ) -> bytes:
        """Serializa en memoria el reporte determinista de 12 secciones en UTF-8."""
        generado_en_utc = self._resolver_generado_en(generado_en)
        secciones: tuple[list[str], ...] = (
            _renderizar_front_matter(
                resumen,
                filtros=filtros,
                generado_en_utc=generado_en_utc,
                total_registros=len(gastos),
            ),
            _renderizar_contexto_y_diccionario(),
            _renderizar_resumen_general(resumen),
            _renderizar_desglose_categoria(resumen),
            _renderizar_desglose_etiqueta(resumen),
            _renderizar_desgloses_dimensiones(resumen),
            _renderizar_serie_mensual(resumen),
            _renderizar_gastos_hormiga(resumen),
            _renderizar_gastos_recurrentes(resumen),
            _renderizar_top_gastos_individuales(resumen),
            _renderizar_detalle_movimientos(gastos),
            _renderizar_presupuestos_periodo(presupuestos),
        )
        contenido = "\n\n".join("\n".join(bloque) for bloque in secciones) + "\n"
        return contenido.encode("utf-8")
