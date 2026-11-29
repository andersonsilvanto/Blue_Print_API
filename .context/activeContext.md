# Contexto ativo

## Status

**FASE 6 concluída**: ULTRON como assistente conversacional técnico com memória local em camadas, ferramentas de leitura controladas, ações sujeitas à confirmação humana, voz local/gratuita e HUD web com visualizador reativo ao áudio. O Gateway preserva o roteamento multi-provedor, cotas, cooldown, tiers e políticas de classe de dados.

## Visualizador HUD

- `app/ui/index.html` contém o canvas central `#ultron-visualizer`, com anéis concêntricos giratórios, núcleo luminoso e barras radiais.
- Áudio MP3 vindo de `/api/voice/speak` e captação de microfone autorizada alimentam `AudioContext`/`AnalyserNode` (FFT 128); `speechSynthesis` e repouso usam modulação sintética.
- Estados acessíveis: `AGUARDANDO COMANDO`, `ESCUTANDO VOCÊ...`, `ANALISANDO NO ROTEADOR...` e `ULTRON FALANDO...`.
- Botão central **Falar com ULTRON** controla reconhecimento; **Interromper Fala** cancela áudio e síntese instantaneamente.

## Privacidade e aprovações

- Mensagens `private` e sessões que já contiveram dados privados usam apenas modelos locais e falham fechadas se o modelo local não estiver disponível.
- Edge TTS é opcional e recebe somente texto `public`; respostas de classes mais restritas usam `speechSynthesis` no navegador. Faster-whisper é opcional e processa modelos previamente instalados, sem download automático.
- Memória de sessão fica em `data/assistant_memory.sqlite3`; fatos duradouros sanitizados são persistidos em `.context/memory/facts.json` apenas após confirmação.
- Ferramentas de leitura permitidas são automáticas. Escrita de fatos e criação de tarefas exigem aprovação explícita e permanecem subordinadas aos Gates do Pipeline.

## Como iniciar

- GUI: `http://127.0.0.1:8000/ui`; o iniciador Windows é `scripts/iniciar_orquestradora.bat`.
- CLI: `.\.venv\Scripts\python.exe -m app.cli ultron --session-id minha-sessao`.
- Consultar `.context/HANDOFF.md` para validação, arquivos alterados e estado do commit. Não executar `git push origin main` sem confirmação explícita.
