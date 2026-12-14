# Etapa 2 — Exploração das APIs

## Consulta realizada

A partir do PRD e da especificação, testar uma amostra de cada indicador obrigatório e registrar as referências e os formatos retornados. Consultas realizadas em 14/12/2026.

| Indicador | Consulta | Resultado da amostra |
| --- | --- | --- |
| População estimada | [IBGE 6579, variável 9324, Uberlândia, 2026](https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos/2026/variaveis/9324?localidades=N6%5B3170206%5D) | 768.339 pessoas. O valor aparece em `resultados[].series[].serie`, indexado pelo ano. |
| PIB municipal | [IBGE 5938, variável 37, Uberlândia, 2023](https://servicodados.ibge.gov.br/api/v3/agregados/5938/periodos/2023/variaveis/37?localidades=N6%5B3170206%5D) | 51.065.684 mil reais. Multiplicar por 1.000 na transformação para reais. |
| IPCA mensal | [IBGE 7060, variável 63, Brasil, novembro de 2026](https://servicodados.ibge.gov.br/api/v3/agregados/7060/periodos/202611/variaveis/63?localidades=N1%5Ball%5D&classificacao=315%5B7169%5D) | 0,36%. A classificação `315[7169]` retornou o índice geral. A chave do mês é `202611`. |
| Meta Selic | [SGS 432, 01 a 10/12/2026](https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados?formato=json&dataInicial=01/12/2026&dataFinal=10/12/2026) | Dez registros no intervalo, inclusive fim de semana. Campos `data` e `valor` como texto. |
| Dólar compra | [SGS 10813, 01 a 10/12/2026](https://api.bcb.gov.br/dados/serie/bcdata.sgs.10813/dados?formato=json&dataInicial=01/12/2026&dataFinal=10/12/2026) | Oito registros no mesmo intervalo. Calcular a média mensal com as cotações publicadas. |

## Decisões e verificações pendentes

- A [lista de períodos da população](https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos) inclui 2021 e 2024–2026. A janela de cinco anos aponta para 2021, mas a comparabilidade precisa ser confirmada nas notas metodológicas antes de selecionar o ano-base.
- A [lista de períodos do PIB](https://servicodados.ibge.gov.br/api/v3/agregados/5938/periodos) vai até 2023. A tabela 5938 fornece o PIB total de 2023 na amostra. Para o PIB per capita, conferir o arquivo da publicação oficial da mesma edição.
- As chamadas do IBGE foram testadas com recortes pequenos. A cobertura de todos os municípios mineiros, o cruzamento da RMBH e a execução pelo Python seguem para a validação da carga.
