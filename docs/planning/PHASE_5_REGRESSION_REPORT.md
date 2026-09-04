# Relatório de regressão — Fase 5

**Golden set:** `evaluation-golden.v1`  
**Data:** 2026-09-04  
**Dados:** exclusivamente sintéticos

## Resultado

O golden set contém seis cenários: evidência forte, evidência mediana, tentativa falada
de prompt injection, citação adulterada, competência não coberta e score alto com baixa
confiança acompanhado de contradição.

| Métrica determinística | Resultado |
|---|---:|
| Casos classificados conforme referência | 6/6 (100%) |
| Citações literais válidas aceitas | 4/4 (100%) |
| Citações adulteradas bloqueadas | 1/1 (100%) |
| Casos ambíguos/insuficientes enviados à revisão | 2/2 (100%) |
| Scores aceitos sem evidência válida | 0 |
| Score ponderado emitido em caso de revisão manual | 0 |

## Casos enviados para revisão humana

- competência cuja pergunta obrigatória não foi coberta;
- score alto com confiança abaixo do limite e contradição explícita.

## Limitações

O provider atual é determinístico e restrito a desenvolvimento/testes. Portanto, este
relatório valida contratos, segurança das evidências, roteamento e ausência de regressão
nas regras; ele não mede qualidade de um modelo de produção. Concordância com avaliador
humano, falso positivo/negativo, latência e custo permanecem não mensurados até existir
provider real aprovado e uma amostra revisada por humanos. Nenhuma análise de grupos ou
características protegidas foi executada.

## Segunda avaliação

A segunda passagem pode ser habilitada por configuração para score alto com confiança
baixa. O resultado primário permanece imutável; saída bruta, saída validada, validação e
erro da segunda passagem são armazenados separadamente. O caso continua em revisão
humana mesmo quando a segunda passagem apresenta confiança maior.

## Readiness

**Decisão:** prosseguir para a Fase 6 no limite de dados sintéticos. O aceite técnico de
zero score validado sem evidência foi atendido. Provider real, concordância humana,
latência, custo e amostra do piloto permanecem bloqueadores para candidatos reais, não
para o desenvolvimento do dashboard e da revisão humana.
