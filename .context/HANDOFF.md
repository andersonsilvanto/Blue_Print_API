# Handoff

## Estado atual

- Bloco 7 implementado e validado na raiz oficial `E:\blueprint\Blue_Print_API`.
- Gateway do Bloco 6, incluindo streaming SSE, tools e integração Cline, concluído; o reteste real respondeu `200 OK`.
- Telemetria operacional em SQLite registra apenas metadados; prompts e respostas não são persistidos.
- Nenhum commit foi criado.

## Concluído nesta raiz

- Checkpoint histórico anterior registrado no contexto: `9671b25` e `a0840db` (nenhum commit criado nesta tarefa).
- Blocos 1–3 tinham ambiente virtual Python 3.15.2, dependências e validação Ollama prévia.
- Bloco 4 criado nesta cópia: `/health` com autenticação Bearer.
- `GET /v1/models` lista os aliases declarados em `config/models.yaml`.
- `POST /v1/chat/completions` suporta resposta síncrona e streaming SSE via LiteLLM.
- `X-Data-Class` ausente/inválido é tratado como `private`; private só aceita provider `ollama` com URL HTTP(S) loopback válida.
- `rapido` e `raciocinio` não têm candidato elegível e retornam 503 sem downgrade.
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

- Validação deste bloco: `pytest -q` — 39 passaram; `ruff check .` — sem erros; `pip check` — nenhum requisito quebrado.
- Ambiente em Python 3.15.2 x64; dependências de `requirements-dev.lock` instaladas.
- Cline enviou `POST /v1/chat/completions`, recebeu HTTP 400; o diagnóstico temporário identificou `reasoning_effort`, `stream_options`, `tool_choice` e `tools`. A instrumentação foi removida após capturar os nomes; valores, prompts e chaves não foram registrados.
- Reteste real do Cline realizado com sucesso em 2026-11-28 (`200 OK` confirmado no Uvicorn); `reasoning_effort` é omitido ao usar Ollama.
- Testes cobrem persistência dos campos permitidos, ausência de prompts/respostas, falha fechada do SQLite, bloqueio de provedor remoto para dados privados e gravação de erros/usage no streaming.

## Próximo passo e pendências

- Definir e aprovar prazo de retenção/exclusão automática da telemetria; até lá, a exclusão é manual removendo `data/telemetry.sqlite3` com o gateway parado.
- O Bloco 7 está concluído e validado; não foi feito teste real de provedor nesta tarefa.
- Campos adicionais ainda não aprovados (`top_p`, `n`, `stop`, `presence_penalty`, `frequency_penalty`, `response_format`, `user`, `seed`) continuam rejeitados até decisão explícita.
- Decidir se as mudanças exigem Documento Principal v3.2; não criar essa versão sem aprovação.
- Suporte oficial do LiteLLM e demais dependências ao Python 3.15.2 não confirmado.

## Restrições

- Não ler/exibir `.env`.
- `C:\Users\anderson\Documents\Blue_Print_API` está fora do projeto e não foi acessada.
- Nenhum commit foi criado.
