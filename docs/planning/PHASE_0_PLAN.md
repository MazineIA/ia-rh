# Fase 0 — Planejamento e decisões arquiteturais

**Status:** concluída  
**Início:** 2026-08-28  
**Conclusão:** 2026-08-28  
**Objetivo:** transformar o blueprint em decisões verificáveis antes de criar código de produção.

## 1. Resultado esperado

Ao final da Fase 0, o projeto deve possuir:

- escopo explícito para o piloto;
- arquitetura multi-tenant documentada;
- decisões sobre RLS, chaves, índices e UUIDv7;
- limites e critérios de sucesso do experimento de voz;
- stack-base aprovada, com versões exatas fixadas apenas ao criar o repositório;
- backlog da fundação dividido em entregas pequenas;
- lista de decisões externas ainda abertas.

## 2. Estratégia de execução

O desenvolvimento seguirá duas trilhas coordenadas.

### Trilha A — prova vertical

Valida o maior risco do negócio: produzir uma entrevista natural e uma avaliação útil, rastreável e baseada em evidências.

```text
rubrica fixa
→ plano de entrevista
→ conversa por voz
→ transcrição por turnos
→ avaliação separada
→ revisão humana
```

Essa trilha é um experimento com prazo e critérios de descarte. Ela não define a arquitetura da aplicação de produção.

### Trilha B — fundação do produto

Valida o maior risco técnico: criar uma base que preserve isolamento, segurança e evolução para mais de uma empresa.

```text
monorepo
→ API e web mínimos
→ persistência
→ organizações e membros
→ autenticação e autorização
→ isolamento multi-tenant
→ CI e contratos
```

O piloto terá uma única organização cadastrada, embora o domínio seja multi-tenant desde o primeiro schema.

## 3. Decisões aprovadas

- Monorepo com frontend TypeScript e serviços Python.
- PostgreSQL com schema compartilhado e `organization_id` nas entidades do tenant.
- RLS como defesa adicional, sem substituir autorização da aplicação.
- Chaves e índices compostos com escopo da organização quando aplicável.
- UUIDv7 como identificador padrão das novas entidades.
- LiveKit Cloud e pipeline STT–LLM–TTS para a primeira integração real.
- Avaliação pós-entrevista separada do agente entrevistador.
- Decisão final sempre humana.
- Piloto single-tenant operacional sobre um núcleo multi-tenant.

## 4. Stack-base

| Área | Escolha inicial |
|---|---|
| Web | Next.js, React, TypeScript strict, Tailwind CSS, componentes acessíveis |
| API | FastAPI, Pydantic, SQLAlchemy async, Alembic |
| Banco | PostgreSQL |
| Voz | LiveKit Cloud e LiveKit Agents em Python |
| Arquivos | MinIO local e S3 compatível nos ambientes remotos |
| Contratos | OpenAPI e cliente TypeScript gerado |
| Qualidade Python | uv, Ruff, mypy e pytest |
| Qualidade web | pnpm, ESLint, formatter, Vitest e Playwright |
| CI | GitHub Actions |

Redis e um sistema de jobs serão introduzidos quando houver processamento assíncrono real. A Fase 1 não deve depender deles sem necessidade demonstrada.

## 5. Backlog da fundação

### Fase 1A — workspace reproduzível

- Inicializar Git após aprovação da Fase 0.
- Criar `AGENTS.md`, `README.md` e convenções do repositório.
- Criar os projetos mínimos de web e API.
- Fixar versões e gerar lockfiles.
- Configurar lint, type checking, testes e CI.

**Aceite:** uma máquina limpa consegue instalar, testar e construir os projetos seguindo o README.

### Fase 1B — persistência e domínio organizacional

- Configurar PostgreSQL e Alembic.
- Criar `organizations`, `users` e `organization_members`.
- Adicionar UUIDv7, timestamps UTC e constraints.
- Criar repositórios que exijam contexto de tenant.

**Aceite:** migrations funcionam do zero e duas organizações permanecem isoladas nos testes.

### Fase 1C — identidade, autorização e auditoria

**Status:** concluída em 2026-08-29

- Criar interface OIDC e identidade fake somente para desenvolvimento/testes.
- Implementar papéis Owner, Recruiter e Reviewer.
- Aplicar RLS nas tabelas do tenant.
- Registrar eventos mínimos de auditoria.
- Testar tentativas de acesso cruzado pela API e pelo banco.

**Aceite:** nenhum endpoint ou consulta permite acesso entre tenants e os testes negativos comprovam isso.

**Resultado:** interface OIDC e identidade fake limitada a desenvolvimento/testes,
papéis Owner/Recruiter/Reviewer, role PostgreSQL sem `BYPASSRLS`, RLS forçada com
tenant transacional, eventos mínimos de auditoria e testes negativos de ausência de
contexto, leitura, escrita e reutilização de conexão.

## 6. Bloqueadores para dados reais

- cliente e vaga do piloto;
- responsável por criar e aprovar a rubrica;
- base legal e textos aprovados de transparência;
- alternativa humana e requisitos de acessibilidade;
- política de armazenamento de áudio;
- retenção por categoria de dado;
- tentativas, expiração e retomada da entrevista;
- cloud, região e suboperadores permitidos;
- métrica principal de ROI;
- responsável por suporte durante o piloto.

Esses itens não impedem o esqueleto técnico nem testes sintéticos, mas impedem o processamento de candidatos reais.

## 7. Critério de conclusão da Fase 0

- ADRs essenciais aprovados.
- Escopo do piloto revisado.
- Voice spike limitado e mensurável.
- Bloqueadores classificados por responsável.
- Backlog da Fase 1 aprovado.
- Nenhuma credencial, recurso pago ou código de produção criado prematuramente.
