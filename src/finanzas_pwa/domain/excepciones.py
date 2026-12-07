"""Excepciones tipadas de dominio sin acoplamiento a HTTP ni infraestructura."""


class DominioError(Exception):
    """Excepción base del núcleo de dominio con código, detalle en español y campo."""

    codigo: str = "error_dominio"

    def __init__(self, detalle: str, *, campo: str | None = None) -> None:
        super().__init__(detalle)
        self.detalle = detalle
        self.campo = campo


class ValidacionDominioError(DominioError):
    """Error lanzado ante la violación de una regla o invariante de dominio."""

    codigo: str = "error_validacion"


class AutenticacionError(DominioError):
    """Error lanzado ante credenciales inválidas o sesión no autorizada."""

    codigo: str = "no_autenticado"


class NoEncontradoError(DominioError):
    """Error lanzado cuando una entidad solicitada no existe."""

    codigo: str = "no_encontrado"


class ConflictoError(DominioError):
    """Error lanzado ante duplicidad de claves o restricciones de integridad."""

    codigo: str = "conflicto"


class RateLimitError(DominioError):
    """Error lanzado al exceder el límite de intentos de autenticación."""

    codigo: str = "demasiados_intentos"
