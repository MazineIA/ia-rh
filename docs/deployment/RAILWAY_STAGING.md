# Staging sintético no Railway

Este ambiente existe apenas para validação técnica com dados sintéticos. Não cadastrar
candidatos reais enquanto OIDC, storage, antivírus, retenção, base legal e região não
forem aprovados para produção.

## Topologia

- `web`: Next.js público, HTTPS automático;
- `api`: FastAPI acessível pela rede privada do Railway;
- `Postgres`: banco do template oficial do Railway;
- agente de voz: implantação existente no LiveKit Cloud.

Use a região `US East (Virginia)` para `web`, `api` e `Postgres`, mantendo aplicação e
banco juntos. O Railway não oferece região brasileira na data desta decisão.

## Serviço Postgres

Crie um PostgreSQL no projeto e nomeie o serviço como `Postgres`. Antes do primeiro
uso, confirme que backups e descarte do ambiente seguem a política de dados sintéticos.

## Serviço API

Conecte o repositório e configure:

- root directory: `/services/api`;
- builder: Dockerfile;
- healthcheck: `/ready`;
- pre-deploy command: `/app/.venv/bin/alembic upgrade head`;
- porta fixa: `8000`;
- sem domínio público durante o staging, pois a web usa a rede privada.

Variáveis:

```text
PORT=8000
IA_RH_ENVIRONMENT=test
IA_RH_DATABASE_URL=${{Postgres.DATABASE_URL}}
IA_RH_AUTHENTICATION_PROVIDER=fake
IA_RH_STORAGE_PROVIDER=fake
IA_RH_ANTIVIRUS_PROVIDER=fake
IA_RH_RUBRIC_SUGGESTION_PROVIDER=fake
IA_RH_INTERVIEW_PLAN_PROVIDER=fake
IA_RH_INTERVIEW_SESSION_PROVIDER=livekit
IA_RH_LIVEKIT_URL=<secret>
IA_RH_LIVEKIT_API_KEY=<secret>
IA_RH_LIVEKIT_API_SECRET=<secret>
IA_RH_LIVEKIT_AGENT_NAME=ia-rh-interviewer
```

A API normaliza a referência `DATABASE_URL` fornecida pelo Railway para o dialeto
assíncrono `postgresql+psycopg://` usado pelo SQLAlchemy.

Nunca colocar os valores LiveKit no repositório, em logs ou em variáveis públicas da web.

## Serviço web

Conecte o mesmo repositório e configure:

- root directory: `/`;
- Dockerfile path: `/apps/web/Dockerfile`;
- healthcheck: `/`;
- domínio público gerado pelo Railway;
- porta fixa: `3000`.

Variáveis:

```text
PORT=3000
API_INTERNAL_BASE_URL=http://${{api.RAILWAY_PRIVATE_DOMAIN}}:8000
```

`API_INTERNAL_BASE_URL` precisa estar disponível durante o build da imagem porque as
rewrites do Next.js são compiladas no build. O Dockerfile a recebe como build argument.

## Ordem de implantação

1. Criar `Postgres`.
2. Criar `api`, configurar secrets e executar as migrações no pre-deploy.
3. Confirmar `/health` e `/ready` nos logs/healthcheck.
4. Criar `web`, apontando `API_INTERNAL_BASE_URL` para a API privada.
5. Gerar o domínio HTTPS da web.
6. No shell privado da API, executar `/app/.venv/bin/python -m app.staging_seed` e
   usar o `invitation_token` retornado somente para montar o link temporário de teste.
7. Executar consentimento, preflight, conversa, desconexão, retomada e conclusão no celular.
8. Registrar resultado e remover os dados/tokens sintéticos desnecessários.

## Critérios de aceite

- build reproduzível das duas imagens;
- migrações aplicadas antes de liberar a API;
- `/ready` confirma acesso ao PostgreSQL;
- navegador nunca recebe secrets LiveKit;
- microfone e saída de áudio funcionam em HTTPS no celular;
- agente entra somente na sala opaca despachada;
- nenhum áudio é armazenado;
- logs não contêm convite, resume token, credenciais ou transcrição integral.

## Validação executada em 2026-09-03

Resultado confirmado com dados exclusivamente sintéticos:

- `web`, `api` e `Postgres` online no Railway, com comunicação web–API pela rede privada;
- página pública carregada por HTTPS em celular;
- consentimento, permissão do microfone e tom do preflight executados no celular;
- criação de plano e convite sintéticos pelo comando `python -m app.staging_seed`;
- dispatch explícito para `ia-rh-interviewer` e entrada de candidato e agente na mesma
  sala opaca do LiveKit;
- saudação do agente reproduzida e ouvida pelo usuário no celular;
- nenhum áudio configurado para armazenamento.

Correções necessárias durante a implantação:

- normalização de `postgresql://` do Railway para `postgresql+psycopg://`;
- `IA_RH_INTERVIEW_PLAN_PROVIDER=fake` somente no ambiente sintético;
- `IA_RH_INTERVIEW_SESSION_PROVIDER=livekit` para impedir URLs fictícias na sessão;
- desbloqueio do áudio do iOS antes de solicitar o microfone;
- anexação da faixa remota LiveKit a um elemento de áudio no navegador;
- espera explícita pelo playout da saudação antes de concluir a inicialização do agente.

Em 2026-09-04, o usuário confirmou no ambiente publicado a resposta do candidato, a
pergunta seguinte, a desconexão, a retomada e o encerramento completo. Convites exibidos
durante a validação devem ser tratados como comprometidos e descartados após o teste.
