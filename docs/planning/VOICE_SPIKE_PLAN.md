# Plano do experimento vertical de voz

**Status:** proposto  
**Tipo:** experimento descartável e limitado  
**Objetivo:** validar entrevista, transcrição e avaliação antes de investir na plataforma completa.

## 1. Hipóteses

1. Uma entrevista estruturada de 10 a 15 minutos pode soar natural o suficiente para ser concluída.
2. Cinco competências podem ser cobertas sem ultrapassar o limite de tempo.
3. A transcrição final permite associar evidências verificáveis a cada competência.
4. Um recrutador considera o scorecard útil mesmo mantendo responsabilidade integral pela decisão.
5. Latência e custo por sessão são compatíveis com um piloto comercial.

## 2. Dentro do experimento

- uma vaga sintética;
- uma rubrica fixa, aprovada manualmente;
- cinco competências no máximo;
- um plano de entrevista congelado;
- uma interface simples de entrada e saída de áudio;
- pipeline VAD/STT/LLM/TTS;
- perguntas obrigatórias e follow-ups limitados;
- transcrição final por turnos;
- avaliação posterior separada;
- evidência referenciada por `turn_id` e offsets;
- medição de latência, custo, conclusão e cobertura;
- dados exclusivamente sintéticos ou de participantes internos informados.

## 3. Fora do experimento

- autenticação de produção;
- multi-tenancy operacional;
- upload e parsing de currículo;
- dashboard definitivo;
- convites públicos reais;
- armazenamento permanente de áudio;
- ranking ou decisão de contratação;
- telefonia, vídeo, ATS ou calendário;
- infraestrutura de produção;
- abstrações completas para múltiplos provedores.

## 4. Cenários obrigatórios

- entrevista completa normal;
- silêncio prolongado;
- candidato interrompendo o agente;
- resposta longa;
- pedido de repetição ou reformulação;
- desconexão e retomada controlada;
- tentativa falada de prompt injection;
- resposta sem evidência suficiente;
- encerramento pelo limite máximo de tempo.

## 5. Métricas

| Métrica | Meta experimental |
|---|---:|
| Entrevistas internas concluídas sem falha bloqueante | ≥ 90% |
| Primeiro áudio do agente, p95 | ≤ 2,5 s |
| Competências com pergunta obrigatória coberta | 100% |
| Scores persistidos sem evidência válida | 0% |
| Evidências consideradas úteis pelo revisor | ≥ 80% |
| Custo atribuído por sessão | 100% |

As metas servem para comparação e não constituem SLO de produção.

## 6. Evidência e validação

Cada evidência deve armazenar:

- `turn_id`;
- `start_offset` e `end_offset` no texto normalizado;
- `quote_snapshot`;
- versão da transcrição;
- competência associada.

A citação deve ser validada deterministicamente contra o turno. Normalização de espaços e pontuação é permitida; paráfrase não é citação.

## 7. Timebox e saída

O experimento deve caber em uma entrega curta, definida antes da implementação. Ao final haverá uma decisão explícita:

- **prosseguir:** hipóteses mínimas confirmadas;
- **iterar:** problema identificado e novo teste limitado aprovado;
- **descartar:** qualidade, custo ou latência inviabilizam a abordagem.

Nenhum código do spike será promovido automaticamente. Componentes só serão aproveitados após revisão de segurança, testes, ownership de estado e aderência aos ADRs.

## 8. Dependências externas

A integração real exige contas sandbox e credenciais para LiveKit, STT, LLM e TTS. Sem elas, o aceite fica limitado a providers falsos e contratos locais. Nenhum recurso pago será criado sem autorização explícita.

