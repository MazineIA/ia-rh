# ADR-004 — UUIDv7 como identificador padrão

- **Status:** Accepted
- **Data:** 2026-08-28

## Contexto

As entidades precisam de identificadores não sequenciais, geráveis fora do banco e adequados a índices. UUID aleatório puro causa mais dispersão em índices; IDs incrementais expõem volume e dificultam geração distribuída.

## Decisão

Usar UUIDv7 para novas chaves primárias. A geração ocorrerá preferencialmente no banco quando a versão implantada oferecer suporte adequado; caso contrário, usaremos uma biblioteca pequena e testada na aplicação.

UUIDv7 não será tratado como prova criptográfica, controle de acesso nem ordenação absoluta entre sistemas. `created_at` continuará obrigatório em UTC.

## Chaves compostas

A chave primária poderá permanecer apenas `id`, mas relações sensíveis deverão permitir constraints como:

```text
UNIQUE (organization_id, id)
FOREIGN KEY (organization_id, parent_id)
  REFERENCES parent (organization_id, id)
```

Isso impede associações cruzadas mesmo quando IDs individuais são válidos.

## Consequências

- Melhor localidade temporal nos índices que UUIDv4.
- Identificadores podem ser criados antes do insert.
- O timestamp aproximado fica embutido no ID; isso não deve ser usado como dado de negócio.
- A implementação exata depende da versão final do PostgreSQL e das bibliotecas fixadas.

## Alternativas rejeitadas

- Inteiros sequenciais: exposição de cardinalidade e pior geração distribuída.
- UUIDv4: válido, mas com menor localidade para o padrão de inserção esperado.

