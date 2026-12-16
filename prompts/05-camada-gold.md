# Etapa 5 — Camada gold

## O que pedi

Em resumo, pedi a publicação das tabelas de triagem de cidades e de contexto econômico com os critérios e os pesos do PRD aprovado.

## O que a IA entregou

- `gold.indicadores_municipio` reúne população, crescimento, PIB, PIB per capita, referências e motivos de exclusão.
- `gold.ranking_expansao` guarda posições e notas. O cálculo usa percentis por posto médio, pesos de 40%, 35% e 25% e os desempates do PRD.
- `gold.contexto_macro` reúne 12 meses de meta Selic, dólar compra e IPCA, com a última referência observada por série e o estado de publicação do mês.
- `python -m src.transformacao.gold` publica as três tabelas juntas e mantém os vínculos com as capturas da bronze.

## O que foi ajustado na metodologia

A publicação inicial adotou 2024 como base comparável da população após o Censo 2022. O crescimento de 2024 a 2026 foi anualizado pelo intervalo de dois anos. O tamanho do mercado usa 2026. O PIB e o PIB per capita usam a referência comum disponível na Silver, 2023. [Metodologia das estimativas do IBGE](https://www.ibge.gov.br/estatisticas/sociais/populacao/9103-estimativas-de-populacao.html)

## O que foi conferido

A validação local cobre os limites de população, o recorte metropolitano, os empates, os pesos e as referências do contexto macro. A execução `32806bb3-4460-4b59-a6d0-329ce98f9500` publicou 853 municípios, 58 candidatas e 36 linhas macroeconômicas. O ranking consultado no Supabase começa com Pouso Alegre, Uberaba, Araxá, Patos de Minas e Varginha, nessa ordem. A meta Selic e o câmbio têm dados até 14/12/2026. A última referência publicada do IPCA é novembro de 2026.
