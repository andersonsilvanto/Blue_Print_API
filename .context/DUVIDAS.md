# Dúvidas

- Suporte oficial do LiteLLM e das demais dependências ao Python 3.15.2 não foi confirmado. A versão foi mantida conforme ADR-006; a instalação e os testes locais não são evidência de certificação oficial.
- Compatibilidade Cline aprovada pela ADR-008; tools, tool history, reasoning_effort, stream_options e SSE implementados e retestados com resposta HTTP 200.
- A camada SQLite do Bloco 7 registra apenas metadados; prompts e respostas não são persistidos. Falha de armazenamento impede o envio ao provedor.
- O prazo de retenção e exclusão automática da telemetria ainda requer aprovação; enquanto isso, a remoção é manual com o gateway parado.
- Pendente decidir se as decisões/alterações acumuladas exigem nova versão do Documento Principal (v3.2), conforme a regra de governança do documento. Não criar v3.2 sem decisão humana.
