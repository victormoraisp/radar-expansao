BEGIN;

CREATE SCHEMA IF NOT EXISTS radar_api;
REVOKE ALL ON SCHEMA radar_api FROM PUBLIC, anon, authenticated;
GRANT USAGE ON SCHEMA radar_api TO service_role;

CREATE OR REPLACE VIEW radar_api.estado_bronze AS
WITH anterior AS (
    SELECT execucao_id
    FROM bronze.execucao
    WHERE status = 'concluida'
    ORDER BY iniciada_em DESC, execucao_id DESC
    LIMIT 1
)
SELECT (clock_timestamp() AT TIME ZONE 'America/Sao_Paulo')::date::text AS data_referencia,
       (SELECT execucao_id FROM anterior) AS execucao_anterior,
       coalesce(jsonb_agg(jsonb_build_object(
           'resposta_id', r.resposta_id::text,
           'endpoint', r.endpoint,
           'parametros', r.parametros,
           'catalogo', CASE WHEN r.endpoint LIKE '%/agregados/%/periodos' THEN r.payload_json END
       ) ORDER BY r.resposta_id), '[]'::jsonb) AS respostas
FROM anterior a
JOIN bronze.respostas_execucao e USING (execucao_id)
JOIN bronze.resposta_fonte r USING (resposta_id);

CREATE OR REPLACE VIEW radar_api.publicacoes AS
SELECT NULL::jsonb AS lote, NULL::jsonb AS resultado
WHERE false;

CREATE OR REPLACE FUNCTION radar_api.publicar_lote()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF NEW.lote IS NULL THEN
        RAISE EXCEPTION 'Informe o lote da atualização';
    END IF;
    NEW.resultado := bronze.publicar_radar_n8n(NEW.lote);
    NEW.lote := NULL;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE TRIGGER publicar_lote
INSTEAD OF INSERT ON radar_api.publicacoes
FOR EACH ROW EXECUTE FUNCTION radar_api.publicar_lote();

REVOKE ALL ON FUNCTION radar_api.publicar_lote() FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON radar_api.estado_bronze, radar_api.publicacoes FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT ON radar_api.estado_bronze TO service_role;
GRANT INSERT (lote), SELECT ON radar_api.publicacoes TO service_role;

NOTIFY pgrst, 'reload schema';

COMMIT;
