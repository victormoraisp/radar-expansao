# Etapa 7 — Painel executivo

## O que pedi

Em resumo, pedi um painel no Streamlit com as cinco cidades prioritárias, a composição das notas e as últimas referências de Selic, dólar e IPCA a partir das tabelas da Gold.

## O que a IA entregou

- `src/app/Home.py` mostra o ranking e preserva a posição estadual ao aplicar os filtros de UF e região imediata. A seleção de município detalha valores e períodos de origem, notas, pesos e pontos na nota final.
- As séries de Selic, dólar compra e IPCA aparecem em gráficos mensais, com a última referência e a situação do mês corrente.
- O painel lista os motivos de exclusão, explica a metodologia e sinaliza a verificação da presença da rede nos municípios candidatos.
- `sql/007_leitura_painel.sql` cria o papel de leitura para as três tabelas da gold. A credencial de conexão fica a cargo da configuração no Supabase e nos segredos do Streamlit.

## Publicação

Configurar `RADAR_DASHBOARD_DATABASE_URL` nos segredos do Streamlit Community Cloud e usar `src/app/Home.py` como arquivo principal. O mesmo nome de variável funciona para executar localmente.

O painel foi publicado em [radar-expansao-mg.streamlit.app](https://radar-expansao-mg.streamlit.app/). O acesso público foi conferido, com 58 candidatas no ranking e as três séries de contexto econômico carregadas do Supabase.

## O que foi ajustado na revisão

O painel publicado mostrava o PIB per capita. A revisão do enunciado identificou que o detalhe de cada município também precisava mostrar o PIB total. A correção foi publicada no commit `d2c3ec3` e conferida no painel público. Para Pouso Alegre, o detalhe passou a mostrar o PIB municipal de 2023 de R$ 14.201.206.000,00.
