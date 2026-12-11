"""Fábrica pura de la aplicación FastAPI sin dependencias hacia infrastructure/."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import FastAPI

from finanzas_pwa.application import (
    AutenticarUsuario,
    ConsultarAnalitica,
    ExportarReporte,
    GestionarEtiquetas,
    GestionarPlantillas,
    GestionarPresupuestos,
    RegistrarGasto,
)
from finanzas_pwa.presentation.constructores import (
    DEFAULT_API_TITLE,
    DEFAULT_API_VERSION,
    MAX_BODY_SIZE_BYTES,
    construir_parametros_fastapi,
)
from finanzas_pwa.presentation.errores import registrar_manejadores_errores
from finanzas_pwa.presentation.rutas_analitica import (
    crear_router_analitica,
    crear_router_exportacion,
)
from finanzas_pwa.presentation.rutas_nucleo import (
    EmitirEventoFn,
    crear_router_auth,
    crear_router_health,
)
from finanzas_pwa.presentation.rutas_presupuestos import crear_router_presupuestos
from finanzas_pwa.presentation.rutas_pwa import crear_router_pwa
from finanzas_pwa.presentation.rutas_recursos import (
    crear_router_catalogos,
    crear_router_etiquetas,
    crear_router_gastos,
    crear_router_plantillas,
)
from finanzas_pwa.presentation.sesion import (
    ConfiguracionSesionHttp,
    registrar_middleware_sesion,
)


@dataclass(frozen=True, slots=True)
class ServiciosAplicacion:
    """Contenedor de casos de uso inyectados desde la raíz de composición HTTP."""

    autenticar_usuario: AutenticarUsuario
    registrar_gasto: RegistrarGasto | None = None
    consultar_analitica: ConsultarAnalitica | None = None
    exportar_reporte: ExportarReporte | None = None
    gestionar_etiquetas: GestionarEtiquetas | None = None
    gestionar_plantillas: GestionarPlantillas | None = None
    gestionar_presupuestos: GestionarPresupuestos | None = None
    emitir_evento: EmitirEventoFn | None = None


def crear_app(
    *,
    servicios: ServiciosAplicacion,
    config_sesion: ConfiguracionSesionHttp,
    on_startup: Callable[[], None] | None = None,
    title: str = DEFAULT_API_TITLE,
    version: str = DEFAULT_API_VERSION,
    max_body_size: int = MAX_BODY_SIZE_BYTES,
) -> FastAPI:
    """Construye la aplicación FastAPI con lifespan, errores únicos, sesión y routers núcleo."""

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if on_startup is not None:
            on_startup()
        yield

    params = construir_parametros_fastapi(
        title=title,
        version=version,
        max_body_size=max_body_size,
        strict_content_type=True,
        lifespan=lifespan,
    )
    app = FastAPI(**params)
    app.state.servicios = servicios
    app.state.config_sesion = config_sesion

    registrar_manejadores_errores(app)
    registrar_middleware_sesion(
        app,
        autenticar_usuario=servicios.autenticar_usuario,
        config_sesion=config_sesion,
    )

    app.include_router(crear_router_health())
    app.include_router(
        crear_router_auth(
            autenticar_usuario=servicios.autenticar_usuario,
            config_sesion=config_sesion,
            emitir_evento=servicios.emitir_evento,
        )
    )
    if servicios.registrar_gasto is not None:
        app.include_router(
            crear_router_catalogos(registrar_gasto=servicios.registrar_gasto),
        )
        app.include_router(
            crear_router_gastos(
                registrar_gasto=servicios.registrar_gasto,
                emitir_evento=servicios.emitir_evento,
            )
        )
    if servicios.gestionar_etiquetas is not None:
        app.include_router(
            crear_router_etiquetas(gestionar_etiquetas=servicios.gestionar_etiquetas),
        )
    if servicios.gestionar_plantillas is not None:
        app.include_router(
            crear_router_plantillas(gestionar_plantillas=servicios.gestionar_plantillas),
        )
    if servicios.gestionar_presupuestos is not None:
        app.include_router(
            crear_router_presupuestos(
                gestionar_presupuestos=servicios.gestionar_presupuestos,
                emitir_evento=servicios.emitir_evento,
            ),
        )
    if servicios.consultar_analitica is not None:
        app.include_router(
            crear_router_analitica(consultar_analitica=servicios.consultar_analitica),
        )
    if servicios.exportar_reporte is not None:
        app.include_router(
            crear_router_exportacion(
                exportar_reporte=servicios.exportar_reporte,
                emitir_evento=servicios.emitir_evento,
            ),
        )
    app.include_router(crear_router_pwa())
    return app
