# Relatório de conclusão da Fase 4 — Entrevista por voz

**Resultado:** aprovado para encerrar a Fase 4  
**Ambiente:** staging HTTPS no Railway, com dados sintéticos  
**Validação final:** 2026-09-04

## Resultado observado

O fluxo público de entrevista por voz foi concluído em celular no ambiente publicado.
O usuário confirmou:

- consentimento, permissão de microfone e preflight de áudio;
- entrada do candidato e do agente na mesma sala opaca do LiveKit;
- saudação audível e conversa em português;
- resposta do candidato seguida pela próxima pergunta do agente;
- desconexão e retomada da entrevista;
- encerramento completo do fluxo.

Durante a implantação foram corrigidos o desbloqueio de áudio no iOS, a reprodução da
faixa remota e a espera pelo playout da saudação. O agente permaneceu limitado à sala
despachada e nenhum armazenamento de áudio foi configurado.

## Decisão

**Prosseguir para a Fase 5 — Avaliação.** O critério de aceite da Fase 4 — entrevista
completa em celular com reconexão testada — foi atendido. A decisão final de contratação
continua exclusivamente humana, e avaliação ou scoring não fazem parte desta fase.

## Limites e riscos residuais

- a validação foi manual, com dados sintéticos, e não representa carga de produção;
- latência p95, custo por sessão e taxa de conclusão exigem amostra maior e instrumentação;
- desktop não foi revalidado no ambiente publicado nesta rodada;
- autenticação, retenção, região de dados e demais controles de produção continuam fora
  do escopo deste staging;
- os demais cenários do experimento amplo descritos em `VOICE_SPIKE_PLAN.md` não são
  considerados validados por esta execução quando não há evidência registrada.

## Evidência documental

- roteiro e topologia: `docs/deployment/RAILWAY_STAGING.md`;
- estado das fatias: `docs/planning/PHASE_4_PLAN.md`;
- decisões arquiteturais: `docs/adr/ADR-005-voice-pipeline.md` e
  `docs/adr/ADR-008-sessoes-de-voz-livekit.md`.
