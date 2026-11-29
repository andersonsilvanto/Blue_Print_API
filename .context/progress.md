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

## FASE 3 — BLOCO 1

- Implementados contratos Pydantic v2 para `TaskSpec`, `ProjectSpec`, `FunctionSpec`, `TransitionEvent`, `RunState` e diagnósticos de validação, com coleções mutáveis usando `Field(default_factory=...)`.
- Implementada `PipelineSupervisor` com transições permitidas, evidência obrigatória, contagem persistente de tentativas e gravação atômica em `.context/runs/<run_id>.json`. O estado contém somente identificadores e metadados; objetivo, prompt e resposta do modelo não são persistidos.
- Implementado Gate 1 com validação estruturada de `ProjectSpec`, diagnóstico sem conteúdo da resposta, retry limitado por `TaskSpec.max_attempts`, pausa para aprovação humana quando há `open_questions` e bloqueio de caminhos fora de `allowed_files`.
- Extraída a seleção e invocação comum do Gateway para `app/gateway.py`; o endpoint de chat e Gate 1 compartilham a seleção de provedores elegíveis, política de tier/classe, cooldown, cotas e retentativas. O tier solicitado pela tarefa não pode reduzir o mínimo do alias.
- Dados `private` continuam restritos a Ollama loopback e falham sem invocar adaptadores remotos.
- Validação final: 68 testes passaram; `ruff check .` passou; `pip check` sem dependências quebradas.

## FASE 3 — BLOCO 2

- Implementados `FileChangeProposal`, `CodeProposal`, `PipelineRunRequest` e `PipelineRunResponse` em Pydantic v2, com defaults de coleções via `Field(default_factory=...)`.
- Implementado Gate 2 com roteamento resiliente compartilhado com o Gateway e seleção sujeita a tier mínimo, classe de dados, cooldown e cotas.
- O Gate 2 normaliza caminhos e rejeita path traversal, caminhos fora do workspace/allowlist, alterações duplicadas e ações incompatíveis com o estado do arquivo. Propostas fora do escopo são rejeitadas pela Supervisora sem escrita em disco.
- O fluxo Gate 1 → Gate 2 persiste transições e tentativas sem gravar prompt, resposta ou código bruto. O Gate 2 produz diffs unificados em dry-run e registra o SHA-256 do diff como evidência; não cria/sobrescreve arquivos nem executa código ou testes. A execução aguarda revisão humana.
- Adicionado `POST /pipeline/run`, protegido pelo Bearer Token do gateway, e documentado o contrato e as regras de dry-run no README.
- Validação final: 74 testes passaram; `ruff check .` passou; `pip check` sem dependências quebradas.
- Próximo passo: FASE 3 — BLOCO 3 (Gate 3 — QA e segurança), com execução em isolamento e evidências verificáveis.

## FASE 4 — BLOCO 1

- Adicionados `SandboxConfig`, `CheckFinding` e `QAReport` com coleções independentes via `Field(default_factory=...)`; `PipelineRunRequest` aceita configuração do sandbox e a resposta inclui o relatório de QA.
- Implementado Gate 3 em `static_only` por padrão: valida sintaxe Python com `ast.parse`, detecta `eval`, `exec`, `shell=True` e padrões de credenciais sem incluir o conteúdo detectado nos achados; executa Ruff em arquivos temporários sem importar nem executar código proposto.
- Implementado modo explícito `docker_isolated`: staging temporário apenas com arquivos propostos, sem montagem do projeto, `.env`, home ou socket Docker; rede desabilitada, raiz somente leitura, tmpfs restrito, usuário não privilegiado, limites de CPU/memória/processos e timeout. Falta do Docker/daemon e configuração insegura falham fechadas, sem execução no host.
- O pipeline agora executa Gate 3 depois de Gate 2. Falhas de QA levam a `FALHA_REQUER_CORRECAO` ou `REPROVADA` quando as tentativas se esgotam; sucesso aguarda aprovação humana. O `RunState` registra somente hash do relatório e evidências sanitizadas, nunca código proposto.
- README atualizado com os modos de execução, limites e comportamento de falha fechada.
- Validação final: 85 testes passaram; `ruff check .` passou; `pip check` sem dependências quebradas. A disponibilidade real do daemon Docker não foi testada; comando e falhas foram cobertos com mocks.
- Limitação documental: a cópia disponível do PDF consolidado não contém um “Apêndice Técnico v3.1”, em particular a seção 9. A implementação seguiu as restrições de sandbox especificadas no pedido e as decisões locais disponíveis.

## FASE 4 — BLOCO 2

- Implementados `DocumentationProposal` e `ApprovalDecision`; a resposta de `POST /pipeline/run` agora inclui relatório QA, propostas `technical_4a`/`final_4b`, diffs e status de aprovação.
- Gate 4 bloqueia antes de gerar documentação quando `QAReport.passed` é falso. As fontes são verificadas contra os contratos Gate 1, Gate 2, Gate 3 e caminhos de alteração permitidos.
- As propostas técnicas e finais são dry-run: retornam diff revisável, não gravam documentos e não armazenam conteúdo bruto no estado persistido. O estado guarda hashes da proposta e evidências sanitizadas.
- Adicionado `POST /pipeline/runs/{run_id}/approve`, protegido por Bearer Token, com transições formais para `APROVADA`/`REPROVADA`. Apenas execuções aguardando revisão do Gate 4 aceitam decisão; estado incorreto ou decisão duplicada retorna HTTP 409. Reviewer e notas não são persistidos em texto claro.
- `README.md` atualizado com o fluxo Gate 1 → Gate 2 → Gate 3 → Gate 4 e o endpoint de aprovação.
- Validação final: 91 testes passaram; `ruff check .` passou; `pip check` sem dependências quebradas; `git diff --check` e validação JSON do estado passaram.

## FASE 5 — BLOCO 1

- Configurados os aliases `raciocinio` (T1), `rapido` (T2) e `local` (T3), com Gemini, Groq, Cerebras e OpenRouter via variáveis de ambiente e dois modelos Ollama habilitados.
- `ProviderConfig.api_key_env` indica a variável de credencial exigida sem persistir seu valor. Candidatos cloud sem chave preenchida são removidos antes do Gateway; tier e classe continuam sendo verificados. O pool cloud está configurado apenas para `public`; Ollama suporta `public`, `internal` e `private`.
- Adicionado `GET /api/dashboard/status` autenticado, consolidando saúde e cotas, as últimas 20 execuções concluídas da telemetria (somente campos operacionais) e resumos de runs do pipeline aguardando decisão ou concluídos.
- Adicionada UI HTML/CSS/JavaScript Vanilla autocontida em `app/ui/index.html`, servida publicamente em `GET /ui`; `/` redireciona à interface. O token fica em `sessionStorage` e é enviado como Bearer a todos os endpoints protegidos.
- A UI oferece chat multi-alias com provedor/modelo retornados nos headers da resposta, execução/revisão dos Gates 1–4, aprovação/reprovação humana e monitoramento periódico de providers, cotas, cooldown e histórico.
- README atualizado com pool, variáveis, limites de privacidade, painel e endpoints. Validação: 96 testes passaram; `ruff check .` e `pip check` passaram; `/ui` retornou HTTP 200 no navegador; JSON/YAML válidos e `git diff --check` sem erros.

## FASE 5 — BLOCO 2

- Criado `app/cli.py` com subcomandos `providers`, `chat`, `pipeline` e `approve`, além de modo interativo contínuo. O cliente usa `httpx`, obtém `GATEWAY_API_KEY` do ambiente ou `.env`, envia Bearer em todas as chamadas e mostra o provedor/modelo que respondeu ao chat.
- `pipeline` envia uma `TaskSpec` tipada, exibe o resumo dos quatro Gates e diffs revisáveis; `approve` registra decisão humana após confirmação interativa ou parâmetro explícito. O CLI não aplica diffs nem executa código proposto.
- Criados os launchers Windows `scripts/iniciar_orquestradora.bat` e `.ps1`. O PowerShell prepara `.env` sem imprimir chaves em logs, gera uma chave criptograficamente segura quando ausente ou `change-me`, inicia Uvicorn somente se a porta 8000 estiver livre, aguarda `/health` autenticado e abre `/ui`.
- Movido o documento v3.2 para `docs/Documento_Consolidado_Orquestradora_Multiagente_v3_2.pdf`; `.gitignore` mantém PDFs na raiz ignorados e permite PDFs em `docs/`. `docs/INDEX.md` aponta a v3.2 como vigente. Não foram removidas duplicatas históricas da pasta `docs/`; não há PDF na raiz do repositório.
- README documenta a GUI, o terminal, o launcher Windows e o documento vigente.
- Validação final da Fase 5 (Blocos 1 e 2): `.venv\Scripts\python.exe -m pytest -q` — 103 passaram; `ruff check .` — aprovado; `pip check` — nenhum requisito quebrado; parser PowerShell, ajuda do CLI, JSON/YAML e `git diff --check` aprovados.
- Sem chamada a provedor cloud, execução do launcher real ou `git push`. O launcher foi verificado por parser e testes estáticos; o fluxo HTTP do CLI foi testado com transporte mockado.

## FASE 6 — BLOCO 1

- Implementados contratos Pydantic para mensagens, fatos, ações pendentes, requests/responses do assistente, resultados de ferramentas e confirmação humana.
- `AssistantMemoryStore` persiste sessões e ações pendentes em `data/assistant_memory.sqlite3`, com janela padrão de 12 mensagens, retenção padrão de 30 dias, purga na leitura/escrita e redaction de padrões comuns de credenciais. O arquivo SQLite é ignorado pelo Git.
- `ApprovedFactsStore` mantém fatos aprovados em `.context/memory/facts.json`, remove padrões comuns de segredo/token e grava atomicamente; o diretório inteiro é ignorado pelo Git.
- O roteamento reutiliza Gateway, tier, cotas, cooldown e classe de dados. Qualquer mensagem `private` mantém toda a sessão no alias local; falha/ausência do Ollama não degrada para cloud. Fatos privados são filtrados fora de contexto público.
- Ferramentas de leitura são limitadas a data/hora local, status/cotas sanitizados e contexto allowlisted. Gravação de fatos e criação de tarefa geram ações pendentes; a confirmação Bearer-protegida é obrigatória e rejeições não têm efeitos.
- Adicionados `POST /api/assistant/chat`, `GET /api/assistant/sessions/{session_id}` e `POST /api/assistant/actions/{action_id}/confirm`; criação de tarefa inicia Pipeline somente após aprovação explícita e preserva os gates existentes.
- Configurados aliases `assistente` e `jarvis` (tier mínimo T3, candidatos locais primeiro e cloud apenas quando classe/tier/credenciais permitem), além de `ASSISTANT_MEMORY_WINDOW_MESSAGES` e `ASSISTANT_MEMORY_RETENTION_DAYS`.
- Validação final: `.venv\Scripts\python.exe -m pytest -q` — 112 passaram; `ruff check .` — aprovado; `pip check` — nenhum requisito quebrado; `estado.json` válido e `git diff --check` sem erros. Commit local `8a6c12a` criado; não realizar `git push` sem confirmação do responsável.

## FASE 6 — BLOCO 2

- Persona e identidade visual/técnica atualizadas para **ULTRON — Multi-Agent Orchestrator**, subordinado explicitamente às políticas de privacidade, Gates de segurança e aprovação humana.
- Voz configurável por `VOICE_TTS_ENGINE`, `VOICE_TTS_NAME` e `VOICE_STT_ENGINE`. Edge TTS é opcional e recebe somente conteúdo `public`; conteúdo `internal`/`private` usa fallback local via `speechSynthesis`. Faster-whisper é opcional, CPU/local-files-only, e não baixa modelos.
- Criados endpoints Bearer-protegidos `/api/voice/speak` (MP3 em streaming, máximo 4.000 caracteres) e `/api/voice/transcribe` (WAV/WEBM/MP3, máximo 10 MB). Arquivos temporários são removidos em sucesso e erro.
- Interface `/ui` agora tem HUD ULTRON, animação de estado, push-to-talk/modo contínuo com reconhecimento pt-BR, envio automático opcional, TTS com fallback do navegador, estado de provedor/cotas, fatos e cartões de confirmação/rejeição.
- CLI adiciona `ultron`/`assistant` com continuidade de sessão, ferramentas acionadas e confirmação interativa `[s/N]` para ações pendentes.
- `python-multipart` incluído no lock para receber uploads. `edge-tts` e `faster-whisper` permanecem dependências opcionais e nenhum modelo é baixado automaticamente.
- README, ADR-010/ADR-013, este progresso, `estado.json` e handoff atualizados.
- Validação final: `.venv\Scripts\python.exe -m pytest -q` — 122 passaram; `ruff check .` — aprovado; `pip check` — nenhum requisito quebrado; `git diff --check` passou; `estado.json` validado.
- Commit solicitado: `feat: complete Fase 6 (ULTRON persona, bidirectional voice endpoints, HUD UI and CLI assistant)`. Nenhum `git push` sem confirmação explícita.

## FASE 6 — HUD REATIVO E CONCLUSÃO

- Refinado `app/ui/index.html` com o canvas `#ultron-visualizer`: anéis HUD rotativos, núcleo luminoso, ondas radiais e paleta ciano/verde/azul/vermelho por estado.
- MP3 reproduzido é conectado a `AudioContext`/`AnalyserNode` (FFT 128); o microfone, quando autorizado, alimenta somente o analisador local. `speechSynthesis` e repouso usam modulação sintética, com retorno ao pulso lento ao terminar.
- HUD apresenta os quatro estados acessíveis, botão central **Falar com ULTRON** e **Interromper Fala** para cancelar TTS servidor/navegador e liberar o microfone.
- README ampliado com uso do HUD, do CLI `ultron`, do launcher Windows, da memória em camadas, das ferramentas aprovadas e do failover local/cloud. `activeContext.md`, handoff e estado atualizados.
- Arquivos do checkpoint: `app/ui/index.html`, `tests/test_assistant_voice_hud.py`, `README.md`, `.context/progress.md`, `.context/estado.json`, `.context/HANDOFF.md`, `.context/activeContext.md`.
- Validação e commit local: pendentes; não publicar sem confirmação explícita.
