# Active Context

FASE 1 concluída em 100% (Blocos 0–9). O Bloco 9 valida streaming SSE OpenAI-compatible, tool calling encaminhado ao LiteLLM e `tool_calls` preservado sem persistir argumentos; autenticação, tier mínimo e política private bloqueiam chamadas indevidas antes do stream/provedor. Falha do Ollama retorna erro sanitizado sem fallback remoto. O Bloco 8 executa purge de registros expirados no startup (30 dias padrão). Validação: 44 testes, Ruff e pip check aprovados. Próximo: definir escopo da Fase 2.
