# PROJECT.md — finanzas_pwa

## Identidad
- **Nombre del proyecto:** `finanzas_pwa`
- **Tipo:** Aplicación Web (PWA) + API REST con SQLite + CLI local de administración
- **Descripción:** Aplicación web móvil privada (PWA instalable en Android e iPhone) para registrar, etiquetar y analizar gastos personales y familiares en pesos colombianos (COP) sobre SQLite, con descarga manual opcional en CSV y Markdown orientado a análisis con IA.
- **Usuarios objetivo:** Daniel (Android) y Lina (iPhone) — gestión y visibilidad compartida del hogar (sin registro público).
- **Despliegue:**
  - **Fase 1 (actual):** `Ninguno-Local` (PC en `http://localhost` y celulares vía HTTP en red local LAN).
  - **Fase 2 (fuera de alcance de fase 1):** GCP `Compute Engine e2-micro` + Docker + Caddy HTTPS + DuckDNS (presupuesto `<= $10 USD/mes`).

## Stack Técnico
- **Lenguaje:** Python 3.13 (`requires-python = ">=3.12"`, entorno local `.venv`)
- **Backend / API:** `fastapi==0.165.2`, `uvicorn==0.55.0`, `pydantic==2.14.4`, `python-multipart==0.0.34`
- **Seguridad y sesiones:** `argon2-cffi==25.1.0`, `itsdangerous==2.2.0`
- **Persistencia y zona horaria:** `sqlite3` (librería estándar, WAL + `foreign_keys = ON`), `tzdata==2026.6` (`America/Bogota`)
- **Frontend estático (sin toolchain Node ni CDNs):** HTML + CSS compilado con Tailwind standalone CLI (`static/css/app.css` commiteado) + JavaScript vanilla + Chart.js vendorizado en `static/vendor/`.
- **Calidad y pruebas:** `pytest==9.2.0`, `pytest-cov==7.1.0`, `httpx==0.29.0`, `ruff==0.17.6`, `mypy==2.4.1`

## Puntos de Entrada
- **Servidor Web / API:** `src/finanzas_pwa/main.py:app`
- **CLI local de administración:** `python -m finanzas_pwa.cli` (`src/finanzas_pwa/cli.py`)

## Alcance Fase 1 (Resumen)
- **Incluido [CERRADO]:** autenticación con sesión deslizante de 30 días en cookie firmada, protección contra fuerza bruta en memoria (5 intentos / 15 min), alta/cambio de contraseña y backup consistente SQLite por CLI local, CRUD compartido de gastos/etiquetas/plantillas rápidas/presupuestos por etiqueta y rango de fechas (con saldo calculado en dominio, semáforo de ritmo y repetición de periodo), dashboard analítico con filtros y gráficos sin CDNs, descarga manual en `.csv` y `.md` determinista para IA (incluyendo presupuestos del periodo), `manifest.json` + Service Worker básico (instalación PWA validada en `localhost`), `Dockerfile` y `docker-compose.yml` listos para ejecución local.
- **Fuera de alcance [FUERA DE ALCANCE]:** integración o escritura automática en `ObsidianVault` / `obsidian-git`, notas `.md` por gasto, despliegue en vivo en GCP/Caddy/DuckDNS, instalación PWA en celulares con HTTPS local o túneles, cola offline en IndexedDB, importación CSV, conciliación de saldos entre personas, notificaciones push, adjuntos/OCR/extractos bancarios, registro público web, cambio de contraseña web y tests automatizados JS/UI/E2E.

## Documentación del Arnés
- Arquitectura y matriz de dependencias: `docs/architecture.md`
- Convenciones de código y pruebas: `docs/conventions.md`
- Verificación y gatekeeper: `docs/verification.md` e `init.ps1`
- Contratos verificados de dependencias: `docs/deps/`
- Criterios de auditoría: `CHECKPOINTS.md`
- Especificación origen: `ARCHITECTURE_BRIEF.md`
