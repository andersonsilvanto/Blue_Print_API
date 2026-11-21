# Dúvidas

- Suporte oficial do LiteLLM e das demais dependências ao Python 3.15.2 não foi confirmado. A versão foi mantida conforme ADR-006; a instalação e os testes locais não são evidência de certificação oficial.
- Streaming exigido pelo Cline permanece pendente de ADR do responsável antes de qualquer implementação. A decisão deverá cobrir privacidade durante o stream, queda do Ollama no meio da resposta e testes que comprovem ausência de conteúdo em logs.
- Campos OpenAI-compatible extras permanecem pendentes e não são alterados por FASE0-BLOCO6A-CONTENT-LISTA: `stream_options`, `tools`, `tool_choice`, `top_p`, `n`, `stop`, `presence_penalty`, `frequency_penalty`, `response_format`, `user` e `seed` são atualmente rejeitados pela validação estrita do payload.
- Pendente decidir se as decisões/alterações acumuladas exigem nova versão do Documento Principal (v3.2), conforme a regra de governança do documento. Não criar v3.2 sem decisão humana.
