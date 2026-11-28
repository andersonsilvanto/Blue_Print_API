# System Patterns

- FastAPI como fachada HTTP.
- LiteLLM SDK/adapter como integração com provedores.
- Pydantic para contratos e validação.
- SQLite em `data/telemetry.sqlite3` para telemetria operacional; esquema fechado sem prompts/respostas e fail closed quando indisponível.
- YAML para configuração.
- `.env` para credenciais.
- Ollama para modelos locais.
- VS Code/Cline como cliente inicial.
- Supervisora Central considerada na arquitetura, sem implementação no MVP do Gateway.
