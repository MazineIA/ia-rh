# ADR-006 — Avaliação separada e decisão humana

- **Status:** Accepted
- **Data:** 2026-08-28

## Contexto

O agente entrevistador otimiza conversa, cobertura e tempo. Avaliar durante a conversa mistura responsabilidades, pode influenciar perguntas seguintes e dificulta reprodução e auditoria.

## Decisão

A avaliação ocorrerá somente após consolidar os turnos finais. Um processo separado avaliará cada competência contra a versão congelada da rubrica.

Todo resultado registrará:

- versão da rubrica;
- versão do plano;
- versão da transcrição;
- modelo, configuração, prompt e schema do avaliador;
- resultado original e tentativas de processamento;
- evidências por `turn_id`, offsets e citação validada;
- lacunas, contradições e confiança.

Resultado sem evidência válida não poderá ser aprovado. Ausência de evidência será representada como insuficiência, não como nota zero implícita. A decisão de avançar ou rejeitar será sempre registrada por um usuário humano.

## Reprodutibilidade

Reprodutibilidade significa preservar inputs, versões, configurações e outputs. Não significa garantir texto idêntico em nova execução de um modelo não determinístico. Reprocessamentos serão novos runs e não sobrescreverão o resultado original.

## Consequências

- Entrevista e avaliação podem evoluir independentemente.
- Resultados ficam rastreáveis e comparáveis no golden set.
- O processamento pós-entrevista adiciona tempo e custo.
- A interface deve comunicar que o score é assistivo.

## Alternativas rejeitadas

- Score durante a conversa: risco de viés adaptativo e auditoria mais difícil.
- Score sem citação: resultado opaco e incompatível com o princípio de evidência.
- Decisão automática: fora do posicionamento, do piloto e da governança aprovada.

