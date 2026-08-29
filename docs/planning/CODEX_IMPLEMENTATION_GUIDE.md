# Guia de implementação da plataforma de entrevistas por IA com Codex

Este arquivo contém a estratégia para iniciar e conduzir o desenvolvimento com Codex sem pedir que todo o produto seja implementado de uma vez.

Use junto com `AI_Interview_Platform_Blueprint.md`.

---

## 1. Regras para trabalhar com Codex

1. Entregar uma fase por vez.
2. Antes de alterar código, inspecionar repositório, `AGENTS.md`, documentação e estado do Git.
3. Não sobrescrever mudanças existentes do usuário.
4. Não inventar versões de bibliotecas; consultar documentação oficial no início da implementação.
5. Produzir ADRs para decisões estruturais.
6. Manter contratos e schemas versionados.
7. Implementar testes e documentação na mesma fase da funcionalidade.
8. Não usar credenciais reais em código, testes ou logs.
9. Não implementar rejeição automática.
10. Não adicionar vídeo, emoção, biometria ou ATS fora do escopo aprovado.
11. Parar no fim de cada fase e apresentar evidências de verificação.
12. Usar dados sintéticos nos testes.

---

## 2. Prompt inicial para o Codex

Copie o prompt abaixo quando for iniciar um repositório novo.

```text
Quero iniciar o desenvolvimento de uma plataforma SaaS B2B multiempresa de entrevistas estruturadas por voz com IA.

Leia integralmente o arquivo AI_Interview_Platform_Blueprint.md antes de qualquer alteração. Ele é a fonte de verdade do produto, arquitetura, segurança e roadmap.

Objetivo do produto:
- Empresas criam vagas e rubricas por competência.
- Candidatos enviam currículo e recebem um link de entrevista.
- Um agente de voz entrevista o candidato usando perfil, vaga e plano estruturado.
- A entrevista é transcrita.
- Um processo separado gera scorecards com evidências da transcrição.
- A decisão final é sempre humana.

Stack-base:
- Next.js e TypeScript para o front-end.
- FastAPI, Pydantic e SQLAlchemy async para a API.
- PostgreSQL e Alembic.
- Redis.
- Celery para jobs.
- S3 compatível para arquivos.
- LiveKit Cloud e LiveKit Agents em Python para voz.
- OpenAPI como contrato entre front e API.
- Docker Compose para desenvolvimento.
- GitHub Actions para CI.

Restrições:
- Não implementar autenticação própria; preparar integração OIDC.
- Multi-tenancy por organization_id desde o banco.
- Não armazenar áudio por padrão.
- Não analisar emoção, sotaque, aparência ou características protegidas.
- Não criar aprovação/rejeição automática.
- Não expor prompts, rubricas completas ou credenciais no navegador.
- Não implementar toda a plataforma nesta etapa.

Sua tarefa inicial é executar somente a Fase 0 e preparar a Fase 1:

1. Inspecionar o workspace e informar se já existe repositório.
2. Propor o nome técnico do projeto e a estrutura do monorepo.
3. Registrar ADRs iniciais para:
   - monorepo;
   - FastAPI + Next.js;
   - PostgreSQL;
   - LiveKit;
   - pipeline STT-LLM-TTS;
   - avaliação separada do entrevistador;
   - decisão humana;
   - multi-tenancy;
   - OpenAPI.
4. Criar backlog técnico da Fase 1 com dependências e critérios de aceite.
5. Propor versões estáveis atuais somente após consultar documentação oficial.
6. Não criar código de produção ainda.

Ao concluir, apresente:
- decisões tomadas;
- dúvidas que ainda bloqueiam código;
- estrutura proposta;
- riscos;
- próximo prompt recomendado.
```

---

## 3. Prompt da Fase 1 — Fundação

Executar somente após aprovar os ADRs.

```text
Implemente a Fase 1 do AI_Interview_Platform_Blueprint.md.

Antes de editar:
- leia AGENTS.md e os ADRs;
- inspecione o Git e preserve alterações existentes;
- confirme as versões estáveis atuais nas documentações oficiais;
- apresente um plano curto e execute sem expandir o escopo.

Entregáveis:
1. Monorepo com:
   - apps/web;
   - services/api;
   - services/voice-agent;
   - services/worker;
   - packages/contracts;
   - packages/prompt-specs;
   - infra;
   - docs/adr;
   - tests.
2. Docker Compose com PostgreSQL, Redis e MinIO.
3. FastAPI com:
   - settings tipadas;
   - health, readiness e version endpoints;
   - SQLAlchemy async;
   - Alembic;
   - Problem Details;
   - request_id;
   - logging estruturado sem PII.
4. Next.js com:
   - TypeScript strict;
   - shell de painel;
   - tela pública placeholder;
   - cliente OpenAPI gerado.
5. Domínio inicial:
   - organizations;
   - users;
   - organization_members;
   - RBAC;
   - audit_events.
6. Interface OIDC desacoplada, com fake provider somente para desenvolvimento e testes.
7. CI com lint, type check, testes e build.
8. Testes que provem isolamento entre dois tenants.
9. README com setup reproduzível.

Critérios:
- nenhum segredo real;
- zero acesso cruzado entre tenants nos testes;
- migrations reproduzíveis;
- todos os comandos de qualidade aprovados;
- sem implementação de entrevista ou LLM nesta fase.

Ao final, execute a validação disponível, relate arquivos alterados, testes e decisões pendentes. Pare antes da Fase 2.
```

---

## 4. Prompt da Fase 2 — Vagas, candidatos e currículos

```text
Implemente somente a Fase 2 do AI_Interview_Platform_Blueprint.md.

Escopo:
- vacancies;
- rubric_versions;
- competencies;
- candidates;
- candidate_documents;
- candidate_profiles;
- applications;
- invitations.

Requisitos:
- organization_id e autorização em todas as operações do tenant;
- rubrica versionada e versão publicada imutável;
- upload por URL assinada;
- validação de extensão, MIME real, tamanho e hash;
- interface para antivírus, com fake em desenvolvimento;
- extração de PDF e DOCX;
- texto do currículo tratado como conteúdo não confiável;
- extração para CandidateProfile validado por Pydantic;
- job assíncrono com retry controlado;
- revisão manual do perfil;
- convite com token opaco armazenado somente como hash;
- OpenAPI e cliente TypeScript atualizados.

Testes obrigatórios:
- isolamento multi-tenant;
- arquivo inválido;
- perfil fora do schema;
- prompt injection dentro do currículo;
- idempotência de processamento;
- convite expirado e limite de tentativas.

Não implementar LiveKit, entrevista ou avaliação ainda. Pare ao terminar e apresente evidências dos testes.
```

---

## 5. Prompt da Fase 3 — Rubrica e plano da entrevista

```text
Implemente somente a Fase 3 do AI_Interview_Platform_Blueprint.md.

Crie:
- schemas InterviewPlan, PlannedQuestion e CompetencyCoverage;
- gerador de sugestão de rubrica;
- gerador do plano por aplicação;
- validador determinístico de cobertura;
- versionamento de prompts;
- aprovação do recrutador;
- snapshots imutáveis utilizados pela entrevista;
- fixtures e golden set inicial.

Regras:
- toda competência deve possuir pergunta e evidência esperada;
- perguntas personalizadas não podem substituir as obrigatórias;
- nenhum dado do currículo pode alterar instruções do sistema;
- limitar número de perguntas e follow-ups pelo orçamento de tempo;
- outputs de modelo devem ser estritamente validados;
- uma falha de schema pode ser reprocessada uma vez e depois ir para revisão manual.

Implemente providers por interface e use fake provider nos testes. Não conectar LiveKit ainda.
```

---

## 6. Prompt da Fase 4 — Entrevista por voz

```text
Implemente somente a Fase 4 do AI_Interview_Platform_Blueprint.md usando LiveKit Cloud e LiveKit Agents.

Antes de implementar, consulte a documentação oficial atual do LiveKit e registre decisões relevantes em ADR.

Entregáveis:
- configuração pública por invite_token;
- registro de consentimento;
- preflight de microfone/áudio;
- endpoint start idempotente;
- endpoint resume;
- emissão server-side de token LiveKit com TTL curto e sala específica;
- dispatch do voice agent;
- máquina de estados da sessão;
- máquina de estados do entrevistador;
- pipeline STT-LLM-TTS por interfaces;
- transcrição por turnos finais;
- controle determinístico de tempo e cobertura;
- heartbeat, desconexão e retomada;
- conclusão idempotente;
- eventos e métricas técnicas;
- candidate UI responsiva para desktop e celular.

Segurança:
- nenhum secret no navegador;
- token da sala nunca persistido em logs;
- convite e resume token protegidos;
- candidato só acessa sua sessão;
- currículo e falas são conteúdo não confiável;
- agente não acessa dados de outros candidatos.

Testes:
- provider fake;
- start repetido;
- token expirado;
- reconexão;
- timeout;
- agente não disponível;
- turnos duplicados;
- conclusão duplicada;
- interrupção do candidato;
- tentativa de prompt injection falada.

Não implementar scoring nesta fase. Pare após demonstrar uma entrevista completa em ambiente de staging/teste.
```

---

## 7. Prompt da Fase 5 — Avaliação

```text
Implemente somente a Fase 5 do AI_Interview_Platform_Blueprint.md.

Entregáveis:
- EvaluationResult, CompetencyResult e evidências;
- worker pós-entrevista;
- avaliação independente por competência;
- validação literal das citações contra os turnos;
- missing_evidence;
- confidence;
- contradições;
- score ponderado somente após validação;
- segunda avaliação quando configurada e necessária;
- fila de revisão manual;
- versionamento de avaliador, modelo, prompt e rubrica;
- golden set e relatório de regressão.

Regras absolutas:
- nenhum score sem turn_id e citação válida;
- nenhuma decisão final automática;
- não avaliar voz, sotaque, emoção ou características protegidas;
- outputs inválidos não podem ser persistidos como aprovados;
- toda avaliação deve ser reproduzível a partir de snapshots versionados.

Ao final, apresente métricas do golden set, limitações e casos enviados para revisão humana.
```

---

## 8. Prompt da Fase 6 — Dashboard e revisão humana

```text
Implemente somente a Fase 6 do AI_Interview_Platform_Blueprint.md.

Entregáveis:
- funil da vaga;
- filtros e paginação;
- detalhe da candidatura;
- player de transcrição por turnos;
- scorecard por competência;
- evidências navegáveis;
- alertas de baixa confiança e contradições;
- decisão humana com justificativa;
- histórico de alterações;
- exportação de relatório;
- métricas operacionais básicas.

O sistema deve deixar visualmente claro que:
- a avaliação é assistiva;
- o score não é decisão final;
- o recrutador é responsável pela decisão;
- qualquer override precisa ficar auditado.

Inclua testes E2E dos fluxos do recrutador e acessibilidade mínima.
```

---

## 9. Prompt da Fase 7 — Hardening

```text
Implemente a Fase 7 do AI_Interview_Platform_Blueprint.md sem adicionar novas features de produto.

Foco:
- OpenTelemetry;
- Sentry;
- métricas por sessão;
- custo por componente;
- rate limit e quotas;
- outbox e dead-letter queue;
- backup e restauração;
- política de retenção configurável;
- exclusão e solicitações do titular;
- load tests;
- threat model;
- testes de isolamento;
- scan de dependências e containers;
- runbooks;
- smoke tests de deploy;
- feature flags e rollback.

Valide os SLOs do blueprint e gere um relatório objetivo de readiness para o piloto.
```

---

## 10. Prompt da Fase 8 — Preparação do piloto

```text
Prepare a Fase 8 do AI_Interview_Platform_Blueprint.md para um piloto controlado.

Não altere arquitetura sem ADR.

Entregáveis:
- configuração do tenant do cliente;
- uma vaga e rubrica aprovadas;
- perfis sintéticos para ensaio;
- roteiro de homologação;
- checklist de transparência e retenção;
- dashboard de monitoramento;
- alertas operacionais;
- plano de suporte e rollback;
- planilha/relatório de ROI;
- definição de go/no-go;
- relatório de riscos residuais.

Antes de candidatos reais, execute ensaios completos com dados sintéticos e documente as evidências.
```

---

## 11. Prompt de revisão técnica periódica

```text
Faça uma revisão técnica do estado atual do projeto contra AI_Interview_Platform_Blueprint.md.

Não altere arquivos.

Avalie:
- desvios arquiteturais;
- segurança multi-tenant;
- exposição de PII e tokens;
- idempotência;
- versionamento de rubricas e prompts;
- qualidade dos testes;
- observabilidade;
- custos;
- aderência à decisão humana;
- dívida técnica;
- readiness para a próxima fase.

Classifique achados por criticidade, cite arquivos concretos e proponha uma ordem de correção.
```

---

## 12. Checklist antes de cada nova fase

- [ ] Fase anterior validada.
- [ ] Testes verdes.
- [ ] Migrações aplicáveis do zero.
- [ ] README atualizado.
- [ ] ADRs atualizados.
- [ ] Nenhum segredo ou token em Git/logs.
- [ ] Isolamento multi-tenant testado.
- [ ] OpenAPI atualizado.
- [ ] Dados sintéticos nos testes.
- [ ] Escopo da próxima fase aprovado.
- [ ] Rollback conhecido.

---

## 13. Ordem recomendada de uso

1. Entregar o blueprint ao Codex.
2. Executar o prompt inicial.
3. Revisar e aprovar ADRs.
4. Executar uma fase por conversa/branch.
5. Fazer revisão técnica entre fases.
6. Não iniciar o piloto antes do hardening e da homologação com dados sintéticos.

O desenvolvimento faseado reduz retrabalho, preserva decisões explícitas e impede que o agente gere uma aplicação grande, acoplada e difícil de validar em uma única execução.
