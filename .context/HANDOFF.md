# Handoff

## Estado atual

- **Fase 1 concluída em 100%** na raiz oficial `E:\blueprint\Blue_Print_API`; Bloco 9 é o bloco atual/final.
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

- Validação do checkpoint: `.venv\Scripts\python.exe -m pytest -q` — 44 passaram; `ruff check .` — sem erros; `pip check` — nenhum requisito quebrado.
- Ambiente em Python 3.15.2 x64; dependências de `requirements-dev.lock` instaladas.
- Cline enviou `POST /v1/chat/completions`, recebeu HTTP 400; o diagnóstico temporário identificou `reasoning_effort`, `stream_options`, `tool_choice` e `tools`. A instrumentação foi removida após capturar os nomes; valores, prompts e chaves não foram registrados.
- Reteste real do Cline realizado com sucesso em 2026-11-28 (`200 OK` confirmado no Uvicorn); `reasoning_effort` é omitido ao usar Ollama.
- Testes cobrem persistência dos campos permitidos, ausência de prompts/respostas, falha fechada do SQLite, bloqueio de provedor remoto para dados privados e gravação de erros/usage no streaming.

## Próximo passo e pendências

- Definir escopo da Fase 2.
- O purge é executado no startup; não existe limpeza recorrente enquanto o processo está ativo nem rotação/compactação física do arquivo SQLite.
- O Bloco 9 foi testado com LiteLLM mockado; o reteste real do Cline de 2026-11-28 está registrado acima.
- Campos adicionais ainda não aprovados (`top_p`, `n`, `stop`, `presence_penalty`, `frequency_penalty`, `response_format`, `user`, `seed`) continuam rejeitados até decisão explícita.
- Decidir se as mudanças exigem Documento Principal v3.2; não criar essa versão sem aprovação.
- `docs/DOCUMENTO_PRINCIPAL.md` não existe nesta cópia; as decisões vigentes foram seguidas conforme `.context/DECISOES.md` e o PDF consolidado v3.1.
- Suporte oficial do LiteLLM e demais dependências ao Python 3.15.2 não confirmado.

## Restrições

- Não ler/exibir `.env`.
- `C:\Users\anderson\Documents\Blue_Print_API` está fora do projeto e não foi acessada.
- Não executar push do checkpoint sem confirmação explícita do responsável.
