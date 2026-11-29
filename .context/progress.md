# Progress

## Concluído

- Ambiente do repositório preparado.
- Ambiente virtual criado.
- Lockfile mínimo criado.
- Ollama verificado.
- Commit inicial criado.
- Estrutura ajustada para usar diretamente a raiz do repositório.
- Serviço Ollama confirmou disponibilidade pela API local.
- Modelo `llama3.1:8b` concluiu uma geração local controlada.

## Fases anteriores e validações

- 2026-11-21 — FASE0-BLOCO6A-CONTENT-LISTA: `content` string ou lista de partes text implementado. Testes: 28 passaram; Ruff passou; `pip check` sem dependências quebradas. Reteste do Cline pendente.
- 2026-11-27 — Python 3.15.2 x64 instalado, `.venv` recriado e dependências do lock instaladas. Modelo `llama3.1:8b` instalado e smoke test direto da API respondeu HTTP 200 (`GATEWAY_OK`).
- 2026-11-28 — **Reteste real do Cline concluído com sucesso**: O gateway recebeu requisições reais do Cline e respondeu com `200 OK`. Ajustado o tratamento do `reasoning_effort` para ser omitido quando o provedor for o Ollama (`llama3.1:8b`). Testes (29) e linter Ruff aprovados.
- 2026-11-28 — **FASE1-BLOCO7 concluído**: SQLite local com esquema allowlist e sem conteúdo; armazenamento falho bloqueia a chamada ao provedor; acesso private limitado a Ollama HTTP(S) loopback. Validação: pytest (39), Ruff e pip check aprovados.
- 2026-11-29 — **FASE1-BLOCO8 concluído**: retenção configurável com padrão de 30 dias e limpeza do SQLite em tarefa de fundo durante a inicialização; erros de limpeza geram aviso sem impedir a API. Testes (41), Ruff, pip check e smoke test `/health` aprovados.
- 2026-11-29 — **FASE1-BLOCO9 concluído; FASE 1 100% concluída**: cobertura de tool calls retornados em formato OpenAI, SSE com telemetria de metadados e argumentos de tools não persistidos, autenticação/tier bloqueando chamadas prematuras e falha do Ollama privado sem fallback remoto. Validação: pytest (44), Ruff e pip check aprovados; checkpoint Git preparado.

## FASE 2

- 2026-11-29 — **FASE2-BLOCO1 concluído**: tentativas limitadas (padrão 3), Retry-After para HTTP 429, backoff exponencial com jitter para erros transitórios, cooldown em memória e fallback restrito aos candidatos que atendem classe de dados e tier mínimo. Adicionado `GET /health/providers` protegido, sem URLs ou credenciais, e configuração `pythonpath = ["."]` do pytest. Validação final: 51 testes passaram; Ruff passou; `pip check` sem dependências quebradas.
- 2026-11-29 — **FASE2-BLOCO2 concluído**: cotas RPM/RPD contadas por provedor/modelo em janelas UTC, reserva atômica por tentativa, limites máximos de tokens por requisição e fallback apenas entre candidatos elegíveis. `/health/providers` expõe uso, limite, saldo, última validação e aprovação de política sem segredos. Criado avaliador CLI de conectividade/autenticação, contrato JSON e geração sintética de código sem execução e sem aprovação automática. Validação: 60 testes passaram; Ruff passou; `pip check` sem dependências quebradas; `python -m app.evaluator --help` confirmado.
