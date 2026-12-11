"""Definición estricta de los 10 puertos Protocol y DTOs de filtro de application/."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol, runtime_checkable

from finanzas_pwa.domain import (
    Beneficiario,
    Categoria,
    EstadoPresupuesto,
    Etiqueta,
    Gasto,
    MetodoPago,
    Pagador,
    PlantillaRapida,
    Presupuesto,
    ResumenAnalitico,
    Usuario,
)


@dataclass(frozen=True)
class FiltroGastos:
    """Criterios opcionales y combinables para consultar gastos sin agregaciones SQL."""

    desde: date | None = None
    hasta: date | None = None
    etiqueta: str | None = None
    categoria: Categoria | None = None
    beneficiario: Beneficiario | None = None
    pagado_por: Pagador | None = None
    metodo_pago: MetodoPago | None = None
    es_hormiga: bool | None = None
    es_fijo: bool | None = None


class GastoRepositoryPort(Protocol):
    """Puerto de persistencia transaccional y consulta filtrada de gastos."""

    def crear(self, gasto: Gasto) -> Gasto:
        """Persiste un gasto y sus etiquetas en una única transacción atómica."""
        ...

    def obtener_por_id(self, gasto_id: int) -> Gasto | None:
        """Recupera un gasto por su identificador o None si no existe."""
        ...

    def actualizar(self, gasto: Gasto) -> Gasto:
        """Actualiza un gasto y sus etiquetas en una única transacción atómica."""
        ...

    def eliminar(self, gasto_id: int) -> None:
        """Elimina físicamente un gasto borrando en cascada sus vínculos de etiquetas."""
        ...

    def listar(self, filtro: FiltroGastos | None = None) -> tuple[Gasto, ...]:
        """Consulta gastos filtrados sin agregaciones SQL para que el dominio agregue."""
        ...

    def obtener_ultimo_metodo_pago(self, usuario_id: int) -> MetodoPago | None:
        """Retorna el último método de pago usado por un usuario o None sin historial."""
        ...


class EtiquetaRepositoryPort(Protocol):
    """Puerto de persistencia y resolución idempotente de etiquetas normalizadas por slug."""

    def crear(self, etiqueta: Etiqueta) -> Etiqueta:
        """Crea una etiqueta nueva lanzando ConflictoError si el slug ya existe."""
        ...

    def obtener_por_id(self, etiqueta_id: int) -> Etiqueta | None:
        """Recupera una etiqueta por su identificador o None si no existe."""
        ...

    def obtener_por_slug(self, slug: str) -> Etiqueta | None:
        """Recupera una etiqueta por su slug normalizado o None si no existe."""
        ...

    def obtener_o_crear(self, etiqueta: Etiqueta) -> Etiqueta:
        """Resuelve de forma idempotente una etiqueta existente por slug o la crea."""
        ...

    def listar(self) -> tuple[Etiqueta, ...]:
        """Lista todas las etiquetas registradas ordenadas de forma determinista."""
        ...

    def actualizar(self, etiqueta: Etiqueta) -> Etiqueta:
        """Actualiza una etiqueta lanzando ConflictoError si el nuevo slug colisiona."""
        ...

    def eliminar(self, etiqueta_id: int) -> None:
        """Elimina una etiqueta libre lanzando ConflictoError si está en uso."""
        ...


class UsuarioRepositoryPort(Protocol):
    """Puerto de persistencia para cuentas autorizadas del hogar."""

    def crear(self, usuario: Usuario) -> Usuario:
        """Registra un usuario nuevo lanzando ConflictoError si el username ya existe."""
        ...

    def obtener_por_id(self, usuario_id: int) -> Usuario | None:
        """Recupera un usuario por su identificador o None si no existe."""
        ...

    def obtener_por_username(self, username: str) -> Usuario | None:
        """Recupera un usuario por username normalizado o None si no existe."""
        ...

    def listar(self) -> tuple[Usuario, ...]:
        """Lista los usuarios registrados en el sistema."""
        ...

    def actualizar_password_hash(self, usuario_id: int, password_hash: str) -> Usuario:
        """Actualiza el hash de contraseña de un usuario existente."""
        ...


class PlantillaRepositoryPort(Protocol):
    """Puerto de persistencia transaccional para plantillas rápidas compartidas."""

    def crear(self, plantilla: PlantillaRapida) -> PlantillaRapida:
        """Crea una plantilla rápida junto con sus etiquetas en transacción atómica."""
        ...

    def obtener_por_id(self, plantilla_id: int) -> PlantillaRapida | None:
        """Recupera una plantilla rápida por su identificador o None si no existe."""
        ...

    def listar(self) -> tuple[PlantillaRapida, ...]:
        """Lista todas las plantillas rápidas compartidas."""
        ...

    def actualizar(self, plantilla: PlantillaRapida) -> PlantillaRapida:
        """Actualiza una plantilla rápida y sus etiquetas en transacción atómica."""
        ...

    def eliminar(self, plantilla_id: int) -> None:
        """Elimina físicamente una plantilla rápida y sus vínculos de etiquetas."""
        ...


class PresupuestoRepositoryPort(Protocol):
    """Puerto de persistencia transaccional de presupuestos sin agregaciones SQL."""

    def crear(self, presupuesto: Presupuesto) -> Presupuesto:
        """Persiste un presupuesto nuevo vinculado a su etiqueta en transacción atómica."""
        ...

    def obtener_por_id(self, presupuesto_id: int) -> Presupuesto | None:
        """Recupera un presupuesto por su identificador o None si no existe."""
        ...

    def listar(
        self,
        *,
        etiqueta: str | None = None,
        solapa_desde: date | None = None,
        solapa_hasta: date | None = None,
    ) -> tuple[Presupuesto, ...]:
        """Lista presupuestos aplicando filtros opcionales por etiqueta o solapamiento de rango."""
        ...

    def actualizar(self, presupuesto: Presupuesto) -> Presupuesto:
        """Actualiza un presupuesto existente en transacción atómica."""
        ...

    def eliminar(self, presupuesto_id: int) -> None:
        """Elimina físicamente un presupuesto sin afectar los gastos asociados."""
        ...


class PasswordHasherPort(Protocol):
    """Puerto criptográfico para hash y verificación segura de contraseñas."""

    def hashear(self, password: str) -> str:
        """Genera un hash criptográfico seguro a partir de una contraseña en texto plano."""
        ...

    def verificar(self, password_hash: str, password: str) -> bool:
        """Verifica una contraseña en texto plano contra un hash almacenado."""
        ...


class SessionTokenPort(Protocol):
    """Puerto de emisión, validación y renovación deslizante de tokens de sesión."""

    def emitir(self, usuario_id: int) -> str:
        """Emite un token firmado de sesión para el usuario indicado."""
        ...

    def validar(self, token: str) -> int | None:
        """Valida un token firmado y retorna el usuario_id o None si es inválido/expirado."""
        ...

    def renovar(self, token: str) -> str | None:
        """Renueva un token válido con marca de tiempo actualizada o retorna None si es inválido."""
        ...


class LoginRateLimiterPort(Protocol):
    """Puerto de control contra fuerza bruta en intentos de autenticación."""

    def esta_bloqueado(self, username: str) -> bool:
        """Indica si el username superó el límite de intentos fallidos en la ventana activa."""
        ...

    def registrar_fallo(self, username: str) -> None:
        """Registra un intento fallido de inicio de sesión para el username."""
        ...

    def reiniciar(self, username: str) -> None:
        """Limpia los intentos fallidos acumulados tras una autenticación exitosa."""
        ...


@runtime_checkable
class ReportExporterPort(Protocol):
    """Puerto para generación en memoria de archivos descargables (.csv y .md)."""

    @property
    def media_type(self) -> str:
        """Tipo MIME HTTP correspondiente al formato exportado."""
        ...

    @property
    def extension(self) -> str:
        """Extensión de archivo del reporte exportado (sin punto)."""
        ...

    def exportar(
        self,
        gastos: Sequence[Gasto],
        resumen: ResumenAnalitico,
        *,
        filtros: FiltroGastos | None = None,
        generado_en: datetime | None = None,
        presupuestos: Sequence[EstadoPresupuesto] = (),
    ) -> bytes:
        """Genera el contenido del reporte en memoria sin escribir archivos en disco."""
        ...


class DatabaseBackupPort(Protocol):
    """Puerto para generación de respaldos consistentes en caliente de la base de datos."""

    def crear_respaldo(
        self,
        directorio_destino: str,
        *,
        ahora_utc: datetime | None = None,
    ) -> str:
        """Genera una copia consistente de la base de datos y retorna la ruta creada."""
        ...
