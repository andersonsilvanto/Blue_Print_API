# Active Context

FASE1-BLOCO8 implementado: telemetria SQLite local persiste somente metadados allowlisted, nunca conteúdo de prompt/resposta. Falha de persistência bloqueia a chamada ao provedor; dados private só roteiam para Ollama HTTP(S) loopback válido, sem fallback remoto. Registros antigos são removidos em tarefa assíncrona na inicialização; prazo configurável em `TELEMETRY_RETENTION_DAYS` (30 dias padrão) e falhas são registradas sem impedir a API. Validação: 41 testes, Ruff, pip check e smoke test `/health` aprovados. Nenhum commit criado.
