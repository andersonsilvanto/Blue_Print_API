# Dúvidas

- Suporte oficial do LiteLLM e das demais dependências ao Python 3.15.2 não foi confirmado. A versão foi mantida conforme ADR-006; a instalação e os testes locais não são evidência de certificação oficial.
- Compatibilidade Cline aprovada pela ADR-008; tools, tool history, reasoning_effort, stream_options e SSE implementados e retestados com resposta HTTP 200.
- A camada SQLite registra apenas metadados; prompts, respostas e argumentos de tools não são persistidos. Falha de armazenamento impede o envio ao provedor.
- O Bloco 8 remove registros expirados no startup (30 dias padrão); não há limpeza recorrente nem compactação/rotação física do arquivo SQLite.
- `docs/DOCUMENTO_PRINCIPAL.md` não existe nesta cópia; as decisões vigentes estão em `.context/DECISOES.md` e no Documento Consolidado v3.1 em PDF.
- Pendente decidir se as decisões/alterações acumuladas exigem nova versão do Documento Principal (v3.2), conforme a regra de governança do documento. Não criar v3.2 sem decisão humana.
