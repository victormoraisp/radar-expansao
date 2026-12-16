# Etapa 4 — Camada silver

## O que pedi

Em resumo, pedi a transformação dos dados da Bronze em dimensões e fatos com tipos definidos, códigos oficiais e referência à captura de origem.

## O que a IA entregou

- `sql/002_silver.sql` cria as cinco dimensões e as duas tabelas de fatos.
- `python -m src.transformacao.silver` lê a última execução concluída e publica as tabelas em uma transação. Uma nova execução atualiza as chaves existentes.
- A carga converte o PIB de mil reais para reais, associa o PIB per capita ao ano do PIB municipal e guarda os marcadores de ausência como nulo com motivo.
- O indicador `na_rmbh` usa a composição legal já conferida com os códigos do IBGE.

## O que foi conferido

Rodei a transformação no PowerShell. A saída confirmou a publicação de 853 municípios, 5.118 fatos municipais e 596 fatos macroeconômicos a partir da execução `32806bb3-4460-4b59-a6d0-329ce98f9500`. A conferência separou os 34 municípios da RMBH e detalhou as contagens por indicador no Supabase.

| Fatos municipais | Registros | Fatos macroeconômicos | Registros |
| --- | ---: | --- | ---: |
| População estimada | 3.412 | Meta Selic | 348 |
| PIB | 853 | Dólar compra | 237 |
| PIB per capita | 853 | IPCA | 11 |
