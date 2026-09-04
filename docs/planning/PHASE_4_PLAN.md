# Fase 4 — Entrevista por voz

**Status:** concluída
**Início:** 2026-08-31  
**Limite atual:** providers fake e contratos locais; nenhuma credencial ou recurso externo.

## Fatias

- 4A: consentimento versionado, preflight declarado, sessão persistente e start idempotente — concluída;
- 4B: resume token opaco, heartbeat, desconexão, retomada e conclusão idempotente — concluída;
- 4C: máquina de estados determinística do entrevistador e contratos STT–LLM–TTS — concluída;
- 4D: turnos finais, controle de duplicidade, tempo e cobertura — concluída;
- 4E: UI pública responsiva para consentimento, preflight, entrevista e reconexão — concluída;
- 4F: provider LiveKit, dispatch explícito, tokens efêmeros e worker Cloud — concluída;
  autenticação, implantação e entrada do worker em sala sintética validadas em 2026-09-02;
- 4G: demonstração completa em staging/teste e relatório do experimento — concluída;
  conversa audível em português validada pelo usuário em 2026-09-02; desconexão e
  reconexão à mesma sala validadas com participante sintético; layout, consentimento,
  preflight e estado de desconexão foram executados visualmente em celular em
  2026-09-03. No staging HTTPS do Railway, o usuário confirmou no celular o tom do
  preflight, a conexão à sala LiveKit e a reprodução audível da saudação do agente em
  2026-09-03. Em 2026-09-04, o usuário confirmou a conversa completa, a retomada após
  desconexão e o encerramento ponta a ponta no ambiente publicado. O resultado e os
  limites da validação estão registrados em `PHASE_4_REPORT.md`.

## Regras de segurança

- somente plano aprovado pode iniciar sessão;
- convite válido e tentativa disponível são obrigatórios;
- consentimento registra versão do aviso, horário e contexto mínimo;
- start repetido retorna a mesma sessão ativa;
- tokens são opacos, armazenados somente por hash e nunca registrados em logs;
- sala e identidade não carregam PII;
- nenhum áudio é armazenado por padrão;
- fala do candidato é dado não confiável;
- nenhuma avaliação ou decisão de contratação pertence a esta fase.

## Aceite da fatia 4A

- configuração pública expõe aviso e requisitos mínimos sem dados privados;
- consentimento válido é obrigatório antes de iniciar;
- somente aplicação com plano aprovado inicia;
- start concorrente é idempotente;
- falha do provider não consome nem corrompe sessão confirmada;
- RLS e testes negativos impedem acesso entre organizações.
