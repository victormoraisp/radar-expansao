CREATE OR REPLACE FUNCTION bronze.publicar_radar_n8n(p_lote jsonb)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
AS $$
DECLARE
    v_execucao uuid := gen_random_uuid();
    v_anterior uuid;
    v_hoje date := (p_lote->>'data_referencia')::date;
    v_novas integer;
    v_reutilizadas integer;
    v_municipios integer;
    v_candidatas integer;
    v_macro integer;
    v_recente integer;
    v_base integer;
    v_pib integer;
BEGIN
    IF NOT pg_try_advisory_xact_lock(3106579) THEN
        RAISE EXCEPTION 'Já existe uma atualização do Radar em andamento';
    END IF;

    SELECT execucao_id INTO v_anterior
      FROM bronze.execucao WHERE status = 'concluida'
     ORDER BY iniciada_em DESC, execucao_id DESC LIMIT 1;
    IF v_anterior IS NULL OR v_anterior IS DISTINCT FROM (p_lote->>'execucao_anterior')::uuid THEN
        RAISE EXCEPTION 'A bronze mudou durante a coleta. Execute novamente.';
    END IF;
    IF v_hoje IS DISTINCT FROM (clock_timestamp() AT TIME ZONE 'America/Sao_Paulo')::date THEN
        RAISE EXCEPTION 'A data de referência mudou durante a coleta. Execute novamente.';
    END IF;
    IF jsonb_typeof(p_lote->'novas') IS DISTINCT FROM 'array'
       OR jsonb_typeof(p_lote->'reutilizadas') IS DISTINCT FROM 'array'
       OR jsonb_typeof(p_lote->'rmbh') IS DISTINCT FROM 'object' THEN
        RAISE EXCEPTION 'Formato inválido do lote do n8n';
    END IF;

    INSERT INTO bronze.execucao (execucao_id) VALUES (v_execucao);
    INSERT INTO bronze.resposta_fonte
        (execucao_id, fonte, endpoint, parametros, sha256, tipo_conteudo, payload_json, payload_original)
    SELECT v_execucao, item->>'fonte', item->>'endpoint', item->'parametros',
           encode(sha256(convert_to(item->>'corpo', 'UTF8')), 'hex'),
           'application/json', (item->>'corpo')::jsonb, convert_to(item->>'corpo', 'UTF8')
      FROM jsonb_array_elements(p_lote->'novas') AS n(item);
    GET DIAGNOSTICS v_novas = ROW_COUNT;

    INSERT INTO bronze.reuso_resposta (execucao_id, resposta_id)
    SELECT DISTINCT v_execucao, valor::bigint
      FROM jsonb_array_elements_text(p_lote->'reutilizadas') AS ids(valor)
      JOIN bronze.respostas_execucao anterior ON anterior.resposta_id = ids.valor::bigint
     WHERE anterior.execucao_id = v_anterior;
    GET DIAGNOSTICS v_reutilizadas = ROW_COUNT;
    IF v_reutilizadas <> jsonb_array_length(p_lote->'reutilizadas') THEN
        RAISE EXCEPTION 'O lote referencia capturas fora da execução anterior';
    END IF;

    CREATE TEMP TABLE capturas_radar_n8n ON COMMIT DROP AS
    SELECT r.resposta_id, r.endpoint, r.payload_json
      FROM bronze.respostas_execucao e JOIN bronze.resposta_fonte r USING (resposta_id)
     WHERE e.execucao_id = v_execucao;

    INSERT INTO silver.dim_regiao (regiao_id, nome, sigla)
    SELECT (j->>'id')::smallint, j->>'nome', j->>'sigla'
      FROM capturas_radar_n8n c CROSS JOIN LATERAL jsonb_array_elements(c.payload_json) AS a(j)
     WHERE c.endpoint = 'https://servicodados.ibge.gov.br/api/v1/localidades/regioes'
    ON CONFLICT (regiao_id) DO UPDATE SET nome = EXCLUDED.nome, sigla = EXCLUDED.sigla;

    INSERT INTO silver.dim_estado (uf_id, regiao_id, nome, sigla)
    SELECT (j->>'id')::smallint, (j->'regiao'->>'id')::smallint, j->>'nome', j->>'sigla'
      FROM capturas_radar_n8n c CROSS JOIN LATERAL jsonb_array_elements(c.payload_json) AS a(j)
     WHERE c.endpoint = 'https://servicodados.ibge.gov.br/api/v1/localidades/estados'
    ON CONFLICT (uf_id) DO UPDATE SET regiao_id = EXCLUDED.regiao_id, nome = EXCLUDED.nome, sigla = EXCLUDED.sigla;

    INSERT INTO silver.dim_regiao_imediata (regiao_imediata_id, uf_id, nome)
    SELECT (j->>'id')::integer, 31, j->>'nome'
      FROM capturas_radar_n8n c CROSS JOIN LATERAL jsonb_array_elements(c.payload_json) AS a(j)
     WHERE c.endpoint = 'https://servicodados.ibge.gov.br/api/v1/localidades/estados/31/regioes-imediatas'
    ON CONFLICT (regiao_imediata_id) DO UPDATE SET nome = EXCLUDED.nome;

    INSERT INTO silver.dim_municipio
        (municipio_id, uf_id, regiao_imediata_id, nome, na_rmbh, resposta_localidade_id, referencia_metropolitana)
    SELECT (j->>'id')::integer, 31, (j->'regiao-imediata'->>'id')::integer, j->>'nome',
           (p_lote->'rmbh' ? (j->>'id')), c.resposta_id,
           'https://www.almg.gov.br/legislacao-mineira/texto/LCP/89/2006/'
      FROM capturas_radar_n8n c CROSS JOIN LATERAL jsonb_array_elements(c.payload_json) AS a(j)
     WHERE c.endpoint = 'https://servicodados.ibge.gov.br/api/v1/localidades/estados/31/municipios'
    ON CONFLICT (municipio_id) DO UPDATE
      SET regiao_imediata_id = EXCLUDED.regiao_imediata_id, nome = EXCLUDED.nome,
          na_rmbh = EXCLUDED.na_rmbh, resposta_localidade_id = EXCLUDED.resposta_localidade_id,
          referencia_metropolitana = EXCLUDED.referencia_metropolitana;
    GET DIAGNOSTICS v_municipios = ROW_COUNT;
    IF v_municipios = 0 OR (
        SELECT count(*) FROM silver.dim_municipio m
          JOIN jsonb_each_text(p_lote->'rmbh') r(codigo, nome)
            ON m.municipio_id = r.codigo::integer AND m.nome = r.nome
         WHERE m.na_rmbh
    ) <> 34 THEN
        RAISE EXCEPTION 'Cadastro municipal ou composição da RMBH incompleto';
    END IF;

    CREATE TEMP TABLE agregados_radar_n8n ON COMMIT DROP AS
    SELECT c.resposta_id, v->>'id' AS variavel, s->'localidade'->>'id' AS localidade,
           periodo, bruto
      FROM capturas_radar_n8n c
      CROSS JOIN LATERAL jsonb_array_elements(c.payload_json) AS a(v)
      CROSS JOIN LATERAL jsonb_array_elements(v->'resultados') AS b(r)
      CROSS JOIN LATERAL jsonb_array_elements(r->'series') AS d(s)
      CROSS JOIN LATERAL jsonb_each_text(s->'serie') AS e(periodo, bruto)
     WHERE c.endpoint LIKE 'https://servicodados.ibge.gov.br/api/v3/agregados/%/variaveis/%';

    SELECT max(periodo::integer) FILTER (WHERE variavel = '9324'),
           max(periodo::integer) FILTER (WHERE variavel = '37')
      INTO v_recente, v_pib FROM agregados_radar_n8n;
    SELECT periodo::integer INTO v_base
      FROM agregados_radar_n8n WHERE variavel = '9324' AND periodo::integer BETWEEN 2024 AND v_recente - 1
     GROUP BY periodo ORDER BY abs(periodo::integer - (v_recente - 5)), periodo LIMIT 1;
    IF v_recente IS NULL OR v_base IS NULL OR v_pib IS NULL THEN
        RAISE EXCEPTION 'Faltam períodos de referência municipais';
    END IF;

    CREATE TEMP TABLE municipal_radar_n8n ON COMMIT DROP AS
    SELECT localidade::integer AS municipio_id,
           CASE variavel WHEN '9324' THEN 'populacao_estimada' ELSE 'pib' END AS indicador,
           CASE variavel WHEN '9324' THEN make_date(periodo::integer, 7, 1)
                         ELSE make_date(periodo::integer, 12, 31) END AS data_referencia,
           bruto, CASE variavel WHEN '9324' THEN 'pessoas' ELSE 'BRL' END AS unidade,
           CASE variavel WHEN '37' THEN 1000 ELSE 1 END AS fator, resposta_id
      FROM agregados_radar_n8n WHERE variavel IN ('9324', '37')
    UNION ALL
    SELECT m.municipio_id, 'pib_per_capita', make_date(v_pib, 12, 31),
           s->'res'->>v_pib::text, 'BRL/habitante', 1, c.resposta_id
      FROM capturas_radar_n8n c
      CROSS JOIN LATERAL jsonb_array_elements(c.payload_json) AS a(v)
      CROSS JOIN LATERAL jsonb_array_elements(v->'res') AS b(s)
      JOIN silver.dim_municipio m ON left(m.municipio_id::text, 6) = left(s->>'localidade', 6)
     WHERE c.endpoint LIKE 'https://servicodados.ibge.gov.br/api/v1/pesquisas/38/indicadores/47001/%'
       AND m.uf_id = 31;

    IF EXISTS (
        SELECT 1
          FROM (VALUES ('populacao_estimada', make_date(v_recente, 7, 1)),
                       ('populacao_estimada', make_date(v_base, 7, 1)),
                       ('pib', make_date(v_pib, 12, 31)),
                       ('pib_per_capita', make_date(v_pib, 12, 31))) AS esperado(indicador, data_referencia)
          LEFT JOIN municipal_radar_n8n f USING (indicador, data_referencia)
         GROUP BY esperado.indicador, esperado.data_referencia
        HAVING count(DISTINCT f.municipio_id) <> v_municipios
    ) THEN
        RAISE EXCEPTION 'Indicadores municipais com cobertura incompleta';
    END IF;

    CREATE TEMP TABLE macro_radar_n8n ON COMMIT DROP AS
    SELECT 'ipca' AS indicador, make_date(left(periodo, 4)::integer, right(periodo, 2)::integer, 1) AS data_referencia,
           bruto, '% ao mês' AS unidade, resposta_id
      FROM agregados_radar_n8n WHERE variavel = '63'
    UNION ALL
    SELECT CASE WHEN endpoint LIKE '%.432/dados' THEN 'meta_selic' ELSE 'dolar_compra' END,
           to_date(j->>'data', 'DD/MM/YYYY'), j->>'valor',
           CASE WHEN endpoint LIKE '%.432/dados' THEN '% ao ano' ELSE 'BRL/USD' END, resposta_id
      FROM capturas_radar_n8n c CROSS JOIN LATERAL jsonb_array_elements(c.payload_json) AS a(j)
     WHERE endpoint LIKE 'https://api.bcb.gov.br/dados/serie/bcdata.sgs.%/dados';

    IF (SELECT count(DISTINCT indicador) FROM macro_radar_n8n) <> 3 THEN
        RAISE EXCEPTION 'A atualização não contém as três séries macroeconômicas';
    END IF;

    INSERT INTO silver.dim_calendario (data, ano, mes, inicio_mes)
    SELECT d::date, extract(year FROM d), extract(month FROM d), date_trunc('month', d)::date
      FROM generate_series(make_date(least(v_pib, v_recente - 5), 1, 1),
                           make_date(extract(year FROM v_hoje)::integer, 12, 31), interval '1 day') AS dias(d)
    ON CONFLICT (data) DO NOTHING;

    INSERT INTO silver.fato_indicador_municipal
        (municipio_id, indicador, data_referencia, valor, unidade, motivo_ausencia, resposta_id)
    SELECT DISTINCT ON (municipio_id, indicador, data_referencia)
           municipio_id, indicador, data_referencia,
           CASE WHEN bruto IS NOT NULL AND bruto NOT IN ('', '-', '...', '..', 'X') THEN bruto::numeric * fator END,
           unidade, CASE WHEN bruto IS NULL OR bruto IN ('', '-', '...', '..', 'X') THEN 'Fonte sem valor (' || coalesce(bruto, 'nulo') || ')' END,
           resposta_id
      FROM municipal_radar_n8n ORDER BY municipio_id, indicador, data_referencia, resposta_id DESC
    ON CONFLICT (municipio_id, indicador, data_referencia) DO UPDATE
      SET valor = EXCLUDED.valor, unidade = EXCLUDED.unidade, motivo_ausencia = EXCLUDED.motivo_ausencia,
          resposta_id = EXCLUDED.resposta_id;

    INSERT INTO silver.fato_indicador_macro (indicador, data_referencia, valor, unidade, motivo_ausencia, resposta_id)
    SELECT DISTINCT ON (indicador, data_referencia)
           indicador, data_referencia,
           CASE WHEN bruto IS NOT NULL AND bruto NOT IN ('', '-', '...', '..', 'X') THEN bruto::numeric END,
           unidade, CASE WHEN bruto IS NULL OR bruto IN ('', '-', '...', '..', 'X') THEN 'Fonte sem valor (' || coalesce(bruto, 'nulo') || ')' END,
           resposta_id
      FROM macro_radar_n8n ORDER BY indicador, data_referencia, resposta_id DESC
    ON CONFLICT (indicador, data_referencia) DO UPDATE
      SET valor = EXCLUDED.valor, unidade = EXCLUDED.unidade, motivo_ausencia = EXCLUDED.motivo_ausencia,
          resposta_id = EXCLUDED.resposta_id;

    DELETE FROM gold.ranking_expansao
     WHERE municipio_id IN (
         SELECT municipio_id FROM gold.indicadores_municipio WHERE uf = 'MG'
     );
    DELETE FROM gold.indicadores_municipio WHERE uf = 'MG';
    DELETE FROM gold.contexto_macro WHERE indicador IN ('meta_selic', 'dolar_compra', 'ipca');

    WITH insumos AS (
        SELECT m.municipio_id, m.nome, e.sigla, g.nome AS regiao,
               p.valor AS populacao, b.valor AS populacao_base, pib.valor AS produto, pc.valor AS per_capita,
               ARRAY(SELECT DISTINCT id FROM unnest(ARRAY[m.resposta_localidade_id, p.resposta_id,
                   b.resposta_id, pib.resposta_id, pc.resposta_id]) AS origem(id) WHERE id IS NOT NULL ORDER BY id) AS origens,
               array_remove(ARRAY[
                   CASE WHEN m.na_rmbh THEN 'Integra a Região Metropolitana de Belo Horizonte' END,
                   CASE WHEN p.valor IS NULL THEN 'População recente indisponível'
                        WHEN p.valor NOT BETWEEN 50000 AND 500000 THEN 'População fora da faixa de 50 mil a 500 mil' END,
                   CASE WHEN b.valor IS NULL OR b.valor <= 0 THEN 'População-base indisponível ou inválida' END,
                   CASE WHEN pib.valor IS NULL OR pib.valor <= 0 THEN 'PIB municipal indisponível ou inválido' END,
                   CASE WHEN pc.valor IS NULL OR pc.valor <= 0 THEN 'PIB per capita indisponível ou inválido' END
               ], NULL) AS motivos
          FROM silver.dim_municipio m
          JOIN silver.dim_estado e ON e.uf_id = m.uf_id
          JOIN silver.dim_regiao_imediata g USING (regiao_imediata_id)
          LEFT JOIN silver.fato_indicador_municipal p ON p.municipio_id = m.municipio_id
                AND p.indicador = 'populacao_estimada' AND p.data_referencia = make_date(v_recente, 7, 1)
          LEFT JOIN silver.fato_indicador_municipal b ON b.municipio_id = m.municipio_id
                AND b.indicador = 'populacao_estimada' AND b.data_referencia = make_date(v_base, 7, 1)
          LEFT JOIN silver.fato_indicador_municipal pib ON pib.municipio_id = m.municipio_id
                AND pib.indicador = 'pib' AND pib.data_referencia = make_date(v_pib, 12, 31)
          LEFT JOIN silver.fato_indicador_municipal pc ON pc.municipio_id = m.municipio_id
                AND pc.indicador = 'pib_per_capita' AND pc.data_referencia = make_date(v_pib, 12, 31)
         WHERE m.uf_id = 31 AND m.resposta_localidade_id IN (SELECT resposta_id FROM capturas_radar_n8n)
    )
    INSERT INTO gold.indicadores_municipio
    SELECT municipio_id, nome, sigla, regiao, populacao, v_recente, populacao_base, v_base,
           CASE WHEN populacao > 0 AND populacao_base > 0
           THEN (power(populacao / populacao_base, 1::numeric / (v_recente - v_base)) - 1) * 100 END,
           produto, per_capita, v_pib, cardinality(motivos) = 0, motivos, origens, v_execucao
      FROM insumos;

    WITH postos AS (
        SELECT municipio_id, populacao_recente, crescimento_anual_pct,
               count(*) OVER () AS n,
               2 * rank() OVER (ORDER BY populacao_recente) + count(*) OVER (PARTITION BY populacao_recente) - 3 AS p,
               2 * rank() OVER (ORDER BY crescimento_anual_pct) + count(*) OVER (PARTITION BY crescimento_anual_pct) - 3 AS c,
               2 * rank() OVER (ORDER BY pib_per_capita_reais) + count(*) OVER (PARTITION BY pib_per_capita_reais) - 3 AS r
          FROM gold.indicadores_municipio WHERE elegivel
    ), notas AS (
        SELECT *, 40*p + 35*c + 25*r AS total, 2*(n-1) AS denominador FROM postos
    )
    INSERT INTO gold.ranking_expansao
    SELECT municipio_id,
           row_number() OVER (ORDER BY total DESC, crescimento_anual_pct DESC, populacao_recente DESC, municipio_id),
           coalesce(100::numeric * p / nullif(denominador, 0), 100),
           coalesce(100::numeric * c / nullif(denominador, 0), 100),
           coalesce(100::numeric * r / nullif(denominador, 0), 100),
           coalesce(total::numeric / nullif(denominador, 0), 100)
      FROM notas;
    GET DIAGNOSTICS v_candidatas = ROW_COUNT;

    WITH grade AS (
        SELECT mes::date, s.indicador, s.unidade
          FROM generate_series(date_trunc('month', v_hoje) - interval '11 months',
                               date_trunc('month', v_hoje), interval '1 month') AS calendario(mes)
          CROSS JOIN (VALUES ('meta_selic', '% ao ano'), ('dolar_compra', 'BRL/USD'), ('ipca', '% ao mês')) AS s(indicador, unidade)
    ), serie AS (
        SELECT DISTINCT ON (indicador, data_referencia)
               indicador, data_referencia, bruto::numeric AS valor, resposta_id
          FROM macro_radar_n8n
         WHERE data_referencia <= v_hoje AND bruto IS NOT NULL AND bruto NOT IN ('', '-', '...', '..', 'X')
         ORDER BY indicador, data_referencia, resposta_id DESC
    )
    INSERT INTO gold.contexto_macro
    SELECT g.mes, g.indicador, m.valor, g.unidade,
           (SELECT max(data_referencia) FROM serie s WHERE s.indicador = g.indicador),
           CASE WHEN m.valor IS NULL THEN 'pendente'
                WHEN g.mes = date_trunc('month', v_hoje)::date THEN 'parcial' ELSE 'fechado' END,
           coalesce(m.origens, ARRAY[]::bigint[]), v_execucao
      FROM grade g
      LEFT JOIN LATERAL (
          SELECT CASE WHEN g.indicador = 'dolar_compra' THEN avg(s.valor)
                      ELSE (array_agg(s.valor ORDER BY s.data_referencia DESC))[1] END AS valor,
                 CASE WHEN g.indicador = 'dolar_compra' THEN array_agg(DISTINCT s.resposta_id ORDER BY s.resposta_id)
                      ELSE (array_agg(s.resposta_id ORDER BY s.data_referencia DESC))[1:1] END AS origens
            FROM serie s
           WHERE s.indicador = g.indicador
             AND s.data_referencia < g.mes + interval '1 month'
             AND (s.data_referencia >= g.mes OR g.indicador = 'meta_selic')
      ) m ON true;
    GET DIAGNOSTICS v_macro = ROW_COUNT;

    UPDATE bronze.execucao SET status = 'concluida', concluida_em = clock_timestamp() WHERE execucao_id = v_execucao;
    RETURN jsonb_build_object('execucao_id', v_execucao, 'novas', v_novas, 'reutilizadas', v_reutilizadas,
                              'municipios', v_municipios, 'candidatas', v_candidatas, 'linhas_contexto_macro', v_macro);
END;
$$;

REVOKE ALL ON FUNCTION bronze.publicar_radar_n8n(jsonb) FROM PUBLIC;
