DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'radar_painel') THEN
        CREATE ROLE radar_painel NOLOGIN;
    END IF;
END;
$$;

GRANT USAGE ON SCHEMA gold TO radar_painel;
GRANT SELECT ON gold.indicadores_municipio, gold.ranking_expansao, gold.contexto_macro TO radar_painel;
