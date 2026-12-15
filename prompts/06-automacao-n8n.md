# Etapa 6 — Atualização automática

## Instrução usada

Continuar após validar a gold. Preparar a atualização semanal do Radar no n8n, aproveitando as respostas que já estão na bronze e mantendo a última publicação disponível se a atualização falhar.

## Entrega

- `python -m src.pipeline` consulta o catálogo de períodos do IBGE e reutiliza as capturas vigentes. Os dados novos ficam na bronze com os bytes da fonte; os reutilizados mantêm o identificador e a data da coleta original.
- A rotina reapura o mês corrente e o imediatamente anterior. Silver e gold são publicadas na mesma transação, sob o lock do Radar.
- `n8n/radar-expansao.json` oferece disparo manual e agendamento às segundas-feiras, às 08h de Brasília.
- `n8n/compose.yaml` inicia o serviço Python na rede Docker compartilhada com o n8n.

## Instalação

No servidor do n8n, preencher as variáveis de `.env.example` em um arquivo privado. A conexão de banco deve usar modo de sessão. Informar a rede Docker usada pelo n8n em `RADAR_DOCKER_NETWORK` e subir o serviço a partir da raiz do projeto com `docker compose --env-file .env -f n8n/compose.yaml up -d --build`.

Importar `n8n/radar-expansao.json`, associar ao nó HTTP uma credencial do tipo Header Auth com cabeçalho `Authorization` e valor `Bearer <token do serviço>`. Executar o disparo manual e publicar o workflow depois de conferir o retorno e as tabelas no Supabase.

## Validação

A validação local cobriu a reutilização de capturas e a estrutura do workflow. A execução incremental `3d69e505-1a3e-466d-bd05-dfe864f4b70e` foi conferida no Supabase: 12 capturas novas e 44 reutilizadas. Foram publicados 853 municípios, 5.118 fatos municipais, 596 fatos macroeconômicos, 58 candidatas e 36 linhas de contexto macro. O disparo pelo n8n permanece pendente de instalação do serviço no servidor.
