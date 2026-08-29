# ADR-001 — Arquitetura modular em monorepo

- **Status:** Accepted
- **Data:** 2026-08-28

## Contexto

O produto combina frontend TypeScript, API Python, agente de voz, jobs, contratos e especificações de prompt. As partes evoluem juntas durante o piloto e precisam compartilhar revisão, CI e documentação.

## Decisão

Manter um monorepo com limites explícitos:

```text
apps/web
services/api
services/voice-agent
services/worker
packages/contracts
packages/prompt-specs
docs
infra
tests
```

Cada aplicação terá dependências e comandos próprios. Compartilhamento ocorrerá por contratos versionados, não por importações acidentais entre serviços.

## Consequências

- Mudanças coordenadas podem ser revisadas em conjunto.
- CI pode detectar divergências de contrato.
- O repositório exige convenções claras de ownership e comandos raiz.
- Monorepo não significa um único processo nem um único deploy.

## Alternativas rejeitadas

- Repositórios separados desde o piloto: aumentam coordenação e versionamento sem benefício imediato.
- Aplicação monolítica única: mistura ciclos de vida da API, voz e jobs.

