# Especificação técnica — Radar de Expansão

Referência de negócio: [PRD 1.0](prd.md). Público inicial: rede regional de academias de ticket acessível. O ranking cobre Minas Gerais fora da Região Metropolitana de Belo Horizonte (RMBH), com população de 50.000 a 500.000 habitantes, inclusive.

## Arquitetura

```mermaid
flowchart TB
    IBGE["IBGE"]
    BCB["Banco Central"]
    N8N["n8n"]
    PY["Carga inicial em Python"]
    B["PostgreSQL bronze"]
    S["PostgreSQL silver"]
    G["PostgreSQL gold"]
    UI["Streamlit"]
    IBGE --> PY
    BCB --> PY
    IBGE --> N8N
    BCB --> N8N
    PY --> B
    N8N --> B
    B --> S --> G --> UI
```

Python 3.12, Requests para as APIs, Psycopg 3 para PostgreSQL, Pandas para exploração e leitura do painel, Streamlit para a interface. O banco previsto é Supabase. O n8n dispara a atualização semanal e o Streamlit Community Cloud hospeda o painel.

## Fontes e contratos de ingestão

| Fonte | Rota e parâmetros | Conteúdo |
| --- | --- | --- |
| IBGE Localidades | `/api/v1/localidades/regioes`, `/api/v1/localidades/estados`, `/api/v1/localidades/estados/31/municipios` e `/api/v1/localidades/estados/31/regioes-imediatas` | Região oficial, UF, município e região geográfica imediata para o filtro regional. Extrair o vínculo da resposta de municípios, validando o leiaute na exploração. |
| IBGE Agregados | `/api/v3/agregados/6579/periodos/{ano}/variaveis/9324?localidades=N6[N3[31]]` | População estimada em pessoas. Descobrir os anos disponíveis em `/api/v3/agregados/6579/periodos`. |
| IBGE Agregados | `/api/v3/agregados/5938/periodos/{ano}/variaveis/37?localidades=N6[N3[31]]` | PIB municipal em mil reais. Consultar `/api/v3/agregados/5938/periodos` e os metadados da tabela para identificar cobertura e unidade. |
| IBGE PIB dos Municípios | Arquivo oficial da edição com PIB e PIB per capita por município, com URL e edição registradas | Complementa a tabela 5938 quando a publicação mais recente tiver cobertura superior. Preferir o PIB per capita oficial para manter o denominador adotado pelo IBGE. |
| IBGE Pesquisas | `/api/v1/pesquisas/38/indicadores/47001/resultados/{municipios}` | PIB per capita oficial em reais, com códigos de consulta separados por barra vertical. A resposta identifica o município pelo código de seis dígitos, cruzado com os seis primeiros dígitos da dimensão municipal. Usar o valor do mesmo ano do PIB total. |
| Composição da RMBH | [Art. 2º da LC estadual 89/2006](https://www.almg.gov.br/legislacao-mineira/texto/LCP/89/2006/) e cadastro de municípios do IBGE | A referência padrão em `referencias/rmbh.json` associa os 34 municípios da lei aos códigos do cadastro. A carga confere nomes e códigos com a resposta que mantém em bronze. O arquivo de Recortes Metropolitanos do IBGE pode ser fornecido com `--arquivo-rmbh`. |
| IBGE Agregados | `/api/v3/agregados/7060/periodos/{meses}/variaveis/63?localidades=N1[all]&classificacao=315[7169]` | IPCA mensal nacional, índice geral, em %. Confirmar o código da categoria nos metadados e o formato dos períodos na exploração. |
| BCB SGS | `/dados/serie/bcdata.sgs.{codigo}/dados?formato=json&dataInicial=dd/MM/aaaa&dataFinal=dd/MM/aaaa` | Série 432, meta Selic em % ao ano. Série 10813, dólar compra em R$/US$. |

Base das APIs do IBGE: `https://servicodados.ibge.gov.br`. Base do SGS: `https://api.bcb.gov.br`.

Para o IBGE, solicitar uma UF, uma variável e um período por chamada municipal. Se houver erro de volume, dividir por lotes de códigos de município, validar cobertura e registrar o lote enviado. Para o SGS, enviar datas nas duas extremidades e limitar cada chamada a até dez anos. Usar janelas mensais para os dados macro. Aplicar timeout e tentativas limitadas com espera crescente para falhas transitórias. Registrar o erro final com a fonte, os parâmetros e o identificador de execução.

A carga inicial contém as estimativas populacionais de 2021, 2024, 2025 e 2026. Para o crescimento, o Radar usa 2024 como início da série comparada após o Censo Demográfico 2022. A primeira publicação usa 2024–2026 e anualiza o intervalo de dois anos. O recorte evita cruzar a mudança de base demográfica entre a divulgação de 2021 e as divulgações posteriores. O IBGE pode atualizar limites municipais entre edições. [Metodologia e divulgações do IBGE](https://www.ibge.gov.br/estatisticas/sociais/populacao/9103-estimativas-de-populacao.html)

## Modelo de dados

PK indica chave primária. FK indica chave estrangeira. Campos de data sem horário usam `date`. Registrar timestamps de ingestão em `timestamptz`.

| Camada e tabela | Chave e campos centrais |
| --- | --- |
| `bronze.execucao` | `execucao_id uuid` PK, `iniciada_em timestamptz`, `concluida_em timestamptz`, `status text`, `erro text`. |
| `bronze.resposta_fonte` | `resposta_id bigint` PK, `execucao_id uuid` FK, `fonte text`, `endpoint text`, `parametros jsonb`, `ingerido_em timestamptz`, `sha256 text`, `tipo_conteudo text`, `payload_json jsonb`, `payload_original bytea`. Guardar o JSON original integral e os bytes recebidos. Para arquivos oficiais, guardar os bytes e a edição nos parâmetros. |
| `bronze.reuso_resposta` | PK `(execucao_id, resposta_id)`, com FKs para a execução consumidora e a resposta original. A visão `bronze.respostas_execucao` reúne capturas novas e reutilizadas para a silver. |
| `silver.dim_regiao` | `regiao_id smallint` PK, `nome text`, `sigla text`. |
| `silver.dim_estado` | `uf_id smallint` PK, `regiao_id smallint` FK, `nome text`, `sigla text`. |
| `silver.dim_regiao_imediata` | `regiao_imediata_id integer` PK, `uf_id smallint` FK, `nome text`. |
| `silver.dim_municipio` | `municipio_id integer` PK, `uf_id smallint` FK, `regiao_imediata_id integer` FK, `nome text`, `na_rmbh boolean`, `resposta_localidade_id bigint` FK, `resposta_metropolitana_id bigint` FK quando houver arquivo do IBGE, `referencia_metropolitana text` para a composição legal versionada. |
| `silver.dim_calendario` | `data date` PK, `ano smallint`, `mes smallint`, `inicio_mes date`. |
| `silver.fato_indicador_municipal` | PK `(municipio_id, indicador, data_referencia)`, `municipio_id integer` FK, `indicador text`, `data_referencia date` FK, `valor numeric`, `unidade text`, `motivo_ausencia text`, `resposta_id bigint` FK. Indicadores: população estimada, PIB em reais, população de referência do PIB quando publicada e PIB per capita oficial. |
| `silver.fato_indicador_macro` | PK `(indicador, data_referencia)`, `indicador text`, `data_referencia date` FK, `valor numeric`, `unidade text`, `motivo_ausencia text`, `resposta_id bigint` FK. |
| `gold.indicadores_municipio` | `municipio_id integer` PK/FK, populações recente e base em `integer` e seus anos em `smallint`, `crescimento_anual_pct numeric`, `pib_reais numeric`, `pib_per_capita_reais numeric`, `ano_pib smallint`, `elegivel boolean`, `motivos_exclusao text[]`, `respostas_fonte_ids bigint[]`, `execucao_id uuid` FK. |
| `gold.ranking_expansao` | `municipio_id integer` PK/FK para indicadores municipais, `posicao integer` única, `nota_populacao numeric`, `nota_crescimento numeric`, `nota_pib_per_capita numeric`, `nota_final numeric`. |
| `gold.contexto_macro` | PK `(mes_referencia, indicador)`, `mes_referencia date`, `indicador text`, `valor numeric`, `unidade text`, `referencia_mais_recente date`, `status text`, `respostas_fonte_ids bigint[]`, `execucao_id uuid` FK. |

## Transformações

1. **Bronze para silver.** Achatar os agregados do IBGE em linhas por indicador, município e período. Guardar códigos de município, UF e região conforme o IBGE. Interpretar números no formato da fonte, converter o PIB de mil reais para reais e mapear marcadores de ausência para nulo com motivo. Validar unicidade por chave de negócio e conservar a origem da observação usada. Em revisões oficiais, o fato corrente aponta para a captura válida mais recente e o histórico de respostas permanece em bronze.
2. **Universo municipal.** Usar a estimativa mais recente para a faixa populacional. Excluir municípios da RMBH pelo recorte oficial. Selecionar um ano-base comum, comparável e próximo de cinco anos antes da estimativa recente. Calcular crescimento anual em % como `100 × ((pop_recente / pop_base)^(1 / (ano_recente − ano_base)) − 1)`. Exigir população-base positiva. Usar PIB per capita oficial da mesma edição ou calcular `PIB em reais / população de referência compatível`. Registrar dados faltantes e períodos incompatíveis na tabela de indicadores.
3. **Ranking.** Calcular o percentil por posto médio crescente sobre os municípios elegíveis com dados completos. Converter para 0–100 com `100 × (posto_médio − 1) / (N − 1)`. Para uma única candidata, atribuir 100 aos três critérios. Ponderar população em 40%, crescimento em 35% e PIB per capita em 25%. Ordenar pela nota, crescimento e população em ordem decrescente e pelo código municipal em ordem crescente. Arredondar só na apresentação. Os filtros preservam a posição original.
4. **Contexto macro.** Mostrar 12 meses no calendário brasileiro, incluindo o corrente com sinalização de parcial. Usar a última meta Selic observada no mês, a média simples das cotações diárias de dólar compra e o IPCA mensal oficial. Para a Selic, buscar também a última observação anterior à janela quando necessária para identificar a meta vigente. Exibir IPCA como pendente até a publicação, registrar a última data observada de cada série e distinguir mês parcial de mês fechado.
5. **Painel.** Exibir até cinco candidatas, valores e períodos de referência, notas, contribuição ponderada por critério e motivo de exclusão por dado faltante. Exibir a posição original, permitir filtros de UF e região imediata e sinalizar a necessidade de conferir a presença da rede enquanto a lista de unidades estiver indisponível.

## Atualização e consistência

O agendamento de referência é segunda-feira às 08h, no fuso `America/Sao_Paulo`. A execução inicial em Python carrega a referência populacional recente, os anos candidatos à comparação, o PIB de referência e a janela macro. A atualização no n8n compara períodos e datas de modificação do IBGE, reutiliza capturas vigentes e reapura o mês macro aberto e o último mês encerrado. As consultas de localidades são atualizadas a cada execução. Dois nós nativos do Supabase leem `radar_api.estado_bronze` e publicam em `radar_api.publicacoes` pela Data API. O gatilho da segunda visão chama `bronze.publicar_radar_n8n`, que valida e publica as três camadas em uma transação.

Serializar execuções com um lock no PostgreSQL. Registrar as respostas em bronze antes de publicar silver e gold. Publicar silver e gold em uma transação após validar cobertura dos lotes, chaves e contagens. Se uma fonte falhar ou a cobertura estiver incompleta, manter a última publicação válida e registrar o erro na execução. Usar `upsert` em silver e uma reconstrução transacional em gold para permitir reprocessamento. A bronze mantém os registros de ingestão e permite reconstruir as tabelas sem consultar novamente as fontes.

## Execução prevista

Os comandos abaixo serão disponibilizados com a implementação. Configurar `DATABASE_URL` por variável de ambiente e usar credenciais de escrita para o pipeline e leitura restrita ao esquema gold para o painel.

1. Instalar as dependências com `python -m pip install -r requirements.txt`.
2. Aplicar `sql/001_bronze.sql` no PostgreSQL. O comando da silver aplica `sql/002_silver.sql` na mesma transação que publica as tabelas.
3. Executar a carga inicial com `python -m src.pipeline --carga-inicial`. O modo incremental será `python -m src.pipeline`.
4. Publicar a silver a partir da última execução bronze concluída com `python -m src.transformacao.silver`. A carga atual usa PIB per capita da API de Pesquisas para o mesmo ano do PIB total e a composição legal da RMBH em `referencias/rmbh.json`.
5. Publicar a gold com `python -m src.transformacao.gold`. O comando aplica `sql/003_gold.sql` e atualiza as três tabelas em uma transação.
6. Aplicar `sql/007_leitura_painel.sql` e configurar uma credencial PostgreSQL de leitura com acesso às três tabelas da gold. Definir `RADAR_DASHBOARD_DATABASE_URL` no ambiente local ou nos segredos do Streamlit Community Cloud. Abrir o painel localmente com `python -m streamlit run src/app/Home.py`.
7. Aplicar `sql/004_bronze_reuso.sql`, `sql/005_publicar_n8n.sql` e `sql/006_api_supabase_n8n.sql` no Supabase. Habilitar a Data API e adicionar `radar_api` à lista de esquemas expostos. As duas visões do fluxo concedem acesso somente ao papel `service_role`. Vincular a credencial Supabase aos dois nós do workflow e testar o disparo manual.
8. Publicar o painel pelo Streamlit Community Cloud.

## Referências oficiais

- [API de Localidades](https://servicodados.ibge.gov.br/api/docs/localidades)
- [API de Agregados v3](https://servicodados.ibge.gov.br/api/docs/agregados?versao=3)
- [Estimativas de população](https://www.ibge.gov.br/estatisticas/sociais/populacao/9103-estimativas-de-populacao.html)
- [PIB dos Municípios](https://www.ibge.gov.br/estatisticas/economicas/contas-nacionais/9088-produto-interno-bruto-dos-municipios.html)
- [Recortes metropolitanos](https://www.ibge.gov.br/geociencias/organizacao-do-territorio/estrutura-territorial/18354-regioes-metropolitanas-aglomeracoes-urbanas-e-regioes-integradas-de-desenvolvimento.html)
- [Meta Selic, SGS 432](https://dadosabertos.bcb.gov.br/dataset/432-taxa-de-juros---meta-selic-definida-pelo-copom)
- [Dólar compra, SGS 10813](https://dadosabertos.bcb.gov.br/dataset/10813-taxa-de-cambio---livre---dolar-americano-compra)
