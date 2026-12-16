# Etapa 7 — Painel executivo

## Instrução usada

Construir o painel do Streamlit com as três tabelas da gold. Mostrar rapidamente as cinco cidades prioritárias, os motivos de classificação e as últimas referências macroeconômicas.

## Entrega

- `src/app/Home.py` mostra o ranking e preserva a posição estadual ao aplicar os filtros de UF e região imediata. A seleção de município detalha valores e períodos de origem, notas, pesos e pontos na nota final.
- As séries de Selic, dólar compra e IPCA aparecem em gráficos mensais, com a última referência e a situação do mês corrente.
- O painel lista os motivos de exclusão, explica a metodologia e sinaliza a verificação da presença da rede nos municípios candidatos.
- `sql/007_leitura_painel.sql` cria o papel de leitura para as três tabelas da gold. A credencial de conexão fica a cargo da configuração no Supabase e nos segredos do Streamlit.

## Publicação

Configurar `RADAR_DASHBOARD_DATABASE_URL` nos segredos do Streamlit Community Cloud e usar `src/app/Home.py` como arquivo principal. O mesmo nome de variável funciona para executar localmente.

O painel foi publicado em [radar-expansao-mg.streamlit.app](https://radar-expansao-mg.streamlit.app/). O acesso público foi conferido, com 58 candidatas no ranking e as três séries de contexto econômico carregadas do Supabase.
