# PRD — Radar de Expansão para academias

**Versão:** 1.0 · Aprovado em 14/12/2026  
**Data:** 14/12/2026

## Cliente e decisão

O cliente de referência é uma rede regional de academias de ticket acessível, com unidades em operação e interesse em abrir novas unidades no interior de Minas Gerais. O usuário principal é a pessoa responsável pela expansão na rede. A Allp Fit é um prospect em potencial. O projeto usa um cliente de referência e não pressupõe parceria, acesso a dados internos ou validação pela empresa.

A rede precisa reduzir a lista de cidades a pesquisar antes de dedicar tempo a visitas, levantamento de concorrentes e avaliação de imóveis. O Radar deve apresentar até cinco municípios prioritários, explicar a posição de cada um e apoiar a escolha de dois ou três para diligência de campo.

## Perguntas de negócio

1. Quais cinco municípios fora da Região Metropolitana de Belo Horizonte merecem avaliação primeiro para uma nova unidade?
2. Quanto do resultado de cada município vem do tamanho do mercado, do crescimento populacional e da atividade econômica por habitante?
3. Como Selic, IPCA e dólar evoluíram nos últimos 12 meses e o que a equipe deve acompanhar ao orçar financiamento, custos e equipamentos?

## Recorte e critérios do ranking

O ranking inicial cobre municípios de Minas Gerais fora da Região Metropolitana de Belo Horizonte. A faixa proposta de **50 mil a 500 mil habitantes**, inclusive, concentra a investigação em cidades médias e mantém coerência com a capacidade operacional presumida para a rede de referência. A faixa e os pesos abaixo são hipóteses de negócio para validar com o cliente.

| Critério | Peso | Indicador | Justificativa |
| --- | ---: | --- | --- |
| Tamanho de mercado | 40% | População residente na estimativa anual mais recente disponível | Uma academia de ticket acessível depende de volume de matrículas e de uma base potencial ampla. |
| Crescimento populacional | 35% | Taxa anualizada entre a estimativa mais recente e uma estimativa comparável anterior | O crescimento ajuda a identificar cidades cujo mercado potencial vem aumentando. |
| Atividade econômica por habitante | 25% | PIB municipal em reais dividido pela população de referência do mesmo ano | Acrescenta uma dimensão econômica à triagem. O indicador mede produção por habitante e o poder de compra do público-alvo requer validação própria. |

Para o crescimento, escolher uma base comum com série comparável, preferencialmente a observação disponível mais próxima de cinco anos antes da medição recente. Mostrar os anos efetivamente usados e calcular a variação anualizada pelo intervalo real. Para o PIB per capita, usar a população de referência do próprio PIB quando disponível ou uma população compatível do mesmo ano. Exibir separadamente os anos do PIB e da estimativa populacional usada para o tamanho de mercado.

Converter cada critério em nota de 0 a 100 pelo percentil no universo mineiro elegível com dados completos, dando a mesma nota a valores empatados. Calcular a nota final pela média ponderada dos três critérios. Em empate na nota final, ordenar pelo maior crescimento populacional, pela maior população e, por fim, pelo código do município. Filtros de consulta preservam a posição do ranking original. Municípios sem dado comparável em algum critério terão seu motivo de exclusão visível.

Quando houver uma lista atualizada de unidades da rede, o painel poderá ocultar municípios já atendidos para selecionar cidades inéditas. Na ausência dessa lista, o painel apresentará candidatos e sinalizará que a presença da rede ainda precisa ser conferida.

## Contexto econômico

O painel apresenta Selic, câmbio e IPCA por mês para apoiar o orçamento de abertura. A Selic orienta a análise de financiamento, o IPCA contextualiza a pressão sobre custos e o dólar sinaliza exposição a equipamentos com componentes importados. As séries nacionais complementam a leitura e ficam fora da pontuação municipal. O painel mostra os períodos de referência e sinaliza quando um mês ainda está incompleto.

## Escopo

| Incluído no projeto | Reservado para a diligência comercial |
| --- | --- |
| Ingestão de dados oficiais do IBGE e do Banco Central, com rastreabilidade nas camadas bronze, silver e gold. | Confirmar presença da rede, concorrentes diretos, preços praticados e área de influência. |
| Ranking municipal, notas por critério, contexto econômico e dashboard com filtros por região e estado. O estado inicial é Minas Gerais. | Medir acesso, estacionamento, aluguel, fluxo e adequação de imóveis. |
| Atualização automatizada via n8n, dashboard Streamlit publicado e documentação reproduzível. | Estimar demanda, investimento, margem, retorno e prazo de recuperação do capital com dados do cliente. |

## Critérios de aceite

- O dashboard mostra as cinco primeiras cidades quando há pelo menos cinco candidatas elegíveis, ou todas as elegíveis quando esse número é menor.
- Cada cidade ranqueada exibe os valores de origem, os períodos, as três notas e a nota final. A metodologia permite reproduzir a classificação.
- O usuário consegue identificar as cidades prioritárias e o principal motivo da posição de cada uma em até 30 segundos a partir da abertura do painel.
- Municípios excluídos por falta de dados têm o motivo registrado. A atualização automatizada preserva a rastreabilidade até a fonte.
- O contexto econômico exibe as três séries e indica a última referência disponível de cada indicador.

## Fontes previstas

- [IBGE — API de Localidades](https://servicodados.ibge.gov.br/api/docs/localidades)
- [IBGE — API de Agregados](https://servicodados.ibge.gov.br/api/docs/agregados?versao=3)
- [Banco Central — Portal de Dados Abertos](https://dadosabertos.bcb.gov.br/)