CREATE SCHEMA IF NOT EXISTS gold;

CREATE TABLE IF NOT EXISTS gold.indicadores_municipio (
    municipio_id integer PRIMARY KEY REFERENCES silver.dim_municipio (municipio_id),
    municipio text NOT NULL,
    uf text NOT NULL,
    regiao_imediata text NOT NULL,
    populacao_recente integer,
    ano_populacao_recente smallint NOT NULL,
    populacao_base integer,
    ano_populacao_base smallint NOT NULL,
    crescimento_anual_pct numeric,
    pib_reais numeric,
    pib_per_capita_reais numeric,
    ano_pib smallint NOT NULL,
    elegivel boolean NOT NULL,
    motivos_exclusao text[] NOT NULL,
    respostas_fonte_ids bigint[] NOT NULL,
    execucao_id uuid NOT NULL REFERENCES bronze.execucao (execucao_id),
    CHECK (elegivel = (cardinality(motivos_exclusao) = 0))
);

CREATE TABLE IF NOT EXISTS gold.ranking_expansao (
    municipio_id integer PRIMARY KEY REFERENCES gold.indicadores_municipio (municipio_id),
    posicao integer NOT NULL UNIQUE CHECK (posicao > 0),
    nota_populacao numeric NOT NULL CHECK (nota_populacao BETWEEN 0 AND 100),
    nota_crescimento numeric NOT NULL CHECK (nota_crescimento BETWEEN 0 AND 100),
    nota_pib_per_capita numeric NOT NULL CHECK (nota_pib_per_capita BETWEEN 0 AND 100),
    nota_final numeric NOT NULL CHECK (nota_final BETWEEN 0 AND 100)
);

CREATE TABLE IF NOT EXISTS gold.contexto_macro (
    mes_referencia date NOT NULL,
    indicador text NOT NULL,
    valor numeric,
    unidade text NOT NULL,
    referencia_mais_recente date,
    status text NOT NULL CHECK (status IN ('parcial', 'fechado', 'pendente')),
    respostas_fonte_ids bigint[] NOT NULL,
    execucao_id uuid NOT NULL REFERENCES bronze.execucao (execucao_id),
    PRIMARY KEY (mes_referencia, indicador)
);
