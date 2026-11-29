# Handoff

## Estado atual

- **Fase 1 concluída em 100%** na raiz oficial `E:\blueprint\Blue_Print_API`.
- **FASE2-BLOCO1 concluído**: resiliência de provedores, cooldown e diagnóstico `/health/providers` implementados e validados.
- **FASE2-BLOCO2 concluído**: cotas por janela, limites de tokens e avaliador padronizado implementados e validados.
- **FASE 3 — BLOCO 1 concluído**: contratos do pipeline, máquina de estados persistente e Gate 1 implementados e validados.
- **FASE 3 — BLOCO 2 concluído**: Gate 2 em escopo estrito, diffs dry-run e endpoint `/pipeline/run` implementados e validados.
- **FASE 4 — BLOCOS 1 e 2 implementados**: Gate 3 com análise estática segura e sandbox Docker opcional; Gate 4 com documentação verificável em dry-run e aprovação humana protegida.
- **FASE 5 — BLOCO 1 implementado**: pool configurável cloud/local, dashboard de telemetria e GUI web local com chat, pipeline, aprovação e monitoramento.
- Streaming SSE e tool calling compatíveis com o formato OpenAI/Cline; o reteste real anterior respondeu `200 OK`.
- O Bloco 8 remove registros expirados no startup, com retenção padrão de 30 dias e falha de limpeza sem derrubar a API.
- Telemetria operacional em SQLite registra apenas metadados; prompts e respostas não são persistidos.
- Este handoff registra a validação do checkpoint Git de fechamento da Fase 1.

## Concluído nesta raiz

- Checkpoint histórico anterior registrado no contexto: `9671b25` e `a0840db`.
- Blocos 1–3 tinham ambiente virtual Python 3.15.2, dependências e validação Ollama prévia.
- Bloco 4 criado nesta cópia: `/health` com autenticação Bearer.
- `GET /v1/models` lista os aliases declarados em `config/models.yaml`.
- `POST /v1/chat/completions` suporta resposta síncrona e streaming SSE via LiteLLM.
- `X-Data-Class` ausente/inválido é tratado como `private`; private só aceita provider `ollama` com URL HTTP(S) loopback válida.
- `rapido` e `raciocinio` revezam provedores cloud configurados quando as chaves existem; sem candidato elegível, retornam erro sem downgrade. Dados privados usam somente o alias `local` e provedores Ollama de loopback.
- O alias `local` contém `llama3.1:8b` e `qwen2.5-coder:7b`, ambos habilitados; cloud sem chave configurada é ignorado antes da chamada.
- Modelo desconhecido retorna 404 OpenAI-compatible com `model_not_found`.
- `stream=true` encaminha a chamada LiteLLM e retorna chunks SSE `chat.completion.chunk`, preservando tool calls e usage; `stream_options.include_usage` é encaminhado e o fluxo termina com `data: [DONE]`.
- Erros do provedor durante o streaming são sanitizados em evento SSE e seguidos por `[DONE]`.
- SQLite em `data/telemetry.sqlite3`, ignorado pelo Git, com timestamp, provider, model, alias, data class, tipo, latência, status, tentativas, código de erro e contagens de tokens quando disponíveis.
- Esquema allowlist não contém prompt/resposta e falha fechado diante de esquemas SQLite desconhecidos; se o registro inicial falhar, o provedor não é chamado.
- Logs de mensagens do LiteLLM desativados; os `print/traceback` que poderiam expor exceções foram removidos.
- ADRs registrados em `.context/DECISOES.md`; incerteza de compatibilidade Python registrada em `.context/DUVIDAS.md`.

## Alterações FASE0-BLOCO6A-CONTENT-LISTA

- `ChatMessage.content` mantém suporte a string e aceita lista não vazia no formato estrito `{"type":"text","text": string}`.
- Partes text são concatenadas na ordem antes da chamada LiteLLM.
- Partes não-texto, lista vazia, falta de `text`, `text` não-string ou propriedades extras são rejeitadas com HTTP 400 OpenAI-compatible; o conteúdo não é incluído na mensagem de erro.
- ADR-007 registrada em `.context/DECISOES.md`.
- No checkpoint FASE0-BLOCO6A, streaming e campos extras permaneciam fora do escopo; compatibilidade Cline foi aprovada pela ADR-008 e concluída.

## Validação

- Validação do checkpoint: `.venv\Scripts\python.exe -m pytest -q` — 44 passaram; `ruff check .` — sem erros; `pip check` — nenhum requisito quebrado.
- Ambiente em Python 3.15.2 x64; dependências de `requirements-dev.lock` instaladas.
- Cline enviou `POST /v1/chat/completions`, recebeu HTTP 400; o diagnóstico temporário identificou `reasoning_effort`, `stream_options`, `tool_choice` e `tools`. A instrumentação foi removida após capturar os nomes; valores, prompts e chaves não foram registrados.
- Reteste real do Cline realizado com sucesso em 2026-11-28 (`200 OK` confirmado no Uvicorn); `reasoning_effort` é omitido ao usar Ollama.
- Testes cobrem persistência dos campos permitidos, ausência de prompts/respostas, falha fechada do SQLite, bloqueio de provedor remoto para dados privados e gravação de erros/usage no streaming.

## FASE 2 — BLOCO 1

- Cada chamada permite até três tentativas por padrão. HTTP 429 usa `Retry-After` quando válido; timeout, falha de conexão e HTTP 5xx usam backoff exponencial com jitter.
- O estado de cada provedor é mantido em memória com falhas consecutivas, último código de erro sanitizado e expiração de cooldown. Os limites podem ser configurados por `PROVIDER_MAX_ATTEMPTS`, `PROVIDER_FAILURE_THRESHOLD`, `PROVIDER_COOLDOWN_SECONDS`, `PROVIDER_BACKOFF_BASE_SECONDS` e `PROVIDER_BACKOFF_MAX_SECONDS`.
- Fallback só considera provedores habilitados e elegíveis para a mesma classe de dados e tier mínimo; requests `private` continuam restritas a Ollama em loopback.
- `GET /health/providers` exige Bearer Token e retorna nome, tier, classes, estado e dados de cooldown, sem URL ou credenciais.
- Telemetria atualiza provider/model para o candidato efetivamente utilizado e registra a contagem real de tentativas, sem incluir conteúdo de mensagens.
- `pyproject.toml` define `pythonpath = ["."]` para o pytest.
- Validação final: `.venv\Scripts\python.exe -m pytest -q` — 51 passaram; `ruff check .` — aprovado; `pip check` — nenhum requisito quebrado.

## FASE 2 — BLOCO 2

- `ProviderConfig` aceita `rpm_limit`, `rpd_limit`, `max_tokens_per_request`, `last_validated` e `privacy_policy_approved`; na ausência de configuração, os tetos locais são 60 RPM, 1000 RPD e 4096 tokens por requisição, sem alegar que sejam cotas verificadas do fornecedor.
- `ProviderQuotaManager` reserva chamadas de forma atômica por provedor/modelo e janela UTC de minuto/dia; as janelas se reiniciam automaticamente. Retries também consomem reserva local. Um limite esgotado exclui o candidato apenas para a chamada atual.
- Candidatos de fallback continuam sujeitos a data class e tier mínimo. Se não houver quota compatível, a API retorna HTTP 429 com `BLOQUEADA_POR_COTA`; requisições acima do limite de tokens não são reduzidas silenciosamente.
- `/health/providers` expõe uso, limite e saldo RPM/RPD, máximo de tokens e metadados de validação/aprovação, sem URLs, credenciais ou payloads.
- `python -m app.evaluator <provider_key> --json` executa probes sintéticos de conectividade/autenticação, JSON estruturado e geração de código; não imprime respostas, nunca executa o código gerado e exige aprovação humana separada. Não faz carga artificial para descobrir cotas reais.
- Validação: `.venv\Scripts\python.exe -m pytest -q` — 60 passaram; `ruff check .` — aprovado; `pip check` — nenhum requisito quebrado; `python -m app.evaluator --help` confirmado sem chamada a provedor.

## FASE 3 — BLOCO 1

- `app/pipeline/contracts.py` define `TaskSpec`, `ProjectSpec`, `FunctionSpec`, `TransitionEvent`, `RunState` e diagnósticos tipados. Coleções mutáveis usam `Field(default_factory=...)`.
- `PipelineSupervisor` persiste estado estruturado em `.context/runs/<run_id>.json`, valida a máquina de estados, exige evidência em toda transição e contabiliza tentativas. Persistência usa identificadores e metadados seguros; não inclui objetivo, prompts ou respostas.
- Gate 1 usa o alias `raciocinio` por padrão, recebe tier mínimo da tarefa e valida o JSON contra `ProjectSpec`. Erros produzem diagnósticos estruturados sem copiar o conteúdo do modelo; retries respeitam `max_attempts`.
- Gate 1 pausa em `AGUARDANDO_APROVACAO_HUMANA` quando há `open_questions`; falha com `FALHA_REQUER_CORRECAO` após esgotar retries inválidos; resultados sem questões passam por validação e aprovação do Gate 1.
- Arquivos do resultado devem estar em `TaskSpec.allowed_files`. O roteamento preserva o tier mínimo mais estrito entre alias e tarefa e as classes permitidas; `private` continua exclusivo de Ollama loopback.
- `app/gateway.py` fornece a mesma preparação e invocação resiliente a `POST /v1/chat/completions` e ao Gate 1, reutilizando filtros de classe/tier, cooldown, cotas e retentativas.
- Validação: `.venv\Scripts\python.exe -m pytest -q` — 68 passaram; `ruff check .` — aprovado; `pip check` — nenhum requisito quebrado.
- Nota histórica da Fase 3: à época, `raciocinio` não tinha candidato configurado. O pool foi preenchido no Bloco 1 da Fase 5; a execução continua falhando fechada se não houver chave cloud configurada ou candidato elegível.

## FASE 3 — BLOCO 2

- `FileChangeProposal` e `CodeProposal` validam a saída do programador; `PipelineRunRequest` e `PipelineRunResponse` tipam o endpoint do pipeline.
- O Gate 2 só inicia a partir de uma especificação Gate 1 validada, reutiliza o serviço do Gateway e contabiliza tentativas dentro do limite compartilhado da tarefa.
- Cada caminho é normalizado em relação à raiz do workspace e verificado contra `TaskSpec.allowed_files`. Path traversal, caminhos fora do workspace/allowlist e alterações duplicadas são rejeitados antes de gerar qualquer diff.
- Ação `create` exige que o alvo não exista; `modify` exige arquivo existente. O Gate 2 usa `difflib.unified_diff`, registra o SHA-256 do diff como evidência, não grava arquivos, não executa código ou testes e deixa a execução em `AGUARDANDO_APROVACAO_HUMANA` para revisão.
- `POST /pipeline/run` exige o Bearer Token global do gateway e retorna `run_id`, estado, `ProjectSpec`, diffs e diagnósticos seguros. O histórico JSON registra apenas transições, códigos de evidência e metadados; prompts e conteúdo de código não são persistidos.
- Validação: `.venv\Scripts\python.exe -m pytest -q` — 74 passaram; `ruff check .` — aprovado; `pip check` — nenhum requisito quebrado.
- Nota histórica da Fase 3: à época, os aliases `raciocinio` e `rapido` estavam sem candidatos. O pool foi preenchido na Fase 5; tier mínimo e classe de dados continuam sendo respeitados sem downgrade automático.

## FASE 4 — BLOCO 1

- `SandboxConfig`, `CheckFinding` e `QAReport` são contratos Pydantic tipados; o endpoint aceita `sandbox_config` e devolve `qa_report`.
- `static_only` é o padrão. O Gate 3 valida Python com `ast.parse`, detecta `eval`, `exec`, `shell=True` e padrões de credenciais, e executa Ruff em arquivos temporários. Não importa nem executa código proposto no host e não inclui segredos no relatório.
- `docker_isolated` só executa quando explicitamente configurado. O sandbox usa staging temporário contendo apenas propostas, `--network none`, filesystem root read-only, tmpfs restrito, usuário `65534:65534`, remoção de capabilities, `no-new-privileges`, limites de CPU/memória/processos e timeout. Não monta `.env`, home ou socket Docker; Docker/daemon indisponível não provoca fallback no host.
- O runner executa pytest se disponível na imagem; sem pytest, usa `unittest` e falha caso não encontre testes executáveis. A imagem padrão `python:3.12-slim` não inclui pytest; use imagem pré-configurada para testes no formato pytest.
- A Supervisora executa Gate 3 após Gate 2. Falha QA vai para `FALHA_REQUER_CORRECAO` ou `REPROVADA` ao esgotar tentativas; sucesso aguarda revisão humana. O estado persistido contém somente hash do relatório e evidências seguras, nunca o código proposto.
- Validação: `.venv\Scripts\python.exe -m pytest -q` — 85 passaram; `.venv\Scripts\python.exe -m ruff check .` — aprovado; `.venv\Scripts\python.exe -m pip check` — nenhum requisito quebrado. Testes Docker usaram subprocess mockado; a disponibilidade real do daemon não foi verificada.
- A pasta `docs/` contém o PDF consolidado indicado pela ADR-001, mas não contém um “Apêndice Técnico v3.1” nem sua seção 9. A implementação seguiu as restrições de isolamento explícitas do pedido e as decisões locais disponíveis; confirmar essa fonte normativa antes de uso produtivo do modo Docker.

## FASE 4 — BLOCO 2

- Gate 4a/4b valida que o QA passou, ancora cada proposta em fontes verificáveis da execução e retorna diffs para documentação técnica e final sem gravar arquivos.
- A resposta de `POST /pipeline/run` inclui `qa_report`, propostas de documentação e `documentation_status: pending_human_approval`. O estado persistido guarda apenas hashes e evidências sanitizadas.
- `POST /pipeline/runs/{run_id}/approve` exige Bearer Token e aceita decisões somente quando a última transição indica revisão humana do Gate 4; aprova/reprova formalmente e rejeita estado incorreto ou repetição com HTTP 409.
- Identidade do reviewer e notas são hasheadas antes da persistência; conteúdo da proposta, prompts e código bruto não são gravados no histórico.
- Validação final: 91 testes passaram; `ruff check .` e `pip check` passaram; `git diff --check` e validação JSON do estado passaram.

## FASE 5 — BLOCO 1

- `config/models.yaml` define `raciocinio` (T1), `rapido` (T2) e `local` (T3). Gemini, Groq, Cerebras e OpenRouter usam `api_key_env`; se a variável estiver vazia, o candidato é ignorado. Ollama está habilitado para `llama3.1:8b` e `qwen2.5-coder:7b`.
- Cloud está configurado apenas para `public`; Ollama aceita `public`, `internal` e `private`. A configuração não promete gratuidade, disponibilidade ou limites de terceiros; verifique os termos atuais dos provedores.
- `GET /api/dashboard/status` exige Bearer Token e retorna saúde/cotas, os últimos 20 registros concluídos de telemetria sem prompts/respostas e resumos de runs pendentes ou concluídos. `/health/providers` não inclui URL nem credenciais.
- `GET /ui` e `/` são públicos apenas para carregar a interface autocontida; todas as chamadas de API da UI incluem o Bearer guardado em `sessionStorage`.
- Chat mostra o provedor/modelo efetivos via headers. A aba Pipeline apresenta diffs, QA, propostas Gate 4 e decisão humana; a aba Monitor atualiza provedores, cotas, cooldown e histórico periodicamente.
- Validação: 96 testes passaram; `ruff check .` e `pip check` passaram; `/ui` retornou HTTP 200 e foi testada no navegador; JSON/YAML válidos e `git diff --check` sem erros.

## FASE 5 — BLOCO 2

- `app/cli.py` fornece `providers`, `chat`, `pipeline` e `approve`, além de prompt interativo. Usa `httpx`, lê a chave do ambiente ou `.env` sem exibi-la, envia Bearer nas chamadas protegidas e identifica provedor/modelo efetivos nas respostas de chat.
- O pipeline do CLI mostra os Gates 1–4, diffs revisáveis, QA e propostas Gate 4. A aprovação pode ser interativa ou explícita; o CLI não materializa alterações nem executa código gerado.
- `scripts/iniciar_orquestradora.bat` delega ao PowerShell. O script prepara `.env`, substitui a chave placeholder com aleatoriedade criptográfica, inicia Uvicorn local somente se não houver listener na porta, aguarda health autenticado e abre a GUI; a chave é impressa apenas no console conforme solicitado.
- O PDF v3.2 está em `docs/Documento_Consolidado_Orquestradora_Multiagente_v3_2.pdf`; `docs/INDEX.md` identifica-o como oficial vigente. PDFs em `docs/` são permitidos pelo `.gitignore`; a cópia v3.1 duplicada em `docs/` foi preservada.
- README atualizado com instruções para navegador/GUI, CLI e launcher fora do VS Code.
- Validação final da Fase 5: 103 testes passaram; `ruff check .` e `pip check` passaram; parser PowerShell, `python -m app.cli --help`, JSON/YAML e `git diff --check` passaram.
- Launcher real não foi executado e nenhum provedor cloud foi chamado. CLI foi testado com transporte HTTP mockado.

## FASE 6 — CONCLUÍDA (ULTRON, memória, voz e HUD)

- Identidade padrão: **ULTRON — Multi-Agent Orchestrator**, subordinado explicitamente às políticas de privacidade, Gates de segurança e aprovação humana.
- `VOICE_TTS_ENGINE`, `VOICE_TTS_NAME` e `VOICE_STT_ENGINE` permitem Edge TTS gratuito/browser e SpeechRecognition/faster-whisper local opcional. Edge TTS só recebe dados `public`; para classes mais restritas a interface usa `speechSynthesis` local. Faster-whisper só carrega modelo já instalado (sem downloads).
- `POST /api/voice/speak` e `POST /api/voice/transcribe` exigem Bearer Token. TTS limita texto a 4.000 caracteres; uploads aceitam WAV/WEBM/MP3 até 10 MB e transcrição backend usa somente faster-whisper local. Áudio temporário é removido.
- `/ui` apresenta o HUD com estado animado, fala pt-BR, envio opcional ao terminar de falar, TTS com fallback, provedor/cotas, fatos aprovados e ações para aprovar/rejeitar.
- O canvas `#ultron-visualizer` desenha anéis, núcleo luminoso e barras radiais em paleta por estado. A entrada MP3 e o microfone autorizado são visualizados com Web Audio/FFT 128; `speechSynthesis` e repouso usam pulso sintético. Estados acessíveis e controles de falar/interromper estão presentes.
- `python -m app.cli ultron`/`assistant` mantém `session_id`, apresenta ferramenta/provedor e pede confirmação `[s/N]` antes de confirmar ações pendentes.
- Dependência de multipart está travada em `requirements-dev.lock`; motores de voz permanecem opcionais.
- GUI, CLI, iniciador Windows, memória SQLite/fatos aprovados e roteamento multi-provedor estão documentados no README e em `.context/activeContext.md`.
- Validação/commit do visualizador: pendentes.
- Não executar `git push` sem confirmação explícita.

## Próximo passo e pendências

- **FASE 6 concluída**; validar, criar o commit deste refinamento e aguardar confirmação explícita antes de publicar.

- FASE 5 — Blocos 1 e 2 foram consolidados no commit `389dedb` e enviados para `origin/main` após confirmação explícita.
- FASE 6 — BLOCO 6.0 (especificação arquitetural, ADRs e contratos) concluído em `docs/Adendo_Fase6_Assistente_Voz_v3_3.pdf`, com versão editável em `docs/ADENDO_FASE6_ASSISTENTE_VOZ_v3_3.md`.
- Bloco 1: `POST /api/assistant/chat`, consulta de sessão e confirmação/rejeição de ações são protegidos pelo Bearer Token global. Nenhum prompt, resposta ou argumento de ferramenta é gravado na telemetria.
- Para mensagens `private`, toda a sessão permanece local; sem Ollama elegível ou disponível, a chamada falha fechada sem fallback cloud. Dados `internal` também exigem alias/candidato elegível; não há downgrade de tier.
- `create_pipeline_task` só inicia `run_initial_pipeline` após confirmação; o Pipeline mantém seus gates e aprovações existentes.
- Validação do Bloco 1 concluída: 112 testes passaram, Ruff e `pip check` aprovados. Commit local `8a6c12a` criado; não executar `git push` sem confirmação explícita.
- O purge é executado no startup; não existe limpeza recorrente enquanto o processo está ativo nem rotação/compactação física do arquivo SQLite.
- O Bloco 9 foi testado com LiteLLM mockado; o reteste real do Cline de 2026-11-28 está registrado acima.
- Campos adicionais ainda não aprovados (`top_p`, `n`, `stop`, `presence_penalty`, `frequency_penalty`, `response_format`, `user`, `seed`) continuam rejeitados até decisão explícita.
- O Documento Consolidado v3.2 é a referência normativa vigente; o adendo v3.3 documenta o planejamento da Fase 6 sem substituir a v3.2.
- `docs/DOCUMENTO_PRINCIPAL.md` não existe nesta cópia; consultar `.context/DECISOES.md`, o Documento Consolidado v3.2 e o adendo da Fase 6.
- Suporte oficial do LiteLLM e demais dependências ao Python 3.15.2 não confirmado.

## Restrições

- Não ler/exibir `.env`.
- `C:\Users\anderson\Documents\Blue_Print_API` está fora do projeto e não foi acessada.
- Não executar push do checkpoint sem confirmação explícita do responsável.
