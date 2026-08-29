# ADR-002 — Multi-tenancy estrutural com piloto single-tenant

- **Status:** Accepted
- **Data:** 2026-08-28

## Contexto

O produto será B2B e armazenará currículos, transcrições e avaliações sensíveis. Implementar isolamento somente após o piloto exigiria migração de dados e revisão ampla de autorização.

## Decisão

Adotar uma aplicação e um banco PostgreSQL com schema compartilhado. Entidades pertencentes ao cliente terão `organization_id` obrigatório. O piloto operará com uma única organização, sem autosserviço multiempresa.

O contexto de tenant será derivado da identidade autenticada para rotas privadas. Identificadores enviados pelo cliente nunca serão suficientes para escolher livremente uma organização.

Papéis iniciais:

- Organization Owner;
- Recruiter;
- Reviewer.

Platform Admin, Service Account, cobrança por tenant, SSO empresarial e administração global completa ficam fora da fundação inicial.

## Integridade e consultas

- Repositórios de entidades do tenant exigirão `organization_id`.
- Foreign keys sensíveis incluirão o escopo da organização quando isso impedir referência cruzada.
- Unicidades de negócio serão compostas com `organization_id`.
- Índices de listagens por tenant começarão por `organization_id`.
- Testes negativos usarão pelo menos duas organizações.

## Consequências

- A fundação custa um pouco mais que uma demo single-tenant.
- O piloto continua simples operacionalmente.
- A promoção para novos clientes não exige remodelar todas as tabelas.
- A aplicação ainda precisa de autorização correta; possuir `organization_id` não garante isolamento sozinho.

## Alternativas rejeitadas

- Banco por organização: complexidade operacional desnecessária para o volume inicial.
- Single-tenant sem chave de organização: cria migração de alto risco após o piloto.

