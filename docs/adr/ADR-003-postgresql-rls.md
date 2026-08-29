# ADR-003 — Row-Level Security como defesa adicional

- **Status:** Accepted
- **Data:** 2026-08-28

## Contexto

Falhas de filtro em aplicações multi-tenant podem expor dados sensíveis. PostgreSQL oferece Row-Level Security (RLS), mas políticas mal configuradas ou conexões privilegiadas também podem criar falsa sensação de segurança.

## Decisão

Usar RLS nas tabelas sensíveis do tenant como defesa em profundidade. A API continuará responsável por autenticação e autorização.

Cada transação autenticada definirá um contexto de organização no banco. As políticas permitirão acesso apenas às linhas com o mesmo `organization_id`. A role normal da aplicação não será proprietária das tabelas, não terá `BYPASSRLS` e operará com RLS forçado quando aplicável.

Jobs globais e migrations usarão roles separadas, com privilégios explícitos e auditados. Pooling de conexões deverá usar contexto transacional e limpar o estado ao devolver a conexão.

## Verificação obrigatória

- tentativa de leitura cruzada;
- tentativa de escrita cruzada;
- ausência de contexto de tenant;
- troca de conexão no pool;
- jobs com escopo explícito;
- acesso por foreign key entre organizações;
- comportamento da role proprietária e da role da aplicação.

## Consequências

- Reduz o impacto de consultas que esqueçam filtros.
- Aumenta complexidade em migrations, testes, jobs e debugging.
- Não protege conexões privilegiadas por si só.
- Exige documentação operacional para jobs e suporte.

## Alternativas rejeitadas

- Somente filtros na ORM: uma falha isolada pode provocar vazamento.
- Somente RLS: autorização de ações e papéis continua sendo responsabilidade do domínio.

