"""Dobles en memoria para los 10 puertos Protocol de application/ (0 disco, 0 red, 0 sqlite3)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from finanzas_pwa.application.puertos import FiltroGastos
from finanzas_pwa.domain import (
    ConflictoError,
    EstadoPresupuesto,
    Etiqueta,
    Gasto,
    MetodoPago,
    NoEncontradoError,
    PlantillaRapida,
    Presupuesto,
    ResumenAnalitico,
    Usuario,
    normalizar_slug,
)


class RelojControlado:
    """Reloj UTC determinista e inyectable para pruebas unitarias de aplicación."""

    def __init__(self, instante_inicial: datetime) -> None:
        self._ahora = instante_inicial.astimezone(UTC)

    def __call__(self) -> datetime:
        return self._ahora

    def fijar(self, instante: datetime) -> None:
        """Actualiza el instante actual del reloj."""
        self._ahora = instante.astimezone(UTC)

    def avanzar(self, delta: timedelta) -> None:
        """Avanza el reloj en el delta indicado."""
        self._ahora = self._ahora + delta


class InMemoryUsuarioRepository:
    """Doble en memoria para UsuarioRepositoryPort."""

    def __init__(self, iniciales: Sequence[Usuario] = ()) -> None:
        self._usuarios: dict[int, Usuario] = {}
        self._siguiente_id = 1
        for usuario in iniciales:
            if usuario.id is not None:
                self._usuarios[usuario.id] = usuario
                self._siguiente_id = max(self._siguiente_id, usuario.id + 1)
            else:
                self.crear(usuario)

    def crear(self, usuario: Usuario) -> Usuario:
        for existente in self._usuarios.values():
            if existente.username == usuario.username:
                raise ConflictoError(
                    f"Ya existe un usuario con el nombre '{usuario.username}'.",
                    campo="username",
                )
        nuevo_id = self._siguiente_id
        self._siguiente_id += 1
        creado = Usuario(
            id=nuevo_id,
            username=usuario.username,
            nombre_visible=usuario.nombre_visible,
            password_hash=usuario.password_hash,
            activo=usuario.activo,
        )
        self._usuarios[nuevo_id] = creado
        return creado

    def obtener_por_id(self, usuario_id: int) -> Usuario | None:
        return self._usuarios.get(usuario_id)

    def obtener_por_username(self, username: str) -> Usuario | None:
        normalizado = username.strip().lower()
        for usuario in self._usuarios.values():
            if usuario.username == normalizado:
                return usuario
        return None

    def listar(self) -> tuple[Usuario, ...]:
        return tuple(self._usuarios[uid] for uid in sorted(self._usuarios))

    def actualizar_password_hash(self, usuario_id: int, password_hash: str) -> Usuario:
        existente = self._usuarios.get(usuario_id)
        if existente is None:
            raise NoEncontradoError(
                f"El usuario con id {usuario_id} no existe.",
                campo="usuario_id",
            )
        actualizado = Usuario(
            id=existente.id,
            username=existente.username,
            nombre_visible=existente.nombre_visible,
            password_hash=password_hash,
            activo=existente.activo,
        )
        self._usuarios[usuario_id] = actualizado
        return actualizado


class InMemoryEtiquetaRepository:
    """Doble en memoria para EtiquetaRepositoryPort con verificación opcional de uso activo."""

    def __init__(
        self,
        iniciales: Sequence[Etiqueta] = (),
        *,
        verificador_en_uso: Callable[[str], bool] | None = None,
    ) -> None:
        self._etiquetas: dict[int, Etiqueta] = {}
        self._siguiente_id = 1
        self._verificador_en_uso = verificador_en_uso
        for etiqueta in iniciales:
            if etiqueta.id is not None:
                self._etiquetas[etiqueta.id] = etiqueta
                self._siguiente_id = max(self._siguiente_id, etiqueta.id + 1)
            else:
                self.crear(etiqueta)

    def configurar_verificador_en_uso(self, verificador: Callable[[str], bool]) -> None:
        """Asocia un verificador para simular restricciones FK de gastos y plantillas."""
        self._verificador_en_uso = verificador

    def crear(self, etiqueta: Etiqueta) -> Etiqueta:
        if self.obtener_por_slug(etiqueta.slug) is not None:
            raise ConflictoError(
                f"Ya existe una etiqueta con el slug '{etiqueta.slug}'.",
                campo="slug",
            )
        nuevo_id = self._siguiente_id
        self._siguiente_id += 1
        creada = Etiqueta(
            id=nuevo_id,
            slug=etiqueta.slug,
            nombre_visible=etiqueta.nombre_visible,
            color=etiqueta.color,
        )
        self._etiquetas[nuevo_id] = creada
        return creada

    def obtener_por_id(self, etiqueta_id: int) -> Etiqueta | None:
        return self._etiquetas.get(etiqueta_id)

    def obtener_por_slug(self, slug: str) -> Etiqueta | None:
        slug_limpio = normalizar_slug(slug, campo="slug")
        for etiqueta in self._etiquetas.values():
            if etiqueta.slug == slug_limpio:
                return etiqueta
        return None

    def obtener_o_crear(self, etiqueta: Etiqueta) -> Etiqueta:
        existente = self.obtener_por_slug(etiqueta.slug)
        if existente is not None:
            return existente
        return self.crear(etiqueta)

    def listar(self) -> tuple[Etiqueta, ...]:
        return tuple(sorted(self._etiquetas.values(), key=lambda item: item.slug))

    def actualizar(self, etiqueta: Etiqueta) -> Etiqueta:
        assert etiqueta.id is not None
        if etiqueta.id not in self._etiquetas:
            raise NoEncontradoError(
                f"La etiqueta con id {etiqueta.id} no existe.",
                campo="id",
            )
        for otra in self._etiquetas.values():
            if otra.id != etiqueta.id and otra.slug == etiqueta.slug:
                raise ConflictoError(
                    f"Ya existe otra etiqueta con el slug '{etiqueta.slug}'.",
                    campo="slug",
                )
        self._etiquetas[etiqueta.id] = etiqueta
        return etiqueta

    def eliminar(self, etiqueta_id: int) -> None:
        existente = self._etiquetas.get(etiqueta_id)
        if existente is None:
            raise NoEncontradoError(
                f"La etiqueta con id {etiqueta_id} no existe.",
                campo="id",
            )
        if self._verificador_en_uso is not None and self._verificador_en_uso(existente.slug):
            raise ConflictoError(
                "No se puede eliminar la etiqueta porque está en uso por gastos "
                "o plantillas rápidas.",
                campo="etiqueta",
            )
        del self._etiquetas[etiqueta_id]


class InMemoryGastoRepository:
    """Doble en memoria para GastoRepositoryPort con filtros combinables."""

    def __init__(self, etiqueta_repo: InMemoryEtiquetaRepository | None = None) -> None:
        self._gastos: dict[int, Gasto] = {}
        self._siguiente_id = 1
        self._etiqueta_repo = etiqueta_repo

    def _verificar_etiquetas_registradas(self, slugs: Sequence[str]) -> tuple[str, ...]:
        if self._etiqueta_repo is not None:
            for slug in slugs:
                if self._etiqueta_repo.obtener_por_slug(slug) is None:
                    raise NoEncontradoError(
                        f"La etiqueta '{slug}' no existe en el catálogo registrado.",
                        campo="etiquetas",
                    )
        return tuple(sorted(slugs))

    def crear(self, gasto: Gasto) -> Gasto:
        slugs = self._verificar_etiquetas_registradas(gasto.etiquetas)
        nuevo_id = self._siguiente_id
        self._siguiente_id += 1
        creado = Gasto(
            id=nuevo_id,
            fecha=gasto.fecha,
            descripcion=gasto.descripcion,
            monto_cop=gasto.monto_cop,
            categoria=gasto.categoria,
            beneficiario=gasto.beneficiario,
            pagado_por=gasto.pagado_por,
            metodo_pago=gasto.metodo_pago,
            etiquetas=slugs,
            es_hormiga=gasto.es_hormiga,
            es_fijo=gasto.es_fijo,
            notas=gasto.notas,
            creado_por_id=gasto.creado_por_id,
            actualizado_por_id=gasto.actualizado_por_id,
            created_at=gasto.created_at,
            updated_at=gasto.updated_at,
        )
        self._gastos[nuevo_id] = creado
        return creado

    def obtener_por_id(self, gasto_id: int) -> Gasto | None:
        return self._gastos.get(gasto_id)

    def actualizar(self, gasto: Gasto) -> Gasto:
        assert gasto.id is not None
        existente = self._gastos.get(gasto.id)
        if existente is None:
            raise NoEncontradoError(f"El gasto con id {gasto.id} no existe.", campo="id")
        slugs = self._verificar_etiquetas_registradas(gasto.etiquetas)
        actualizado = Gasto(
            id=gasto.id,
            fecha=gasto.fecha,
            descripcion=gasto.descripcion,
            monto_cop=gasto.monto_cop,
            categoria=gasto.categoria,
            beneficiario=gasto.beneficiario,
            pagado_por=gasto.pagado_por,
            metodo_pago=gasto.metodo_pago,
            etiquetas=slugs,
            es_hormiga=gasto.es_hormiga,
            es_fijo=gasto.es_fijo,
            notas=gasto.notas,
            creado_por_id=existente.creado_por_id,
            actualizado_por_id=gasto.actualizado_por_id,
            created_at=existente.created_at,
            updated_at=gasto.updated_at,
        )
        self._gastos[gasto.id] = actualizado
        return actualizado

    def eliminar(self, gasto_id: int) -> None:
        if gasto_id not in self._gastos:
            raise NoEncontradoError(f"El gasto con id {gasto_id} no existe.", campo="id")
        del self._gastos[gasto_id]

    def listar(self, filtro: FiltroGastos | None = None) -> tuple[Gasto, ...]:
        resultados: list[Gasto] = []
        slug_filtro = (
            normalizar_slug(filtro.etiqueta, campo="etiqueta")
            if filtro is not None and filtro.etiqueta is not None
            else None
        )
        for gasto in self._gastos.values():
            if filtro is not None:
                if filtro.desde is not None and gasto.fecha < filtro.desde:
                    continue
                if filtro.hasta is not None and gasto.fecha > filtro.hasta:
                    continue
                if filtro.categoria is not None and gasto.categoria is not filtro.categoria:
                    continue
                if (
                    filtro.beneficiario is not None
                    and gasto.beneficiario is not filtro.beneficiario
                ):
                    continue
                if filtro.pagado_por is not None and gasto.pagado_por is not filtro.pagado_por:
                    continue
                if filtro.metodo_pago is not None and gasto.metodo_pago is not filtro.metodo_pago:
                    continue
                if filtro.es_hormiga is not None and gasto.es_hormiga is not filtro.es_hormiga:
                    continue
                if filtro.es_fijo is not None and gasto.es_fijo is not filtro.es_fijo:
                    continue
                if slug_filtro is not None and slug_filtro not in gasto.etiquetas:
                    continue
            resultados.append(gasto)
        resultados.sort(key=lambda item: (item.fecha, item.id or 0), reverse=True)
        return tuple(resultados)

    def obtener_ultimo_metodo_pago(self, usuario_id: int) -> MetodoPago | None:
        del_usuario = [
            gasto for gasto in self._gastos.values() if gasto.creado_por_id == usuario_id
        ]
        if not del_usuario:
            return None
        del_usuario.sort(
            key=lambda item: (
                item.created_at or datetime.min.replace(tzinfo=UTC),
                item.id or 0,
            ),
            reverse=True,
        )
        return del_usuario[0].metodo_pago

    def usa_etiqueta(self, slug: str) -> bool:
        """Indica si algún gasto almacenado referencia el slug."""
        return any(slug in gasto.etiquetas for gasto in self._gastos.values())


class InMemoryPlantillaRepository:
    """Doble en memoria para PlantillaRepositoryPort."""

    def __init__(self, etiqueta_repo: InMemoryEtiquetaRepository | None = None) -> None:
        self._plantillas: dict[int, PlantillaRapida] = {}
        self._siguiente_id = 1
        self._etiqueta_repo = etiqueta_repo

    def _verificar_etiquetas_registradas(self, slugs: Sequence[str]) -> tuple[str, ...]:
        if self._etiqueta_repo is not None:
            for slug in slugs:
                if self._etiqueta_repo.obtener_por_slug(slug) is None:
                    raise NoEncontradoError(
                        f"La etiqueta '{slug}' no existe en el catálogo registrado.",
                        campo="etiquetas",
                    )
        return tuple(sorted(slugs))

    def crear(self, plantilla: PlantillaRapida) -> PlantillaRapida:
        slugs = self._verificar_etiquetas_registradas(plantilla.etiquetas)
        nuevo_id = self._siguiente_id
        self._siguiente_id += 1
        creada = PlantillaRapida(
            id=nuevo_id,
            nombre=plantilla.nombre,
            monto_sugerido_cop=plantilla.monto_sugerido_cop,
            categoria=plantilla.categoria,
            beneficiario=plantilla.beneficiario,
            metodo_pago=plantilla.metodo_pago,
            etiquetas=slugs,
            es_hormiga=plantilla.es_hormiga,
            es_fijo=plantilla.es_fijo,
        )
        self._plantillas[nuevo_id] = creada
        return creada

    def obtener_por_id(self, plantilla_id: int) -> PlantillaRapida | None:
        return self._plantillas.get(plantilla_id)

    def listar(self) -> tuple[PlantillaRapida, ...]:
        return tuple(
            sorted(self._plantillas.values(), key=lambda item: (item.nombre, item.id or 0))
        )

    def actualizar(self, plantilla: PlantillaRapida) -> PlantillaRapida:
        assert plantilla.id is not None
        if plantilla.id not in self._plantillas:
            raise NoEncontradoError(
                f"La plantilla rápida con id {plantilla.id} no existe.",
                campo="id",
            )
        slugs = self._verificar_etiquetas_registradas(plantilla.etiquetas)
        actualizada = PlantillaRapida(
            id=plantilla.id,
            nombre=plantilla.nombre,
            monto_sugerido_cop=plantilla.monto_sugerido_cop,
            categoria=plantilla.categoria,
            beneficiario=plantilla.beneficiario,
            metodo_pago=plantilla.metodo_pago,
            etiquetas=slugs,
            es_hormiga=plantilla.es_hormiga,
            es_fijo=plantilla.es_fijo,
        )
        self._plantillas[plantilla.id] = actualizada
        return actualizada

    def eliminar(self, plantilla_id: int) -> None:
        if plantilla_id not in self._plantillas:
            raise NoEncontradoError(
                f"La plantilla rápida con id {plantilla_id} no existe.",
                campo="id",
            )
        del self._plantillas[plantilla_id]

    def usa_etiqueta(self, slug: str) -> bool:
        """Indica si alguna plantilla almacenada referencia el slug."""
        return any(slug in plantilla.etiquetas for plantilla in self._plantillas.values())


class InMemoryPresupuestoRepository:
    """Doble en memoria para PresupuestoRepositoryPort."""

    def __init__(self, etiqueta_repo: InMemoryEtiquetaRepository | None = None) -> None:
        self._presupuestos: dict[int, Presupuesto] = {}
        self._siguiente_id = 1
        self._etiqueta_repo = etiqueta_repo

    def _verificar_etiqueta_registrada(self, slug: str) -> str:
        if self._etiqueta_repo is not None and self._etiqueta_repo.obtener_por_slug(slug) is None:
            raise NoEncontradoError(
                f"La etiqueta '{slug}' no existe en el catálogo registrado.",
                campo="etiqueta",
            )
        return slug

    def crear(self, presupuesto: Presupuesto) -> Presupuesto:
        slug = self._verificar_etiqueta_registrada(presupuesto.etiqueta)
        nuevo_id = self._siguiente_id
        self._siguiente_id += 1
        creado = Presupuesto(
            id=nuevo_id,
            nombre=presupuesto.nombre,
            etiqueta=slug,
            monto_cop=presupuesto.monto_cop,
            desde=presupuesto.desde,
            hasta=presupuesto.hasta,
            created_at=presupuesto.created_at,
            updated_at=presupuesto.updated_at,
        )
        self._presupuestos[nuevo_id] = creado
        return creado

    def obtener_por_id(self, presupuesto_id: int) -> Presupuesto | None:
        return self._presupuestos.get(presupuesto_id)

    def listar(
        self,
        *,
        etiqueta: str | None = None,
        solapa_desde: date | None = None,
        solapa_hasta: date | None = None,
    ) -> tuple[Presupuesto, ...]:
        slug_filtro = normalizar_slug(etiqueta, campo="etiqueta") if etiqueta is not None else None
        resultados: list[Presupuesto] = []
        for presupuesto in self._presupuestos.values():
            if slug_filtro is not None and presupuesto.etiqueta != slug_filtro:
                continue
            if solapa_desde is not None and presupuesto.hasta < solapa_desde:
                continue
            if solapa_hasta is not None and presupuesto.desde > solapa_hasta:
                continue
            resultados.append(presupuesto)
        resultados.sort(key=lambda item: (item.desde, item.hasta, item.id or 0))
        return tuple(resultados)

    def actualizar(self, presupuesto: Presupuesto) -> Presupuesto:
        assert presupuesto.id is not None
        existente = self._presupuestos.get(presupuesto.id)
        if existente is None:
            raise NoEncontradoError(
                f"El presupuesto con id {presupuesto.id} no existe.",
                campo="id",
            )
        slug = self._verificar_etiqueta_registrada(presupuesto.etiqueta)
        actualizado = Presupuesto(
            id=presupuesto.id,
            nombre=presupuesto.nombre,
            etiqueta=slug,
            monto_cop=presupuesto.monto_cop,
            desde=presupuesto.desde,
            hasta=presupuesto.hasta,
            created_at=existente.created_at,
            updated_at=presupuesto.updated_at,
        )
        self._presupuestos[presupuesto.id] = actualizado
        return actualizado

    def eliminar(self, presupuesto_id: int) -> None:
        if presupuesto_id not in self._presupuestos:
            raise NoEncontradoError(
                f"El presupuesto con id {presupuesto_id} no existe.",
                campo="id",
            )
        del self._presupuestos[presupuesto_id]

    def usa_etiqueta(self, slug: str) -> bool:
        """Indica si algún presupuesto almacenado referencia el slug."""
        return any(presupuesto.etiqueta == slug for presupuesto in self._presupuestos.values())


class FakePasswordHasher:
    """Doble en memoria determinista para PasswordHasherPort (sin argon2)."""

    def hashear(self, password: str) -> str:
        return f"fake-argon2id::{password.encode('utf-8').hex()}"

    def verificar(self, password_hash: str, password: str) -> bool:
        return password_hash == f"fake-argon2id::{password.encode('utf-8').hex()}"


class FakeSessionTokenAdapter:
    """Doble en memoria para SessionTokenPort con renovación verificable."""

    def __init__(self) -> None:
        self._contador = 0
        self._tokens: dict[str, int] = {}

    def emitir(self, usuario_id: int) -> str:
        self._contador += 1
        token = f"tok-{usuario_id}-{self._contador}"
        self._tokens[token] = usuario_id
        return token

    def validar(self, token: str) -> int | None:
        return self._tokens.get(token)

    def renovar(self, token: str) -> str | None:
        usuario_id = self.validar(token)
        if usuario_id is None:
            return None
        return self.emitir(usuario_id)

    def revocar(self, token: str) -> None:
        """Simula expiración o revocación de un token."""
        self._tokens.pop(token, None)


class FakeLoginRateLimiter:
    """Doble en memoria para LoginRateLimiterPort con reloj controlado (5 fallos / 15 min)."""

    def __init__(
        self,
        *,
        max_intentos: int = 5,
        ventana_segundos: int = 15 * 60,
        reloj: RelojControlado | None = None,
    ) -> None:
        self._max_intentos = max_intentos
        self._ventana = timedelta(seconds=ventana_segundos)
        self._reloj = reloj or RelojControlado(datetime(2026, 12, 7, 15, 0, tzinfo=UTC))
        self._fallos: dict[str, list[datetime]] = {}

    def _vigentes(self, username: str) -> list[datetime]:
        clave = username.strip().lower()
        limite = self._reloj() - self._ventana
        activos = [ts for ts in self._fallos.get(clave, []) if ts > limite]
        if activos:
            self._fallos[clave] = activos
        else:
            self._fallos.pop(clave, None)
        return activos

    def esta_bloqueado(self, username: str) -> bool:
        return len(self._vigentes(username)) >= self._max_intentos

    def registrar_fallo(self, username: str) -> None:
        clave = username.strip().lower()
        activos = self._vigentes(clave)
        activos.append(self._reloj())
        self._fallos[clave] = activos

    def reiniciar(self, username: str) -> None:
        self._fallos.pop(username.strip().lower(), None)


@dataclass
class LlamadaExportacion:
    """Registro de auditoría en memoria de invocaciones a FakeReportExporter."""

    gastos: tuple[Gasto, ...]
    resumen: ResumenAnalitico
    filtros: FiltroGastos | None
    generado_en: datetime | None
    presupuestos: tuple[EstadoPresupuesto, ...] = ()


class FakeReportExporter:
    """Doble en memoria para ReportExporterPort."""

    def __init__(self, *, media_type: str, extension: str, prefijo: str) -> None:
        self._media_type = media_type
        self._extension = extension
        self._prefijo = prefijo
        self.llamadas: list[LlamadaExportacion] = []

    @property
    def media_type(self) -> str:
        return self._media_type

    @property
    def extension(self) -> str:
        return self._extension

    def exportar(
        self,
        gastos: Sequence[Gasto],
        resumen: ResumenAnalitico,
        *,
        filtros: FiltroGastos | None = None,
        generado_en: datetime | None = None,
        presupuestos: Sequence[EstadoPresupuesto] = (),
    ) -> bytes:
        self.llamadas.append(
            LlamadaExportacion(
                gastos=tuple(gastos),
                resumen=resumen,
                filtros=filtros,
                generado_en=generado_en,
                presupuestos=tuple(presupuestos),
            )
        )
        contenido = (
            f"{self._prefijo}|registros={len(gastos)}|total={resumen.total_cop}"
            f"|desde={resumen.periodo_desde.isoformat()}|hasta={resumen.periodo_hasta.isoformat()}"
        )
        return contenido.encode("utf-8")


class FakeDatabaseBackup:
    """Doble en memoria para DatabaseBackupPort sin acceso a disco."""

    def __init__(self) -> None:
        self.llamadas: list[tuple[str, datetime | None]] = []

    def crear_respaldo(
        self,
        directorio_destino: str,
        *,
        ahora_utc: datetime | None = None,
    ) -> str:
        self.llamadas.append((directorio_destino, ahora_utc))
        instante = (ahora_utc or datetime(2026, 12, 7, 15, 0, tzinfo=UTC)).astimezone(UTC)
        marca = instante.strftime("%Y%m%d_%H%M%S")
        destino_limpio = directorio_destino.rstrip("/\\")
        return f"{destino_limpio}/finanzas_{marca}.db"
