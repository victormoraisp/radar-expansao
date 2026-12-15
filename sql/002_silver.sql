CREATE SCHEMA IF NOT EXISTS silver;

CREATE TABLE IF NOT EXISTS silver.dim_regiao (
    regiao_id smallint PRIMARY KEY,
    nome text NOT NULL,
    sigla text NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS silver.dim_estado (
    uf_id smallint PRIMARY KEY,
    regiao_id smallint NOT NULL REFERENCES silver.dim_regiao (regiao_id),
    nome text NOT NULL,
    sigla text NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS silver.dim_regiao_imediata (
    regiao_imediata_id integer PRIMARY KEY,
    uf_id smallint NOT NULL REFERENCES silver.dim_estado (uf_id),
    nome text NOT NULL
);

CREATE TABLE IF NOT EXISTS silver.dim_municipio (
    municipio_id integer PRIMARY KEY,
    uf_id smallint NOT NULL REFERENCES silver.dim_estado (uf_id),
    regiao_imediata_id integer NOT NULL REFERENCES silver.dim_regiao_imediata (regiao_imediata_id),
    nome text NOT NULL,
    na_rmbh boolean NOT NULL,
    resposta_localidade_id bigint NOT NULL REFERENCES bronze.resposta_fonte (resposta_id),
    referencia_metropolitana text NOT NULL
);

CREATE TABLE IF NOT EXISTS silver.dim_calendario (
    data date PRIMARY KEY,
    ano smallint NOT NULL,
    mes smallint NOT NULL CHECK (mes BETWEEN 1 AND 12),
    inicio_mes date NOT NULL
);

CREATE TABLE IF NOT EXISTS silver.fato_indicador_municipal (
    municipio_id integer NOT NULL REFERENCES silver.dim_municipio (municipio_id),
    indicador text NOT NULL CHECK (indicador IN ('populacao_estimada', 'pib', 'pib_per_capita')),
    data_referencia date NOT NULL REFERENCES silver.dim_calendario (data),
    valor numeric,
    unidade text NOT NULL,
    motivo_ausencia text,
    resposta_id bigint NOT NULL REFERENCES bronze.resposta_fonte (resposta_id),
    PRIMARY KEY (municipio_id, indicador, data_referencia),
    CHECK ((valor IS NULL) = (motivo_ausencia IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS silver.fato_indicador_macro (
    indicador text NOT NULL CHECK (indicador IN ('ipca', 'meta_selic', 'dolar_compra')),
    data_referencia date NOT NULL REFERENCES silver.dim_calendario (data),
    valor numeric,
    unidade text NOT NULL,
    motivo_ausencia text,
    resposta_id bigint NOT NULL REFERENCES bronze.resposta_fonte (resposta_id),
    PRIMARY KEY (indicador, data_referencia),
    CHECK ((valor IS NULL) = (motivo_ausencia IS NOT NULL))
);
