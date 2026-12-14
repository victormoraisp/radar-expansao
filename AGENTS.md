# Regras do Radar de Expansão

Leia [prd.md](prd.md) e [spec.md](spec.md) antes de iniciar uma alteração. Use o PRD para o recorte e os critérios de negócio. Atualize a especificação na mesma mudança que alterar um contrato de dados, a arquitetura ou a metodologia.

## Organização

| Caminho | Uso |
| --- | --- |
| `src/ingestao/` | Clientes do IBGE e do Banco Central e persistência em bronze. |
| `src/transformacao/` | Tratamento, validação e publicação em silver e gold. |
| `src/app/` | Painel Streamlit. |
| `sql/` | DDL e migrações do PostgreSQL. |
| `n8n/` | Exportações dos workflows sem credenciais. |
| `prompts/` | Registro das instruções, entregas da IA e ajustes revisados. |

Use `snake_case` sem acentos em arquivos, funções, tabelas e colunas. Use nomes que indiquem unidade e referência, como `pib_reais` e `ano_pib`. Preserve códigos oficiais de município como chaves. Escreva textos do painel e documentação em português.

## Dados e validação

- Preserve as respostas brutas em bronze. Faça limpeza, deduplicação e conversões em silver.
- Vincule os registros tratados às capturas de origem. Registre revisões, dados ausentes e motivos de exclusão.
- Busque dados nas fontes oficiais em lotes. Valide cobertura, unidades, períodos, chaves e resultados do ranking antes de publicar.
- Use variáveis de ambiente para credenciais e segredos. Versione apenas configurações de exemplo e exportações sanitizadas.
- Preserve os pesos, a faixa populacional e os desempates do PRD. Discuta mudanças de negócio com o responsável pelo projeto.
- Registre no diretório de prompts as decisões delegadas à IA e as correções verificadas na revisão.
- Faça commits curtos e descritivos, uma mudança verificável por commit. Exemplo: `docs: documenta metodologia do ranking municipal`.
