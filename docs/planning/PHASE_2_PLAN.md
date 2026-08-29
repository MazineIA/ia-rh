# Fase 2 — Vagas, candidatos e currículos

**Status:** em andamento  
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
- 2D: extração e revisão de perfil;
- 2E: convites opacos, expiração e tentativas.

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
