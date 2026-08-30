# Fase 2 — Vagas, candidatos e currículos

**Status:** concluída em 2026-08-30
**Início:** 2026-08-29

## Fatia 2A — vaga e rubrica fixa

**Status:** concluída

- cadastro manual de vaga;
- rubrica com uma a cinco competências e pesos totalizando 100;
- pergunta, evidências esperadas e âncoras 1/3/5 obrigatórias;
- versões sequenciais por vaga;
- snapshot e imutabilidade no banco após publicação;
- autorização para Owner e Recruiter;
- RLS, auditoria e testes negativos entre tenants.

## Próximas fatias

- 2B: candidatos e aplicações — **concluída em 2026-08-29**;
- 2C: documentos, validação e armazenamento por URL assinada — **concluída em 2026-08-29**;
- 2D: extração e revisão de perfil — **concluída em 2026-08-30**;
- 2E: convites opacos, expiração e tentativas — **concluída em 2026-08-30**.

LiveKit, entrevista e avaliação continuam fora da Fase 2.

## Fatia 2B — candidatos e aplicações

- cadastro manual com dados mínimos;
- aplicação vinculada a candidato, vaga e rubrica publicada;
- versão da rubrica fixada na criação;
- uma aplicação ativa por candidato e vaga;
- máquina de estados centralizada, sem saltos inválidos;
- `ADVANCED` e `REJECTED` reservados para decisão humana em etapa própria;
- RLS, integridade composta e auditoria.

## Fatia 2C — documentos e upload seguro

- URL de upload por interface de object storage;
- chave de objeto gerada exclusivamente no servidor e segregada por tenant/candidato;
- PDF e DOCX permitidos, com limite configurável de tamanho;
- extensão, MIME declarado e tipo real do conteúdo verificados;
- proteção básica contra ZIP criptografado ou excessivamente expandido;
- SHA-256 calculado após o upload;
- antivírus por interface, com fake restrito a desenvolvimento/testes;
- processamento idempotente, motivo de rejeição, RLS e auditoria;
- nenhum conteúdo integral do currículo gravado em logs comuns.

## Fatia 2D — extração e revisão de perfil

- extração determinística de texto de PDF e DOCX aceitos;
- currículo tratado exclusivamente como dado não confiável;
- perfil estruturado validado por schema Pydantic fechado;
- versões do perfil, schema e extrator preservadas;
- idioma explícito por perfil, inicialmente `pt-BR` ou `en-US`;
- confiança inicial conservadora e revisão manual auditada;
- idempotência da extração por documento, versão do extrator e idioma;
- RLS e autorização para Owner e Recruiter.
- job persistente com reivindicação concorrente segura e até três tentativas;
- consulta de estado, perfil resultante e código de erro sanitizado.

O fluxo HTTP, worker, retries, migrations, idempotência e isolamento PostgreSQL possuem
testes de integração.

## Fatia 2E — convites seguros

- token opaco com entropia criptográfica, retornado somente na emissão;
- persistência exclusiva do hash SHA-256 do token;
- expiração configurável de uma hora a 30 dias;
- limite configurável de uma a cinco tentativas de início;
- consulta pública não consome tentativa;
- rotação revoga convites ativos anteriores da aplicação;
- emissão transiciona a aplicação de `draft` para `invited`;
- configuração pública mínima, sem currículo, rubrica ou dados privados;
- RLS, autorização, auditoria e teste negativo entre tenants.

O consumo de tentativa está implementado no serviço e será conectado à rota de início
da entrevista na fase de voz. Rate limiting por IP será tratado no hardening, além do
limite persistente por convite.
