# Etapa 4 — Camada silver

## Instrução usada

Continuar a construção do Radar após validar e versionar a carga bronze. Transformar os dados brutos em dimensões e fatos com tipos definidos, chaves oficiais e vínculo com a captura de origem.

## Entrega

- `sql/002_silver.sql` cria as cinco dimensões e as duas tabelas de fatos.
- `python -m src.transformacao.silver` lê a última execução concluída e publica as tabelas em uma transação. Uma nova execução atualiza as chaves existentes.
- A carga converte o PIB de mil reais para reais, associa o PIB per capita ao ano do PIB municipal e guarda os marcadores de ausência como nulo com motivo.
- O indicador `na_rmbh` usa a composição legal já conferida com os códigos do IBGE.

## Revisão

O processamento da execução `32806bb3-4460-4b59-a6d0-329ce98f9500` foi conferido no Supabase. A dimensão municipal contém 853 municípios, com 34 na RMBH. A tabela de fatos municipais tem 5.118 observações: 3.412 de população estimada, 853 de PIB e 853 de PIB per capita. A tabela macroeconômica tem 596 observações: 348 da meta Selic, 237 do dólar compra e 11 do IPCA.
