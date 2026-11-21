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
