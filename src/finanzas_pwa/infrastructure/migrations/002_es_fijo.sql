-- Migración 002: Clasificación de gastos fijos vs variables (es_fijo)

ALTER TABLE gastos ADD COLUMN es_fijo INTEGER NOT NULL DEFAULT 0 CHECK (es_fijo IN (0, 1));
ALTER TABLE plantillas_rapidas ADD COLUMN es_fijo INTEGER NOT NULL DEFAULT 0 CHECK (es_fijo IN (0, 1));
CREATE INDEX IF NOT EXISTS idx_gastos_es_fijo ON gastos(es_fijo);
