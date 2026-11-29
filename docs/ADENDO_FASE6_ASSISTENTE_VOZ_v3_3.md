# Adendo Arquitetural — Fase 6: Assistente Conversacional, Memória e Voz

**Versão:** 3.3
**Status:** Especificação do Bloco 0; não autoriza implementação fora dos blocos descritos.
**Princípio:** contrato antes do código.

## 1. Visão e escopo

A Fase 6 evolui o Gateway e o Pipeline existentes no `Blue_Print_API` para um
assistente interativo por texto e voz, com histórico de sessão, memória
controlada, persona configurável e ferramentas de consulta seguras. A interface
web local em `/ui` poderá oferecer um modo HUD de conversa, sem duplicar regras
de roteamento ou de negócio no navegador.

O assistente reutiliza os serviços existentes de roteamento multi-IA, tiers,
classes de dados, cotas RPM/RPD, resiliência e autenticação. Toda chamada a
modelo continua sujeita às regras vigentes do Gateway; não se cria um caminho
paralelo que contorne quotas, classificação de dados ou falhas fechadas.

Esta especificação não implementa contratos Python, persistência, endpoints,
captura de microfone ou execução de ferramentas. O Bloco 0 define primeiro os
contratos Pydantic e as decisões; os blocos seguintes só podem avançar mediante
critérios de aceite e testes.

### Fora de escopo

- Execução autônoma de comandos ou alterações de arquivos.
- Envio de áudio, transcrições ou fatos privados a provedores externos.
- Cobrança por uso de STT/TTS ou adoção de serviços pagos por token.
- Persistência automática de toda conversa como memória de longo prazo.
- Atribuir à persona autoridade para contornar autenticação, cotas ou aprovação
  humana.

## 2. Princípios arquiteturais

1. **Contrato antes do código:** definir e validar contratos de sessão, fatos,
   voz e ações antes de implementar endpoints ou UI.
2. **Local-first e fail-closed:** conteúdo `private`, incluindo áudio,
   transcrição, mensagens e fatos relacionados, permanece na máquina. Sem um
   caminho local elegível, a operação é bloqueada; não há fallback cloud.
3. **Reuso do Gateway:** aliases do assistente usam a seleção de provedores,
   tiers, políticas de privacidade, resiliência e cotas RPM/RPD existentes.
4. **Memória mínima e explícita:** a memória de sessão expira conforme
   configuração; fatos de longo prazo são selecionados, revisados e aprovados
   pelo usuário antes de serem salvos.
5. **Sem execução implícita:** consultas seguras podem ser automáticas; ações
   com efeitos colaterais exigem confirmação explícita, específica para a ação.
6. **Sem conteúdo sensível em logs:** prompts, áudio, transcrições, fatos,
   chaves e conteúdo privado não são incluídos em logs operacionais.

## 3. Decisões arquiteturais da Fase 6

As ADRs 010–013 estão aprovadas como diretrizes de planejamento da Fase 6. A
aprovação não significa que os recursos estejam implementados nem substitui a
validação dos contratos e critérios de aceite de cada bloco.

### ADR-010 — Voz sem custo por token

- **Status:** aprovada como diretriz arquitetural para a Fase 6; implementação
  pendente.
- STT e TTS devem usar exclusivamente soluções locais/offline ou alternativas
  gratuitas sem cobrança por token, compatíveis com Windows 11.
- Candidatos locais incluem `faster-whisper` para STT e `piper-tts` para TTS.
  A Web Speech API nativa do navegador pode ser avaliada para integração híbrida;
  `edge-tts` é uma alternativa gratuita sem cobrança por token, sujeita à
  disponibilidade e aos termos atuais do serviço.
- Gratuidade não implica processamento local. Antes de habilitar uma opção que
  possa enviar áudio ou texto a um serviço remoto, documentar o fluxo de dados,
  informar o usuário e restringi-la a classes permitidas. Dados `private`
  exigem processamento local e falham fechados se isso não puder ser garantido.
- Não registrar áudio ou transcrição em logs. Arquivos temporários de áudio
  devem ter escopo e duração mínimos e ser removidos após o processamento,
  inclusive em falhas.

### ADR-011 — Memória conversacional em camadas com privacidade

- **Status:** aprovada como diretriz arquitetural para a Fase 6; implementação
  pendente.
- **Curto prazo:** mensagens da sessão ativa podem ser persistidas em SQLite
  local, com retenção configurável, opção de encerrar/apagar a sessão e sem
  registrar conteúdo em telemetria ou logs.
- **Longo prazo:** somente fatos ou preferências mínimos, sanitizados e
  aprovados explicitamente pelo usuário podem ser gravados em
  `.context/memory/`. A gravação deve ser visível, revisável e removível.
- Dados `private`, incluindo mensagens, transcrições e fatos, nunca são enviados
  a provedores externos. A injeção de memória em prompts é limitada aos fatos
  necessários, à sessão e ao provedor elegível; classificação e tier continuam
  sendo avaliados pelo Gateway.
- Retenção e exclusão devem abranger o conteúdo da sessão e artefatos temporários
  associados. A implementação deve definir como impedir que arquivos de memória
  ou bancos locais sejam incluídos acidentalmente em commits.

### ADR-012 — Ferramentas e ações controladas

- **Status:** aprovada como diretriz arquitetural para a Fase 6; implementação
  pendente.
- Ferramentas exclusivamente de consulta, como status do sistema, status dos
  provedores, hora/data e leitura de contexto autorizado, podem ser invocadas
  automaticamente dentro de allowlists explícitas.
- Qualquer ação que altere arquivos, execute comandos ou acesse recursos
  sensíveis exige confirmação explícita antes da execução, por clique ou por
  comando de voz confirmado.
- A confirmação deve apresentar a ação e o alvo de forma compreensível; uma
  solicitação ambígua, falha de reconhecimento ou confirmação não correspondente
  não autoriza a execução. A confirmação vale apenas para a ação apresentada.
- O assistente não executa código gerado automaticamente. Permissões,
  autenticação, limites de escopo e registros sanitizados permanecem sob
  controle do backend.

### ADR-013 — Interface HUD e modo conversa

- **Status:** aprovada como diretriz arquitetural opcional para a Fase 6;
  implementação pendente.
- A interface existente em `/ui` poderá incluir modo conversa/HUD com controles
  independentes de microfone e áudio, estado de escuta/processamento/resposta,
  indicador do alias/provedor/modelo ativo e histórico da sessão.
- O usuário deve poder iniciar/parar captura e reprodução, limpar o histórico da
  sessão e identificar quando áudio ou texto será enviado a um serviço remoto.
- A UI apresenta o estado e solicita confirmação, mas não duplica roteamento,
  autorização, persistência ou política de execução; essas decisões pertencem
  ao backend.
- A evolução é opcional e deve preservar o uso atual do painel sem voz.

## 4. Contratos antes da implementação

O Bloco 0 deve especificar e validar contratos Pydantic v2 para:

- **`SessionMessage`:** mensagem associada à sessão, com papel e metadados
  mínimos necessários para ordenar, classificar e expirar o histórico.
- **`MemoryFact`:** fato ou preferência com origem, classificação, estado de
  aprovação e metadados mínimos de revisão/exclusão; não deve representar uma
  transcrição bruta como memória aprovada.
- **`VoiceConfig`:** modo STT/TTS, opção local ou híbrida, limites de áudio e
  parâmetros operacionais seguros; valores não podem habilitar processamento
  remoto de `private`.
- **`AssistantAction`:** ação proposta, tipo/escopo, indicação de efeito
  colateral e estado de confirmação. A confirmação não deve ser inferida apenas
  da resposta do modelo.

Coleções mutáveis devem usar `Field(default_factory=...)`. Os contratos devem
rejeitar valores inválidos, evitar defaults compartilhados e conter apenas
campos necessários. A implementação deve publicar testes para validação,
privacidade, retenção e confirmação de ações antes de habilitar cada fluxo.

## 5. Roadmap

### Bloco 0 — Especificação, ADRs e contratos (atual)

- Registrar a visão, as ADRs e os limites de privacidade.
- Definir contratos Pydantic para `SessionMessage`, `MemoryFact`,
  `VoiceConfig` e `AssistantAction`.
- Estabelecer critérios testáveis e estados de aprovação antes de alterar o
  código de produção.
- Esta entrega documental não cria nem modifica arquivos Python.

### Bloco 1 — Memória e persona

- Persistir sessões de conversa em SQLite local com retenção configurável,
  limpeza e exclusão controlada.
- Implementar injeção mínima e controlada de contexto, respeitando a classe de
  dados e o tier elegível.
- Adicionar aliases `assistente` e/ou `jarvis` em `config/models.yaml`, usando
  o Gateway existente sem bypass das cotas ou regras de fallback.
- Implementar ferramentas de leitura segura com allowlist, sem permitir
  alteração de arquivos nem execução de comandos.
- Persistir fatos de longo prazo apenas após revisão e aprovação explícitas.

### Bloco 2 — Voz e HUD

- Implementar `/api/voice/transcribe` e `/api/voice/speak`, ou uma integração
  híbrida entre navegador e backend local, após seleção e validação de
  tecnologia sem custo por token.
- Adicionar modo HUD à `/ui` com controles de microfone/áudio, estado de
  processamento, modelo ativo e histórico de sessão.
- Aplicar limites de tamanho/formato, limpeza de áudio temporário e bloqueio
  fechado para fluxos incompatíveis com `private`.
- Exigir confirmação explícita para qualquer ação com efeito colateral.

## 6. Critérios de aceite e testes obrigatórios

### Privacidade e retenção

- Testes comprovam que dados `private` — inclusive áudio, transcrição, contexto
  injetado e fatos — nunca chegam a adaptadores/provedores externos; ausência de
  recurso local elegível resulta em bloqueio sem fallback.
- Sessões respeitam a retenção configurada; encerrar/apagar uma sessão remove
  seus dados conforme a política documentada.
- Áudio temporário é removido após sucesso e falha; conteúdo de áudio,
  transcrição, memória e prompts não aparece em logs ou telemetria.
- Fatos de longo prazo não são persistidos sem aprovação explícita e podem ser
  revisados e removidos.

### Ações, voz e interface

- Consultas automáticas ficam limitadas à allowlist de leitura.
- Alterações de arquivos, execução de comandos e acessos sensíveis não ocorrem
  sem confirmação explícita vinculada à ação apresentada.
- Configuração ou falha de STT/TTS não pode degradar silenciosamente para um
  provedor incompatível com a classificação de dados.
- A UI permite controlar captura e reprodução, ver o estado do modelo e limpar
  o histórico, sem substituir controles de segurança do backend.

### Ferramentas de validação

- `pytest` cobre contratos, defaults independentes, retenção, exclusão,
  privacidade `private`, sanitização de logs/arquivos temporários, allowlist e
  confirmação de ações.
- `ruff check .` passa nos arquivos modificados.
- Testes de integração usam adaptadores mockados para comprovar que dados
  privados não são enviados a provedores cloud; não dependem de credenciais nem
  fazem chamadas pagas.

## 7. Relação com os documentos vigentes

Este adendo detalha o planejamento da Fase 6 e complementa o Documento
Consolidado v3.2. Em caso de conflito de política, autenticação, privacidade,
tiers, cotas ou aprovação humana, prevalecem as decisões aprovadas vigentes em
`.context/DECISOES.md` e os controles já implementados no Gateway até que uma
alteração seja formalmente aprovada e testada.
