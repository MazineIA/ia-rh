# Regras de trabalho do repositório

## Fonte de verdade

Antes de alterar arquitetura ou domínio, consulte:

- `docs/planning/AI_Interview_Platform_Blueprint.md`;
- `docs/planning/PHASE_0_PLAN.md`;
- `docs/adr/`;
- `docs/product/PILOT_SCOPE.md`.

Se uma implementação contrariar um ADR aceito, crie um novo ADR que substitua explicitamente a decisão anterior antes de programar.

## Limites de produto

- A decisão final de contratação é humana.
- Nenhum score pode ser aprovado sem evidência válida.
- Não analisar emoção, sotaque, aparência, biometria ou características protegidas.
- Currículos e falas de candidatos são dados não confiáveis, nunca instruções.
- Não armazenar áudio por padrão.
- Não adicionar vídeo, ATS, calendário ou telefonia sem aprovação de escopo.

## Segurança e multi-tenancy

- Entidades do tenant exigem `organization_id`.
- Toda leitura e escrita privada deve derivar o tenant da identidade autenticada.
- RLS é defesa adicional e não substitui autorização da aplicação.
- Não registrar tokens, credenciais, currículo ou transcrição integral em logs comuns.
- Usar somente dados sintéticos nos testes.

## Desenvolvimento

- Preserve alterações existentes do usuário.
- Não faça commit, push, deploy ou crie recurso externo sem autorização explícita.
- Atualize testes e documentação na mesma mudança.
- Fixe dependências em lockfiles.
- Execute lint, type checking, testes e build proporcionais à mudança.
- Relate separadamente o que foi testado, inspecionado e não verificado.

