# Etapa 3 — Camada bronze

## O que pedi

Em resumo, pedi a coleta inicial no Supabase seguindo o PRD, com a resposta bruta, a fonte, o endpoint, os parâmetros e o horário de ingestão.

## O que a IA entregou

- `sql/001_bronze.sql` cria as tabelas de execuções e respostas.
- `src/ingestao/bronze.py` captura as APIs, divide as consultas municipais rejeitadas em lotes e grava o JSON e os bytes recebidos. A captura dos arquivos oficiais de PIB e composição metropolitana recebe as respectivas URLs.
- A ingestão usa `DATABASE_URL` no ambiente. O arquivo de exemplo usa dados fictícios.

## Execução

Aplicar `sql/001_bronze.sql` no PostgreSQL, instalar as dependências de `requirements.txt` e executar `python -m src.ingestao.bronze` a partir da raiz do projeto. Para incluir os arquivos oficiais, usar `--arquivo-pib` e `--arquivo-rmbh` com as URLs do IBGE. No PowerShell, carregar `DATABASE_URL` no processo antes de rodar o comando.

## O que mudou no teste

Cada captura confirmada fica disponível para reprocessamento quando uma consulta posterior falha. A execução registra a falha e suas respostas continuam associadas pelo identificador da execução. O carregamento em um PostgreSQL real depende da configuração do banco.

Na primeira execução no Supabase, as APIs gravaram 47 respostas e o servidor de arquivos do IBGE excedeu o tempo de conexão na transferência do ZIP do PIB. A opção `--retomar <execucao_id>` reaproveita as respostas da execução com falha. Sem `--arquivo-pib`, a coleta usa a API de Pesquisas do IBGE para o PIB per capita. Os registros de PIB total da tabela 5938 continuam associados à execução.

A retomada gravou os nove lotes de PIB per capita, mas o download da planilha de composição metropolitana também excedeu o tempo de conexão. Como referência padrão, `referencias/rmbh.json` registra os 34 municípios definidos no art. 2º da LC estadual 89/2006. Os 34 nomes e códigos foram conferidos com o cadastro de municípios mineiros já gravado na bronze.

Rodei a retomada no PowerShell e a execução `32806bb3-4460-4b59-a6d0-329ce98f9500` foi concluída. A conferência no Supabase registrou 56 respostas, sendo 32 do IBGE e 24 do Banco Central.
