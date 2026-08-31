# ADR-008 — Sessões de voz e integração LiveKit

- **Status:** Accepted
- **Data:** 2026-08-31

## Contexto

A Fase 4 precisa iniciar e retomar entrevistas de voz sem expor credenciais, perder o
estado de negócio ou permitir que o modelo controle tempo, cobertura e conclusão. A
integração real ainda não possui credenciais sandbox autorizadas.

## Decisão

O PostgreSQL será a fonte de verdade para sessão, consentimento, checkpoints e turnos
finais. LiveKit será transporte e execução do agente, nunca a única fonte de estado.

A API usará dispatch explícito para um agente nomeado e emitirá tokens de participante
com sala, identidade e TTL mínimos. Metadados de dispatch conterão somente identificadores
opacos; currículo, rubrica, plano completo e secrets não serão enviados como metadados.

O voice agent usará `AgentSession` com pipeline STT–LLM–TTS. Tempo, pergunta obrigatória,
follow-ups, cobertura, retomada e conclusão serão controlados por uma máquina de estados
determinística fora do LLM. Transcrições finais serão persistidas por turno; atualizações
em tempo real usarão text streams, sem depender da API de transcrição obsoleta.

Providers fake serão usados até existirem credenciais sandbox aprovadas. O provider fake
é proibido em produção. Nenhum áudio será armazenado por padrão.

## Consequências

- Start e resume podem ser testados localmente sem criar recursos externos.
- A integração real exigirá dependências fixadas e autorização separada para credenciais.
- Falhas do LiveKit não podem invalidar checkpoints já confirmados no banco.
- Token de sala, convite, resume token e falas integrais não podem aparecer em logs comuns.

## Referências consultadas

- LiveKit AgentSession: https://docs.livekit.io/agents/logic/sessions/
- LiveKit explicit dispatch: https://docs.livekit.io/agents/server/agent-dispatch/
- LiveKit text and transcriptions: https://docs.livekit.io/agents/multimodality/text/
- LiveKit voice AI quickstart: https://docs.livekit.io/agents/start/voice-ai/

