-- Migración 003: Presupuestos por etiqueta y rango de fechas (sin saldos almacenados)

CREATE TABLE IF NOT EXISTS presupuestos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL CHECK (length(trim(nombre)) BETWEEN 1 AND 80),
    etiqueta_id INTEGER NOT NULL REFERENCES etiquetas(id) ON DELETE RESTRICT,
    monto_cop INTEGER NOT NULL CHECK (monto_cop BETWEEN 1 AND 100000000),
    desde TEXT NOT NULL,
    hasta TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (hasta >= desde)
);

CREATE INDEX IF NOT EXISTS idx_presupuestos_etiqueta_id ON presupuestos(etiqueta_id);
CREATE INDEX IF NOT EXISTS idx_presupuestos_rango ON presupuestos(desde, hasta);
