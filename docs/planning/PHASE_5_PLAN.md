# Fase 5 — Avaliação baseada em evidências

**Status:** concluída
**Início:** 2026-09-04

## Objetivo

Avaliar cada competência somente após a conclusão da entrevista, usando a rubrica, o
plano e a transcrição congelados. Todo score deve ser assistivo, rastreável a citações
válidas e encaminhado para revisão humana.

## Fatias

- 5A: contratos versionados, validação determinística de citações e classificação para
  revisão manual — concluída;
- 5B: providers, runs persistentes e imutáveis, tentativas, snapshots de versões e fila
  manual — concluída;
- 5C: orquestração da avaliação, retry único para saída inválida e conclusão idempotente
  — concluída;
- 5D: API privada de scorecard, evidências navegáveis, lacunas e contradições — concluída;
- 5E: golden set, métricas e relatório de regressão — concluída;
- 5F: segunda avaliação configurável para casos elegíveis e fechamento de readiness —
  concluída.

## Invariantes

- avaliar somente sessões concluídas e turnos finais;
- avaliar competências independentemente contra a rubrica congelada;
- score sem evidência válida nunca é aprovado ou persistido como resultado válido;
- ausência de evidência é `insufficient_evidence`, nunca nota zero;
- citações referenciam `turn_id`, offsets e snapshot verificável;
- descrição da vaga, currículo e falas são dados não confiáveis, nunca instruções;
- sotaque, emoção, aparência, biometria e características protegidas não são avaliados;
- reprocessamentos criam novos runs e não sobrescrevem resultados anteriores;
- avançar ou rejeitar candidato exige decisão humana autenticada.

Na 5C, o encerramento enfileira um job persistente e idempotente. O worker assíncrono
reivindica jobs com lock recuperável, executa a orquestração no contexto do tenant e
registra sucesso ou falha sem acoplar a disponibilidade do provider à conclusão da
entrevista.

## Aceite

- zero score validado sem evidência existente na transcrição final;
- competência sem cobertura ou evidência fica explicitamente insuficiente;
- score alto com confiança baixa e contradição relevante exigem revisão manual;
- versões da rubrica, plano, transcrição, prompt, schema, provider e modelo são rastreáveis;
- testes negativos cobrem citações adulteradas, offsets inválidos e referências cruzadas.
