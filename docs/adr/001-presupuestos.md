# ADR-001: Incorporación de Presupuestos por Etiqueta y Rango de Fechas

- **Fecha:** 2026-12-10
- **Estado:** Aceptado
- **Origen:** Solicitud del usuario para gestionar presupuestos por etiqueta y periodo (quincenales, mensuales, anuales o personalizados) con seguimiento calculado en dominio y exportación Markdown (aprobación explícita tras `plan_presupuestos.md`).

## Contexto

`PROJECT.md` excluía originalmente los presupuestos del alcance inicial, y `docs/architecture.md` enumera de forma explícita las entidades de `domain/`, los casos de uso y puertos de `application/`, los repositorios SQLite de `infrastructure/` y las reglas de persistencia.

Para soportar presupuestos por etiqueta y rango de fechas (p. ej. *Mercado · 5–20 dic · $700.000*) respetando la arquitectura hexagonal, la regla de 0 agregaciones analíticas en SQL y la integridad referencial en SQLite, es necesario incorporar una nueva entidad/proyección en dominio, un nuevo puerto/caso de uso en aplicación, un nuevo adaptador SQLite con migración `003` y la sección correspondiente en `MarkdownReportExporter`.

## Decisión Propuesta

1. **Modelo de dominio puro (`src/finanzas_pwa/domain/`):**
   - Añadir la entidad inmutable `Presupuesto` vinculada a **una sola etiqueta** (`etiqueta: str`, slug normalizado), un `nombre` (`1..80`), `monto_cop` (`1..100_000_000`) y un rango de fechas libre `desde <= hasta` con duración máxima de `366 días` (admite fechas futuras para presupuestos programados y solapamiento entre presupuestos de la misma etiqueta).
   - Justificación de 1 etiqueta por presupuesto: dado que `Gasto` admite hasta 10 etiquetas simultáneas, un gasto con varias etiquetas (p. ej. `mercado` y `aseo`) se imputa automáticamente al presupuesto de `mercado` y a la vez sigue siendo consultable de forma independiente bajo `aseo`.
   - Añadir los enums cerrados `FasePresupuesto` (`programado`, `en_curso`, `cerrado`) y `SemaforoPresupuesto` (`ok`, `en_riesgo`, `excedido`), la proyección `EstadoPresupuesto` y las funciones puras `calcular_estado_presupuesto(...)` (con reloj/fecha inyectada) y `calcular_siguiente_periodo(desde, hasta)` (soporta periodos anuales calendario, mensuales calendario y quincenales/personalizados).
   - **El saldo nunca se almacena en disco:** `gastado_cop`, `restante_cop`, porcentajes, proyección y semáforo se calculan siempre en `domain/` a partir de los gastos coincidentes.
2. **Aplicación (`src/finanzas_pwa/application/`):**
   - Añadir el puerto `PresupuestoRepositoryPort` (`typing.Protocol`) y el caso de uso `GestionarPresupuestos`.
   - Extender `ReportExporterPort.exportar(...)` con el parámetro opcional con valor por defecto `presupuestos: Sequence[EstadoPresupuesto] = ()` y `ExportarReporte` con `presupuesto_repo: PresupuestoRepositoryPort | None = None`.
3. **Infraestructura (`src/finanzas_pwa/infrastructure/`):**
   - Añadir migración idempotente `003_presupuestos.sql` creando la tabla `presupuestos` con `etiqueta_id INTEGER NOT NULL REFERENCES etiquetas(id) ON DELETE RESTRICT`, `CHECK` en `nombre`, `monto_cop` y `hasta >= desde`, e índices `idx_presupuestos_etiqueta_id` y `idx_presupuestos_rango`.
   - Añadir `SqlitePresupuestoRepository` (sin agregaciones analíticas en SQL) y actualizar `MarkdownReportExporter` para incluir la sección 12 `## Presupuestos del periodo` de forma determinista.
4. **Presentación (`src/finanzas_pwa/presentation/`):**
   - Añadir router REST `/api/presupuestos` (CRUD + `POST /api/presupuestos/{id}/repetir`) y pestaña **Presupuestos** en la PWA + aviso inmediato en toast al registrar/editar gastos que afecten presupuestos vigentes.
5. **Invariantes preservados:**
   - La **Matriz de Dependencias Permitidas**, las **Restricciones de I/O** y la lista de **Dependencias Externas Autorizadas** en `docs/architecture.md` **no cambian**.

## Alternativas Consideradas

1. **Almacenar `gastado_cop` / `restante_cop` como saldo materializado en la tabla `presupuestos`:**
   - *Pros:* lecturas sin consultar gastos.
   - *Contras:* riesgo de desincronización al editar fechas, montos o etiquetas de gastos pasados, o al borrar movimientos; requeriría triggers SQL o lógica transaccional dispersa. Descartada.
2. **Relación muchos-a-muchos `presupuesto_etiquetas` (varias etiquetas por presupuesto):**
   - *Pros:* permite agrupar varias etiquetas en un solo sobre.
   - *Contras:* innecesaria porque `Gasto` ya soporta hasta 10 etiquetas por movimiento; añade tabla intermedia y complica el filtrado directo por `FiltroGastos(etiqueta=...)` y la UX móvil. Descartada tras validación con el usuario.
3. **Recurrencia automática con cron/jobs en segundo plano:**
   - *Pros:* crea presupuestos futuros automáticamente.
   - *Contras:* introduce estado implícito y procesos en segundo plano innecesarios para un único proceso `uvicorn`; un botón explícito "Repetir para el siguiente periodo" con cálculo inteligente (anual, mensual, quincenal/personalizado) es más transparente y predecible. Descartada.

## Consecuencias

- **Positivas:** consistencia garantizada ante cualquier edición/eliminación de gastos; reutilización directa de `GastoRepositoryPort.listar(FiltroGastos)` y la arquitectura hexagonal; cero dependencias externas nuevas; integridad referencial con `etiquetas` (`ON DELETE RESTRICT` evita borrar etiquetas usadas en presupuestos).
- **Negativas / Riesgos:** el cálculo consulta los gastos del rango en memoria por presupuesto (negligible para volumen de hogar en SQLite local); la barra de navegación inferior pasa de 4 a 5 pestañas en móvil (`Registrar`, `Movimientos`, `Presupuestos`, `Mes`, `Tendencias`), requiriendo ajuste compacto en CSS móvil.

## Cambio Exacto en `docs/architecture.md`

- **Sección 2 (`domain/`):** añadir `Presupuesto`, `EstadoPresupuesto`, `FasePresupuesto`, `SemaforoPresupuesto`, reglas de validación de rango (`<= 366 días`, fechas futuras permitidas) y cálculo puro de estado y siguiente periodo.
- **Sección 2 (`application/`):** añadir caso de uso `GestionarPresupuestos` y puerto `PresupuestoRepositoryPort`.
- **Sección 2 (`infrastructure/`):** añadir `SqlitePresupuestoRepository` y actualizar la descripción de `MarkdownReportExporter` (reporte determinista en 12 secciones incluyendo presupuestos del periodo).
- **Sección 6 (Reglas de Persistencia):** añadir índices obligatorios `presupuestos(etiqueta_id)` y `presupuestos(desde, hasta)`, y regla de integridad referencial `presupuestos.etiqueta_id -> etiquetas(id) ON DELETE RESTRICT`.
