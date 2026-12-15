CREATE TABLE IF NOT EXISTS bronze.reuso_resposta (
    execucao_id uuid NOT NULL REFERENCES bronze.execucao (execucao_id),
    resposta_id bigint NOT NULL REFERENCES bronze.resposta_fonte (resposta_id),
    PRIMARY KEY (execucao_id, resposta_id)
);

CREATE OR REPLACE VIEW bronze.respostas_execucao AS
SELECT execucao_id, resposta_id FROM bronze.resposta_fonte
UNION ALL
SELECT execucao_id, resposta_id FROM bronze.reuso_resposta;
