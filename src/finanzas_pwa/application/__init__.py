"""Capa de aplicación: 9 puertos Protocol y 8 servicios de casos de uso."""

from finanzas_pwa.application.administrar_usuarios import AdministrarUsuarios
from finanzas_pwa.application.autenticar_usuario import (
    AutenticarUsuario,
    ResultadoAutenticacion,
)
from finanzas_pwa.application.consultar_analitica import ConsultarAnalitica
from finanzas_pwa.application.exportar_reporte import ExportarReporte, ReporteExportado
from finanzas_pwa.application.filtros import (
    ConsultaAnalitica,
    RangoRapido,
    RelojUtc,
    resolver_rango_fechas,
)
from finanzas_pwa.application.gestionar_etiquetas import GestionarEtiquetas
from finanzas_pwa.application.gestionar_plantillas import (
    DatosPlantilla,
    GestionarPlantillas,
)
from finanzas_pwa.application.puertos import (
    DatabaseBackupPort,
    EtiquetaRepositoryPort,
    FiltroGastos,
    GastoRepositoryPort,
    LoginRateLimiterPort,
    PasswordHasherPort,
    PlantillaRepositoryPort,
    ReportExporterPort,
    SessionTokenPort,
    UsuarioRepositoryPort,
)
from finanzas_pwa.application.registrar_gasto import (
    DatosGasto,
    DefaultsFormularioGasto,
    RegistrarGasto,
)
from finanzas_pwa.application.respaldar_base_datos import RespaldarBaseDatos

__all__: tuple[str, ...] = (
    "AdministrarUsuarios",
    "AutenticarUsuario",
    "ConsultaAnalitica",
    "ConsultarAnalitica",
    "DatabaseBackupPort",
    "DatosGasto",
    "DatosPlantilla",
    "DefaultsFormularioGasto",
    "EtiquetaRepositoryPort",
    "ExportarReporte",
    "FiltroGastos",
    "GastoRepositoryPort",
    "GestionarEtiquetas",
    "GestionarPlantillas",
    "LoginRateLimiterPort",
    "PasswordHasherPort",
    "PlantillaRepositoryPort",
    "RangoRapido",
    "RegistrarGasto",
    "RelojUtc",
    "ReportExporterPort",
    "ReporteExportado",
    "RespaldarBaseDatos",
    "ResultadoAutenticacion",
    "SessionTokenPort",
    "UsuarioRepositoryPort",
    "resolver_rango_fechas",
)
