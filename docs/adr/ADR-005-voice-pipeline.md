# ADR-005 — LiveKit e pipeline STT–LLM–TTS

- **Status:** Accepted
- **Data:** 2026-08-28

## Contexto

O produto precisa de voz em tempo real, interrupção natural, reconexão, transcrição e controle do plano da entrevista. O resultado deve ser auditável e cada componente precisa ter custo e qualidade mensuráveis.

## Decisão

Usar LiveKit Cloud como transporte inicial e LiveKit Agents em Python para orquestração. A primeira integração seguirá:

```text
microfone
→ VAD/turn detection
→ STT
→ orquestrador determinístico
→ LLM
→ TTS
→ LiveKit
```

STT, LLM e TTS terão interfaces estreitas, mas apenas um provider real de cada será implementado no início. O estado necessário para retomada terá checkpoints persistentes; Redis nunca será a única fonte de verdade.

O LLM não controla sozinho tempo, cobertura, transições ou conclusão. O orquestrador aplica esses limites.

## Limite experimental

Antes da integração ao produto, o pipeline será validado pelo `VOICE_SPIKE_PLAN.md`. O spike não inclui autenticação de produção, dashboard definitivo, upload de currículo ou multi-tenancy operacional.

## Consequências

- A transcrição explícita melhora auditoria e avaliação posterior.
- Há mais componentes, latência e pontos de falha que em speech-to-speech.
- Interfaces permitem experimentos futuros sem prometer portabilidade perfeita.
- Credenciais e criação de recursos externos exigem autorização separada.

## Alternativas rejeitadas

- Speech-to-speech no MVP: menor controle e auditabilidade para a hipótese atual.
- WebRTC próprio: custo e risco de infraestrutura fora do diferencial do produto.
- Múltiplos provedores completos desde o começo: abstração prematura.

