# IA-RH

Plataforma B2B de entrevistas estruturadas por voz com IA, avaliação baseada em evidências e decisão final humana.

## Estado atual

As fases **1A — workspace reproduzível**, **1B — persistência e domínio
organizacional** e **1C — identidade, autorização e auditoria** estão concluídas.
A documentação da Fase 0 está em `docs/`.

A **Fase 2 está concluída**. Vaga/rubrica, candidatos/aplicações, upload seguro,
extração/revisão assíncrona de perfis e convites opacos estão implementados.

A **Fase 3 está concluída**. Sugestões de rubrica e planos de entrevista versionados,
validados, aprovados e imutáveis estão implementados. Na Fase 4, os contratos locais,
o worker LiveKit Cloud e o dispatch real estão validados; a demonstração audível e a
conversa em português foram validados no sandbox. A reconexão real também foi
validada com participante sintético. O fluxo visual mobile foi validado até o estado
de desconexão; saída de áudio e conversa completa no celular serão validadas no
ambiente HTTPS na nuvem.

## Requisitos

- Node.js 24.x
- Corepack
- Python 3.14.x
- uv
- Git
- Docker Desktop

## Estrutura

```text
apps/web/          Next.js e TypeScript
services/api/      FastAPI e Python
services/          serviços futuros com limites próprios
packages/          contratos e especificações compartilhadas
docs/              planejamento, produto e ADRs
infra/             infraestrutura local e remota
tests/             testes entre componentes
```

## Instalação

Ative o gerenciador declarado no `package.json` e instale as dependências web:

```powershell
corepack enable
pnpm install --frozen-lockfile
```

Instale as dependências Python:

```powershell
Push-Location services/api
uv sync --locked
Pop-Location
```

## Desenvolvimento

```powershell
docker compose up -d postgres
pnpm dev:web
Push-Location services/api
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
Pop-Location
```

Em outro processo, execute o worker de extração de perfis:

```powershell
Push-Location services/api
uv run python -m app.workers.profile_extraction
Pop-Location
```

A web usa `http://localhost:3000`. A API usa `http://localhost:8000`; no
navegador, chamadas em `/api` são encaminhadas pela web para a API local. Para
outro destino interno, configure `API_INTERNAL_BASE_URL` ao iniciar a web.
Para testar a interface em outro dispositivo na rede durante o desenvolvimento,
informe os hosts separados por vírgula em `ALLOWED_DEV_ORIGINS`.

## Verificação

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
Push-Location services/api
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests
uv run pytest
Pop-Location
```

Os testes PostgreSQL exigem o serviço local ativo:

```powershell
$env:IA_RH_TEST_DATABASE_URL = "postgresql+psycopg://ia_rh:ia_rh_dev@localhost:5432/ia_rh_test"
Push-Location services/api
uv run pytest tests/integration
Pop-Location
```

Os valores do `compose.yaml` são exclusivos para desenvolvimento local.
Os testes de integração recusam qualquer banco cujo nome não termine em `_test`.

## Identidade e isolamento

- Rotas privadas derivam a organização da identidade autenticada.
- O provedor fake usa os cabeçalhos `x-fake-auth-subject` e
  `x-fake-organization-id` somente em desenvolvimento/testes.
- Fora desses ambientes, o provedor fake é recusado na inicialização.
- A role `ia_rh_app` opera com RLS e contexto de tenant transacional.
- A interface OIDC está definida; a integração com um IdP depende da escolha externa.

## Documentação essencial

- `docs/planning/PHASE_0_PLAN.md`
- `docs/planning/VOICE_SPIKE_PLAN.md`
- `docs/product/PILOT_SCOPE.md`
- `docs/adr/`
