# Radar de Expansão

Painel de triagem para redes de academias que avaliam em quais municípios de Minas Gerais abrir uma unidade. O ranking ajuda a escolher cidades para diligência de campo a partir de dados públicos de população e atividade econômica.

O cliente de referência é uma rede regional de academias com mensalidades acessíveis e planos de expansão no interior de Minas Gerais. A Allp Fit é um prospect em potencial para esse estudo.

**[Abrir o painel público](https://radar-expansao-mg.streamlit.app/)**

[Apresentação executiva em PDF](docs/radar-expansao-apresentacao.pdf)

## Como ler o ranking

A análise considera municípios mineiros fora da Região Metropolitana de Belo Horizonte, com 50 mil a 500 mil habitantes. Cada critério é convertido em nota de 0 a 100 pelo percentil entre as cidades elegíveis com dados completos.

| Critério | Peso | Referência da primeira publicação |
|---|---:|---|
| Tamanho de mercado | 40% | População estimada de 2026 |
| Crescimento populacional | 35% | Crescimento anualizado entre 2024 e 2026 |
| Atividade econômica por habitante | 25% | PIB per capita de 2023 |

O painel mostra as cinco primeiras cidades do recorte selecionado. No detalhe de cada cidade, apresenta a contribuição dos critérios e o PIB municipal total com o ano de referência. Para decidir onde abrir, a rede ainda precisa confirmar sua presença no município, investigar a concorrência e avaliar imóveis e custos de implantação.

![Ranking municipal e composição da nota de Pouso Alegre](docs/imagens/painel-ranking.jpg)

![Contexto econômico com Selic, dólar e IPCA](docs/imagens/painel-contexto.jpg)

## Arquitetura

```mermaid
flowchart LR
    A["IBGE e Banco Central"] --> B["Ingestão"]
    N["Agendamento n8n"] --> B
    B --> S["Supabase"]
    S --> D["Streamlit"]
```

No Supabase, a camada **bronze** preserva as respostas oficiais e as referências de ingestão. A **silver** padroniza os indicadores e a dimensão municipal. A **gold** reúne o ranking, os motivos de exclusão e o contexto econômico mensal.

O fluxo do n8n atualiza o painel toda segunda-feira, às 08h de Brasília. Ele consulta diretamente as fontes e usa nós Supabase para ler os períodos disponíveis e publicar a atualização. O teste manual registrou 12 capturas novas, 44 reaproveitadas, 853 municípios e 58 candidatas.

![Execução bem-sucedida do fluxo de atualização no n8n](docs/imagens/n8n-execucao.jpg)

## Como reproduzir

1. Crie um projeto Supabase, instale as dependências com `python -m pip install -r requirements.txt` e configure `DATABASE_URL` conforme [o exemplo](.env.example).
2. Aplique [001_bronze.sql](sql/001_bronze.sql) no SQL Editor e rode `python -m src.pipeline --carga-inicial` na raiz do repositório.
3. Aplique [005_publicar_n8n.sql](sql/005_publicar_n8n.sql) e [006_api_supabase_n8n.sql](sql/006_api_supabase_n8n.sql). Habilite a Data API, adicione `radar_api` aos esquemas expostos e importe [radar-expansao.json](n8n/radar-expansao.json). Configure a credencial do Supabase nos dois nós nativos, teste o disparo manual e publique o fluxo para ativar o agendamento.
4. Aplique [007_leitura_painel.sql](sql/007_leitura_painel.sql), configure uma credencial para o papel de leitura `radar_painel` e informe a conexão em `RADAR_DASHBOARD_DATABASE_URL`. Rode `python -m streamlit run src/app/Home.py` localmente ou configure a variável nos segredos do Streamlit Community Cloud.

Os detalhes de instalação, metodologia e testes estão em [spec.md](spec.md), [prd.md](prd.md) e nos [registros do projeto](prompts/).

## Como eu usei IA neste projeto

Usei IA para estruturar o PRD, gerar versões iniciais de scripts Python e consultas SQL e investigar erros na integração entre n8n e Supabase. A validação incluiu consultas às fontes oficiais, conferência das contagens no Supabase e um teste de ponta a ponta no n8n. Os [registros do projeto](prompts/) mostram os ajustes e os resultados de cada etapa.

## Fontes

- [IBGE · Localidades e estatísticas municipais](https://www.ibge.gov.br/cidades-e-estados.html)
- [SIDRA · Agregados e períodos do IBGE](https://sidra.ibge.gov.br/)
- [Banco Central · Séries temporais](https://dadosabertos.bcb.gov.br/)
