# Etapa 6 — Atualização automática

## O que pedi

Pedi uma atualização semanal que reaproveitasse as respostas da Bronze e preservasse a última publicação válida se alguma fonte falhasse. Na revisão, delimitei a implantação à instância de n8n que já existia e pedi que o fluxo usasse nós do Supabase.

## O que a IA entregou

- `python -m src.pipeline` consulta o catálogo de períodos do IBGE e reutiliza as capturas vigentes. Os dados novos ficam na bronze com os bytes da fonte; os reutilizados mantêm o identificador e a data da coleta original.
- A rotina reapura o mês corrente e o imediatamente anterior. Silver e gold são publicadas na mesma transação, sob o lock do Radar.
- `n8n/radar-expansao.json` oferece disparo manual e agendamento às segundas-feiras, às 08h de Brasília.
- O n8n consulta diretamente as APIs do IBGE e do Banco Central. Os nós nativos do Supabase leem o último estado da bronze e publicam as capturas pelas visões de `radar_api`.

## Instalação

Concluir a carga inicial em Python antes de agendar a atualização. No SQL Editor do Supabase, aplicar `sql/004_bronze_reuso.sql`, `sql/005_publicar_n8n.sql` e `sql/006_api_supabase_n8n.sql`. O último arquivo cria o esquema `radar_api` e as duas visões. Habilitar a Data API e incluir `radar_api` na lista de esquemas expostos.

Importar `n8n/radar-expansao.json` na instância existente. Associar a credencial **Supabase API** do projeto aos nós **Estado da bronze** e **Publicar bronze, silver e gold**. Executar o disparo manual e publicar o fluxo depois de conferir as tabelas no Supabase.

## Validação

A execução incremental em Python `3d69e505-1a3e-466d-bd05-dfe864f4b70e` foi conferida no Supabase. O teste manual pelo n8n também terminou com sucesso, com a execução `a9cb9077-9721-42d2-b914-27f0503b3e42`. O nó Supabase de publicação retornou 12 capturas novas, 44 reutilizadas, 853 municípios, 58 candidatas e 36 linhas de contexto macro. O ajuste para filtrar a substituição dos resultados anteriores na gold foi validado nesse teste.

O workflow foi publicado. O n8n confirmou o cron `0 8 * * 1` e o fuso padrão da instância `America/Sao_Paulo`.

## O que mudou na revisão

A primeira proposta incluía Docker e um serviço Python para atender ao n8n. A versão final usa o n8n existente, com consultas diretas às fontes e dois nós nativos do Supabase. O serviço separado e os arquivos Docker foram retirados. Rodei a carga incremental em Python pelo PowerShell. No n8n, a execução manual bem-sucedida foi conferida na versão publicada.
