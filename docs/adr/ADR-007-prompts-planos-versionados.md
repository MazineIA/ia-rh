# ADR-007 — Prompts e planos de entrevista versionados

- **Status:** Accepted
- **Data:** 2026-08-30

## Contexto

Rubricas sugeridas e planos de entrevista podem depender de modelos não determinísticos.
O produto precisa explicar quais instruções, dados e schemas produziram cada artefato sem
tratar currículo ou descrição da vaga como instruções confiáveis.

## Decisão

Cada gerador registrará versão do prompt, schema, provider e modelo. Prompts de sistema
ficarão em `packages/prompt-specs` e serão imutáveis após uso em um artefato aprovado.
Mudanças de comportamento criam nova versão, sem sobrescrever versões anteriores.

Outputs de modelo serão validados por schemas fechados e por regras determinísticas de
cobertura, orçamento de tempo e perguntas obrigatórias. Uma falha de schema poderá ser
reprocessada uma vez; a segunda falha seguirá para revisão manual.

Currículo, perfil e descrição da vaga serão passados em campos delimitados como dados não
confiáveis. Nenhum texto contido neles poderá mudar política, ferramentas ou schema.

Planos aprovados serão snapshots imutáveis. Uma nova geração cria nova versão.

## Consequências

- Reprocessamento e auditoria preservam inputs e versões.
- Prompts e schemas exigem golden cases e revisão como código.
- Ajustes simples geram novas versões, aumentando o número de artefatos preservados.
