# Contrato de Dependencia: itsdangerous

- **Paquete:** `itsdangerous`
- **Versión fijada:** `2.2.0`
- **Ecosistema:** `python`
- **Manifiesto:** `pyproject.toml`
- **Entorno:** `.venv`
- **Modo de verificación:** `python-metadata`
- **Binario CLI:** `<<NO_APLICA>>`
- **Archivo de captura íntegra:** `docs/deps/raw/itsdangerous.txt`
- **SHA256 de captura:** `fdcac5548a021d9259f9bc20270a326408e0327433622d3e8060f2eec4fa75c9`
- **Capturado:** `2026-12-06`

## Propósito y Módulos Autorizados
- **Módulos autorizados (`docs/architecture.md`):** exclusivamente `src/finanzas_pwa/infrastructure/` (`SignedCookieSessionAdapter`, implementando el puerto `SessionTokenPort`). Prohibido importarlo en `domain/`, `application/` o `presentation/`.
- **Propósito:** firma criptográfica, validación con expiración (`max_age`) y renovación deslizante de tokens de sesión en cookies `HttpOnly`.

## Notas de Integración y Restricciones Verificadas
- Fuente de verdad de flags, opciones `{a,b}` y firmas: consultar el volcado íntegro en `docs/deps/raw/itsdangerous.txt` (prohibido editar ese archivo a mano).
- Símbolos inspeccionados en `2.2.0`: `URLSafeTimedSerializer`, `BadSignature`, `SignatureExpired`.
- Flags o firmas descartadas tras pruebas reales en este proyecto: ninguna registrada.

## Requisito de Contract Test
- Concentrar el armado de flags/argumentos en una función pura constructora y verificar en `tests/` cada flag y valor emitido contra la salida real de `--help` o `inspect.signature` del entorno local (prohibido aprobar solo con mocks o con un `--help` vacío).
