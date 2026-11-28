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
- O PDF oficial é `docs/Documento_Consolidado_Orquestradora_Multiagente_v3_1.pdf` nesta raiz.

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
