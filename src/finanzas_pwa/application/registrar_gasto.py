"""Caso de uso RegistrarGasto: CRUD compartido de gastos, etiquetas idempotentes y defaults."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from finanzas_pwa.application.filtros import (
    RelojUtc,
    obtener_ahora_utc,
    parsear_mes_yyyy_mm,
    resolver_etiquetas_idempotente,
)
from finanzas_pwa.application.puertos import (
    EtiquetaRepositoryPort,
    FiltroGastos,
    GastoRepositoryPort,
    UsuarioRepositoryPort,
)
from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    Gasto,
    MetodoPago,
    NoEncontradoError,
    Pagador,
    ValidacionDominioError,
    fecha_actual_bogota,
    normalizar_slug,
    validar_booleano,
    validar_id_positivo,
)


@dataclass(frozen=True)
class DatosGasto:
    """Datos de entrada para crear o editar un gasto en la capa de aplicación."""

    fecha: date
    descripcion: str
    monto_cop: int
    categoria: Categoria
    beneficiario: Beneficiario
    pagado_por: Pagador
    metodo_pago: MetodoPago
    etiquetas: Sequence[str] = ()
    es_hormiga: bool = False
    es_fijo: bool = False
    notas: str | None = None


@dataclass(frozen=True)
class DefaultsFormularioGasto:
    """Valores por defecto del formulario móvil de captura de gastos (§6.2)."""

    fecha: date
    pagado_por: Pagador
    metodo_pago: MetodoPago
    es_hormiga: bool


class RegistrarGasto:
    """Orquesta alta, consulta, edición, eliminación compartida y defaults de gastos."""

    def __init__(
        self,
        gasto_repo: GastoRepositoryPort,
        etiqueta_repo: EtiquetaRepositoryPort,
        *,
        usuario_repo: UsuarioRepositoryPort | None = None,
        reloj_utc: RelojUtc | None = None,
    ) -> None:
        self._gasto_repo = gasto_repo
        self._etiqueta_repo = etiqueta_repo
        self._usuario_repo = usuario_repo
        self._reloj_utc = reloj_utc

    def crear(self, datos: DatosGasto, *, usuario_id: int) -> Gasto:
        """Valida dominio, resuelve etiquetas idempotentemente y crea un gasto con auditoría."""
        usuario_valido = validar_id_positivo(usuario_id, campo="creado_por_id")
        ahora_utc = obtener_ahora_utc(self._reloj_utc)
        hoy_bogota = fecha_actual_bogota(ahora_utc)

        gasto_validado = Gasto(
            fecha=datos.fecha,
            descripcion=datos.descripcion,
            monto_cop=datos.monto_cop,
            categoria=datos.categoria,
            beneficiario=datos.beneficiario,
            pagado_por=datos.pagado_por,
            metodo_pago=datos.metodo_pago,
            etiquetas=tuple(datos.etiquetas),
            es_hormiga=datos.es_hormiga,
            es_fijo=datos.es_fijo,
            notas=datos.notas,
            creado_por_id=usuario_valido,
            actualizado_por_id=usuario_valido,
            created_at=ahora_utc,
            updated_at=ahora_utc,
            fecha_referencia=hoy_bogota,
        )
        resolver_etiquetas_idempotente(
            datos.etiquetas,
            gasto_validado.etiquetas,
            self._etiqueta_repo,
        )
        return self._gasto_repo.crear(gasto_validado)

    def obtener(self, gasto_id: int) -> Gasto:
        """Recupera un gasto compartido por identificador o lanza NoEncontradoError."""
        id_valido = validar_id_positivo(gasto_id, campo="id")
        gasto = self._gasto_repo.obtener_por_id(id_valido)
        if gasto is None:
            raise NoEncontradoError(f"El gasto con id {id_valido} no existe.", campo="id")
        return gasto

    def listar(
        self,
        filtro: FiltroGastos | None = None,
        *,
        mes: str | None = None,
    ) -> tuple[Gasto, ...]:
        """Lista todos los gastos compartidos aplicando filtros combinables opcionales."""
        if filtro is None and mes is None:
            return self._gasto_repo.listar(None)

        filtro_base = filtro if filtro is not None else FiltroGastos()
        desde = filtro_base.desde
        hasta = filtro_base.hasta
        if mes is not None:
            if desde is not None or hasta is not None:
                raise ValidacionDominioError(
                    "No se puede combinar 'mes' con fechas manuales 'desde'/'hasta'.",
                    campo="mes",
                )
            desde, hasta = parsear_mes_yyyy_mm(mes, campo="mes")

        if desde is not None and hasta is not None and desde > hasta:
            raise ValidacionDominioError(
                "La fecha inicial 'desde' no puede ser posterior a la fecha final 'hasta'.",
                campo="desde",
            )

        etiqueta_normalizada = (
            normalizar_slug(filtro_base.etiqueta, campo="etiqueta")
            if filtro_base.etiqueta is not None
            else None
        )
        es_fijo_normalizado = (
            validar_booleano(filtro_base.es_fijo, campo="es_fijo")
            if filtro_base.es_fijo is not None
            else None
        )
        filtro_normalizado = FiltroGastos(
            desde=desde,
            hasta=hasta,
            etiqueta=etiqueta_normalizada,
            categoria=filtro_base.categoria,
            beneficiario=filtro_base.beneficiario,
            pagado_por=filtro_base.pagado_por,
            metodo_pago=filtro_base.metodo_pago,
            es_hormiga=filtro_base.es_hormiga,
            es_fijo=es_fijo_normalizado,
        )
        return self._gasto_repo.listar(filtro_normalizado)

    def editar(self, gasto_id: int, datos: DatosGasto, *, usuario_id: int) -> Gasto:
        """Edita un gasto compartido preservando creado_por_id y actualizando actualizado_por_id."""
        id_valido = validar_id_positivo(gasto_id, campo="id")
        editor_id = validar_id_positivo(usuario_id, campo="actualizado_por_id")
        existente = self._gasto_repo.obtener_por_id(id_valido)
        if existente is None:
            raise NoEncontradoError(f"El gasto con id {id_valido} no existe.", campo="id")

        ahora_utc = obtener_ahora_utc(self._reloj_utc)
        hoy_bogota = fecha_actual_bogota(ahora_utc)
        gasto_actualizado = Gasto(
            id=id_valido,
            fecha=datos.fecha,
            descripcion=datos.descripcion,
            monto_cop=datos.monto_cop,
            categoria=datos.categoria,
            beneficiario=datos.beneficiario,
            pagado_por=datos.pagado_por,
            metodo_pago=datos.metodo_pago,
            etiquetas=tuple(datos.etiquetas),
            es_hormiga=datos.es_hormiga,
            es_fijo=datos.es_fijo,
            notas=datos.notas,
            creado_por_id=existente.creado_por_id,
            actualizado_por_id=editor_id,
            created_at=existente.created_at,
            updated_at=ahora_utc,
            fecha_referencia=hoy_bogota,
        )
        resolver_etiquetas_idempotente(
            datos.etiquetas,
            gasto_actualizado.etiquetas,
            self._etiqueta_repo,
        )
        return self._gasto_repo.actualizar(gasto_actualizado)

    def eliminar(self, gasto_id: int) -> None:
        """Elimina físicamente un gasto compartido o lanza NoEncontradoError si no existe."""
        id_valido = validar_id_positivo(gasto_id, campo="id")
        existente = self._gasto_repo.obtener_por_id(id_valido)
        if existente is None:
            raise NoEncontradoError(f"El gasto con id {id_valido} no existe.", campo="id")
        self._gasto_repo.eliminar(id_valido)

    def obtener_defaults_formulario(self, usuario_id: int) -> DefaultsFormularioGasto:
        """Retorna defaults del formulario móvil (Compartido, último método o Efectivo, False)."""
        usuario_valido = validar_id_positivo(usuario_id, campo="usuario_id")
        hoy_bogota = fecha_actual_bogota(obtener_ahora_utc(self._reloj_utc))
        ultimo_metodo = self._gasto_repo.obtener_ultimo_metodo_pago(usuario_valido)
        return DefaultsFormularioGasto(
            fecha=hoy_bogota,
            pagado_por=Pagador.COMPARTIDO,
            metodo_pago=ultimo_metodo if ultimo_metodo is not None else MetodoPago.EFECTIVO,
            es_hormiga=False,
        )

    def obtener_nombres_usuarios(self) -> dict[int, str]:
        """Retorna un mapa usuario_id -> nombre_visible para trazabilidad de autoría."""
        if self._usuario_repo is None:
            return {}
        return {
            usuario.id: usuario.nombre_visible
            for usuario in self._usuario_repo.listar()
            if usuario.id is not None
        }
