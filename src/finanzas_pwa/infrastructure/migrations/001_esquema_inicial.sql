-- Migración 001: Esquema inicial de finanzas_pwa (SQLite WAL + integridad referencial)

CREATE TABLE usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    nombre_visible TEXT NOT NULL CHECK (length(trim(nombre_visible)) BETWEEN 1 AND 80),
    password_hash TEXT NOT NULL CHECK (length(trim(password_hash)) >= 1),
    activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1))
);

CREATE TABLE etiquetas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE CHECK (length(slug) BETWEEN 1 AND 40),
    nombre_visible TEXT NOT NULL CHECK (length(trim(nombre_visible)) BETWEEN 1 AND 60),
    color TEXT NOT NULL CHECK (length(color) = 7)
);

CREATE TABLE gastos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    descripcion TEXT NOT NULL CHECK (length(trim(descripcion)) BETWEEN 1 AND 160),
    monto_cop INTEGER NOT NULL CHECK (monto_cop BETWEEN 1 AND 100000000),
    categoria TEXT NOT NULL CHECK (
        categoria IN (
            'Alimentación',
            'Transporte',
            'Salud',
            'Hogar',
            'Oficina / Trabajo',
            'Obligaciones / Deudas',
            'Educación',
            'Ocio / Familia',
            'Cuidado Personal',
            'Otros'
        )
    ),
    beneficiario TEXT NOT NULL CHECK (
        beneficiario IN ('Daniel', 'Lina', 'Hogar', 'Familia', 'Liam', 'Negocio', 'Otro')
    ),
    pagado_por TEXT NOT NULL CHECK (
        pagado_por IN ('Daniel', 'Lina', 'Compartido')
    ),
    metodo_pago TEXT NOT NULL CHECK (
        metodo_pago IN ('Efectivo', 'Débito', 'Crédito', 'Transferencia')
    ),
    es_hormiga INTEGER NOT NULL DEFAULT 0 CHECK (es_hormiga IN (0, 1)),
    notas TEXT NULL CHECK (notas IS NULL OR length(notas) <= 500),
    creado_por_id INTEGER NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    actualizado_por_id INTEGER NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE gasto_etiquetas (
    gasto_id INTEGER NOT NULL REFERENCES gastos(id) ON DELETE CASCADE,
    etiqueta_id INTEGER NOT NULL REFERENCES etiquetas(id) ON DELETE RESTRICT,
    PRIMARY KEY (gasto_id, etiqueta_id)
);

CREATE TABLE plantillas_rapidas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL CHECK (length(trim(nombre)) BETWEEN 1 AND 80),
    monto_sugerido_cop INTEGER NULL CHECK (
        monto_sugerido_cop IS NULL OR monto_sugerido_cop BETWEEN 1 AND 100000000
    ),
    categoria TEXT NOT NULL CHECK (
        categoria IN (
            'Alimentación',
            'Transporte',
            'Salud',
            'Hogar',
            'Oficina / Trabajo',
            'Obligaciones / Deudas',
            'Educación',
            'Ocio / Familia',
            'Cuidado Personal',
            'Otros'
        )
    ),
    beneficiario TEXT NOT NULL CHECK (
        beneficiario IN ('Daniel', 'Lina', 'Hogar', 'Familia', 'Liam', 'Negocio', 'Otro')
    ),
    metodo_pago TEXT NOT NULL CHECK (
        metodo_pago IN ('Efectivo', 'Débito', 'Crédito', 'Transferencia')
    ),
    es_hormiga INTEGER NOT NULL DEFAULT 0 CHECK (es_hormiga IN (0, 1))
);

CREATE TABLE plantilla_etiquetas (
    plantilla_id INTEGER NOT NULL REFERENCES plantillas_rapidas(id) ON DELETE CASCADE,
    etiqueta_id INTEGER NOT NULL REFERENCES etiquetas(id) ON DELETE RESTRICT,
    PRIMARY KEY (plantilla_id, etiqueta_id)
);

CREATE INDEX idx_gastos_fecha ON gastos(fecha);
CREATE INDEX idx_gastos_categoria ON gastos(categoria);
CREATE INDEX idx_gastos_beneficiario ON gastos(beneficiario);
CREATE INDEX idx_gastos_es_hormiga ON gastos(es_hormiga);
CREATE INDEX idx_gasto_etiquetas_etiqueta_id ON gasto_etiquetas(etiqueta_id);
