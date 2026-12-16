# Etapa 2 — Exploração das APIs

## O que pedi

Em resumo, pedi uma amostra pequena para cada indicador do PRD, com o formato das respostas, os períodos e as unidades de medida.

## O que a IA entregou

Consultas realizadas em 14/12/2026.

| Indicador | Consulta | Resultado da amostra |
| --- | --- | --- |
| População estimada | [IBGE 6579, variável 9324, Uberlândia, 2026](https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos/2026/variaveis/9324?localidades=N6%5B3170206%5D) | 768.339 pessoas. O valor aparece em `resultados[].series[].serie`, indexado pelo ano. |
| PIB municipal | [IBGE 5938, variável 37, Uberlândia, 2023](https://servicodados.ibge.gov.br/api/v3/agregados/5938/periodos/2023/variaveis/37?localidades=N6%5B3170206%5D) | 51.065.684 mil reais. Multiplicar por 1.000 na transformação para reais. |
| IPCA mensal | [IBGE 7060, variável 63, Brasil, novembro de 2026](https://servicodados.ibge.gov.br/api/v3/agregados/7060/periodos/202611/variaveis/63?localidades=N1%5Ball%5D&classificacao=315%5B7169%5D) | 0,36%. A classificação `315[7169]` retornou o índice geral. A chave do mês é `202611`. |
| Meta Selic | [SGS 432, 01 a 10/12/2026](https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados?formato=json&dataInicial=01/12/2026&dataFinal=10/12/2026) | Dez registros no intervalo, inclusive fim de semana. Campos `data` e `valor` como texto. |
| Dólar compra | [SGS 10813, 01 a 10/12/2026](https://api.bcb.gov.br/dados/serie/bcdata.sgs.10813/dados?formato=json&dataInicial=01/12/2026&dataFinal=10/12/2026) | Oito registros no mesmo intervalo. Calcular a média mensal com as cotações publicadas. |

## O que foi ajustado após a exploração

- A [lista de períodos da população](https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos) incluía 2021 e 2024–2026. A publicação adotou 2024 como base comparável após o Censo 2022. O cálculo e a justificativa estão no [registro da Gold](05-camada-gold.md).
- A [lista de períodos do PIB](https://servicodados.ibge.gov.br/api/v3/agregados/5938/periodos) ia até 2023. A tabela 5938 forneceu o PIB total. O PIB per capita da mesma edição veio da API de Pesquisas do IBGE, conforme o [registro da Bronze](03-camada-bronze.md).
- A cobertura de Minas Gerais e o cruzamento com a composição da RMBH foram conferidos na carga completa, depois dos testes por amostra.
