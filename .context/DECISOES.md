# Decisões

## Aprovadas

- Python 3.12+.
- FastAPI como gateway.
- LiteLLM SDK/adapter, sem proxy LiteLLM independente.
- Cline permanece como cliente inicial.
- Modo A antes do Modo B.
- Dados privados exclusivamente locais.
- Logs sem conteúdo de prompts por padrão.
- Nenhuma execução automática de código gerado no MVP.

## Alterações

### Estrutura física da raiz

Data: 2026-11-21

Decisão aprovada pelo responsável: a raiz do repositório `Blue_Print_API` é a raiz do projeto. Não criar a subpasta `orquestrador_ia`. A estrutura documental e técnica deve ficar diretamente em `app/`, `config/`, `tests/`, `docs/` e `.context/` na raiz.

## ADRs

### ADR-001 — Raiz oficial do projeto

- Status: aprovada pelo responsável em 2026-11-21; substitui somente a decisão anterior sobre o caminho físico da raiz.
- Raiz oficial: `E:\blueprint\Blue_Print_API` (confirmada pelo responsável em 2026-11-27; substitui o caminho anterior).
- `C:\Users\anderson\Documents\Blue_Print_API` fica fora do projeto e não deve ser usada nem alterada.
- O documento consolidado vigente é `docs/Documento_Consolidado_Orquestradora_Multiagente_v3_2.pdf`; a v3.1 permanece como referência histórica.

### ADR-002 — Transporte da classe de dados

- Status: aprovada pelo responsável em 2026-11-21.
- Usar o header `X-Data-Class`, com valores `public`, `internal` ou `private`.
- Header ausente ou classe inválida é tratado como `private`.

### ADR-003 — Alias desconhecido

- Status: aprovada pelo responsável em 2026-11-21.
- Campo `model` desconhecido retorna HTTP 404 com erro OpenAI-compatible e `code: "model_not_found"`.

### ADR-004 — Provedor e aliases do Bloco 5

- Status: aprovada pelo responsável em 2026-11-21.
- Usar somente Ollama local com `llama3.1:8b`, classificado como T3; provedores de nuvem desativados.
- Aliases `rapido` e `raciocinio` não possuem candidatos elegíveis nesta configuração e retornam HTTP 503; não fazer downgrade de tier.
- Vigência: decisão original do MVP, superada na configuração da Fase 5 — Bloco 1. O pool atual está em `config/models.yaml`, com candidatos cloud condicionados a credenciais e classe `public`, além de candidatos Ollama locais; dados `private` continuam restritos a Ollama loopback.

### ADR-005 — Endpoints e conteúdo de logs do Bloco 5

- Status: aprovada pelo responsável em 2026-11-21.
- Escopo: `POST /v1/chat/completions` não-streaming e `GET /v1/models`.
- `stream=true` é rejeitado claramente.
- SQLite/telemetria fica fora do Bloco 5.
- Não registrar prompts, respostas ou chaves em logs.

#### Comportamento implementado

- Endpoints do Bloco 5: `GET /v1/models` e `POST /v1/chat/completions`.
- Se não houver candidato elegível para alias/classe, `app/routing.py` retorna HTTP `503` no formato `{"error":{"message":"No eligible provider is available for this model and data class.","type":"service_unavailable","param":"model","code":"model_unavailable"}}`.
- Se a chamada ao adaptador LiteLLM falhar com erro de API do provedor (incluindo indisponibilidade do Ollama local), `app/main.py` retorna HTTP `503` no formato `{"error":{"message":"The local model provider is unavailable.","type":"service_unavailable","param":null,"code":"provider_unavailable"}}`.
- Não há fallback remoto: a configuração do Bloco 5 contém somente o candidato Ollama local; a resolução exige candidato elegível e a falha do adaptador é convertida em erro `provider_unavailable`, sem selecionar ou tentar provedor remoto.
- `stream=true` retorna HTTP `400` em formato OpenAI-compatible com `code: "stream_not_supported"`.
- `GET /v1/models` publica os aliases configurados; `POST /v1/chat/completions` aceita somente alias configurado.
- A configuração do LiteLLM desativa logging de mensagens (`turn_off_message_logging = True`) e verbose (`set_verbose = False`). A aplicação não adiciona prompt, resposta ou chave a logs nem implementa SQLite/telemetria neste bloco.

### ADR-006 — Versão Python

- Status: aprovada pelo responsável em 2026-11-21.
- Manter Python 3.15.2.
- Suporte oficial das dependências a essa versão não foi confirmado; não declarar compatibilidade oficial.

### ADR-007 — Conteúdo de mensagens em partes de texto

- Status: aprovada pelo responsável em 2026-11-21.
- O campo `content` de cada mensagem aceita uma string ou uma lista de partes no formato `{ "type": "text", "text": "..." }`.
- Partes `text` são concatenadas em uma única string, preservando sua ordem, antes da chamada ao adaptador.
- Parte de qualquer tipo diferente de `text`, lista vazia, parte sem `text` ou `text` que não seja string é rejeitada com HTTP 400 e erro OpenAI-compatible.
- As demais regras do Bloco 5 permanecem inalteradas: autenticação, `X-Data-Class` ausente/inválido tratado como `private`, aliases, fail closed, HTTP 503 sem downgrade e ausência de prompts/respostas/chaves em logs.

### ADR-008 — Compatibilidade Cline para tools e streaming

- Status: aprovada pelo responsável em 2026-11-27.
- O endpoint `POST /v1/chat/completions` aceita `tools`, `tool_choice`, `reasoning_effort` (`low`, `medium`, `high`) e `stream_options.include_usage`.
- Mensagens OpenAI-compatible preservam chamadas do assistente (`tool_calls`) e respostas (`role: tool`, `tool_call_id`, `name`). A API encaminha chamadas ao modelo, mas não executa ferramentas; o Cline continua responsável pela execução.
- Chamadas com ferramentas usam o adaptador LiteLLM `ollama_chat` para o modelo local configurado; dados privados permanecem no Ollama de loopback. Não há fallback remoto.
- `stream=true` usa Server-Sent Events OpenAI-compatible; `stream_options` só é aceito nesse modo e `include_usage` controla o chunk final de uso.
- `reasoning_effort` é validado e encaminhado ao LiteLLM local.
- Erros antes de iniciar a resposta mantêm o formato JSON OpenAI-compatible; falhas após o início do stream emitem erro SSE sanitizado. Nenhum prompt, resposta ou chave é registrado.
- Esta ADR substitui a rejeição de streaming da ADR-005 apenas para as solicitações compatíveis descritas acima; as regras de privacidade, autenticação e roteamento da ADR-005 permanecem vigentes.

### ADR-010 — Zero Custo em Voz

- Status: aprovada e implementada no FASE 6 — BLOCO 2.
- STT e TTS usam exclusivamente soluções locais/offline ou alternativas gratuitas sem cobrança por token, compatíveis com Windows 11. Candidatos: `faster-whisper`, `piper-tts`, Web Speech API e `edge-tts`.
- Gratuidade não significa processamento local. Opções remotas exigem transparência e classe de dados elegível; conteúdo `private` só pode ser processado localmente e deve falhar fechado quando não houver opção segura.
- Áudio e transcrições não devem ser incluídos em logs; arquivos de áudio temporários devem ser removidos após sucesso ou falha.
- Implementação: `VOICE_TTS_ENGINE` aceita `edge_tts`/`browser`, `VOICE_TTS_NAME` define a voz e `VOICE_STT_ENGINE` aceita `browser`/`faster_whisper`. Edge TTS é opcional e recebe somente texto `public`; respostas de outra classe usam `speechSynthesis` do navegador. Backend faster-whisper é opcional, CPU/local-files-only, sem download de modelo, e falha claramente quando pacote ou modelo local não existe. MP3/áudio de upload é temporário e removido ao concluir.

### ADR-011 — Memória com Privacidade

- Status: aprovada e implementada no FASE 6 — BLOCO 1.
- Memória de curto prazo corresponde à sessão ativa persistida em SQLite local, com retenção configurável e operação explícita para apagar a sessão.
- Memória de longo prazo contém somente fatos/preferências mínimos, sanitizados e aprovados pelo usuário, mantidos em `.context/memory/` e revisáveis/removíveis.
- Conteúdo `private` — mensagens, áudio, transcrições ou fatos — nunca é enviado a provedores externos. Contexto injetado deve ser mínimo e passar pelas políticas do Gateway.
- Implementação do Bloco 1: mensagens e ações pendentes ficam em `data/assistant_memory.sqlite3`; janela padrão de contexto de 12 mensagens e retenção padrão de 30 dias. Fatos aprovados são persistidos em `.context/memory/facts.json`, sanitizados e ignorados pelo Git. Mensagens privadas tornam a sessão local; fatos privados não são injetados em requisições públicas. Sem Ollama elegível, a chamada falha fechada.

### ADR-012 — Ações Controladas

- Status: aprovada e implementada no FASE 6 — BLOCO 1 para as ferramentas do assistente.
- Consultas de leitura autorizadas (status do sistema/provedores, hora/data e contexto em allowlist) podem ser invocadas automaticamente.
- Alterar arquivos, executar comandos ou acessar recursos sensíveis exige confirmação explícita, por clique ou comando de voz confirmado, vinculada à ação apresentada.
- Falha ou ambiguidade na confirmação não autoriza a ação. O assistente não executa código gerado automaticamente nem contorna autenticação, escopo ou aprovações existentes.
- `get_system_datetime`, `get_providers_status` e `get_project_context` são ferramentas automáticas e restritas a leituras seguras. `save_memory_fact` e `create_pipeline_task` apenas criam ações pendentes; o endpoint autenticado de confirmação efetiva a gravação ou inicia o Pipeline somente após decisão explícita. Ações são de uso único e rejeições não produzem efeitos.

### ADR-013 — Interface HUD Modular

- Status: aprovada e implementada no FASE 6 — BLOCO 2.
- `/ui` poderá oferecer um painel HUD com controles separados de microfone e áudio, estado da conversa, modelo/provedor ativo e histórico da sessão.
- A UI apresenta estado e solicita confirmação, mas roteamento, autorização, memória e execução permanecem no backend. O modo HUD não deve remover nem enfraquecer os controles atuais.
- Implementação: aba principal HUD ULTRON com estados animados, Web Speech Recognition em `pt-BR`, push-to-talk/contínuo, envio automático opcional, resposta falada com fallback local, estado de provedor/cotas, fatos aprovados e cartões de confirmação/rejeição. O CLI oferece `ultron`/`assistant` e pede confirmação `[s/N]` para ações pendentes.
