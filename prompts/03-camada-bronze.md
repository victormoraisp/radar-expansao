# Etapa 3 — Camada bronze

## Instrução usada

Continuar após o commit da exploração das APIs, seguindo o PRD e a especificação do Radar. A coleta inicial deve guardar a resposta bruta, com fonte, endpoint, parâmetros e horário de ingestão.

## Entrega

- `sql/001_bronze.sql` cria as tabelas de execuções e respostas.
- `src/ingestao/bronze.py` captura as APIs, divide as consultas municipais rejeitadas em lotes e grava o JSON e os bytes recebidos. A captura dos arquivos oficiais de PIB e composição metropolitana recebe as respectivas URLs.
- A ingestão usa `DATABASE_URL` no ambiente. O arquivo de exemplo usa dados fictícios.

## Execução

Aplicar `sql/001_bronze.sql` no PostgreSQL, instalar as dependências de `requirements.txt` e executar `python -m src.ingestao.bronze` a partir da raiz do projeto. Para incluir os arquivos oficiais, usar `--arquivo-pib` e `--arquivo-rmbh` com as URLs do IBGE. No PowerShell, carregar `DATABASE_URL` no processo antes de rodar o comando.

## Revisão desta etapa

Cada captura confirmada fica disponível para reprocessamento quando uma consulta posterior falha. A execução registra a falha e suas respostas continuam associadas pelo identificador da execução. O carregamento em um PostgreSQL real depende da configuração do banco.
