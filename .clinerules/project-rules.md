# Regras do projeto

- Trabalhar de forma incremental e uma tarefa por vez.
- Não iniciar o Pipeline ou a execução automática de código gerado no MVP.
- Usar FastAPI, LiteLLM SDK/adapter, Pydantic, SQLite, YAML e Ollama conforme o planejamento aprovado.
- Nunca registrar chaves reais, prompts ou conteúdo sensível em código, logs ou arquivos versionados.
- Dados privados devem permanecer exclusivamente locais e operar somente com Ollama.
- Falhar fechadamente quando uma política de privacidade ou segurança não puder ser respeitada.
- Não alterar decisões arquiteturais aprovadas sem registrar e obter aprovação humana.
- Atualizar `.context/` e preparar checkpoint Git ao concluir cada tarefa.
