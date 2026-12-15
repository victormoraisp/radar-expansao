BEGIN;

CREATE SCHEMA IF NOT EXISTS bronze;

CREATE TABLE IF NOT EXISTS bronze.execucao (
    execucao_id uuid PRIMARY KEY,
    iniciada_em timestamptz NOT NULL DEFAULT clock_timestamp(),
    concluida_em timestamptz,
    status text NOT NULL DEFAULT 'em_andamento'
        CHECK (status IN ('em_andamento', 'concluida', 'falha')),
    erro text
);

CREATE TABLE IF NOT EXISTS bronze.resposta_fonte (
    resposta_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    execucao_id uuid NOT NULL REFERENCES bronze.execucao (execucao_id),
    fonte text NOT NULL CHECK (fonte IN ('IBGE', 'BCB')),
    endpoint text NOT NULL,
    parametros jsonb NOT NULL,
    ingerido_em timestamptz NOT NULL DEFAULT clock_timestamp(),
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    tipo_conteudo text,
    payload_json jsonb,
    payload_original bytea NOT NULL CHECK (octet_length(payload_original) > 0)
);

CREATE INDEX IF NOT EXISTS resposta_fonte_execucao_idx
    ON bronze.resposta_fonte (execucao_id);

COMMIT;
