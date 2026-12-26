# Alteracoes em relacao ao scrcpy (base: versao 5.2)

## Cliente de espelhamento (`windows-client/`)
- Opcao `--preset=quality|game` (`app/src/cli.c`):
  - quality: 2560 px, 16 Mbps, 60 FPS.
  - game: 1280 px, 8 Mbps, 120 FPS, sem buffer de video.
- Nome do aplicativo e titulo: NexoMirror (`main.c`, `sdl_hints.c`).
- Decodificadores de audio Opus/AAC/FLAC habilitados no FFmpeg (correcao de som).

## Launcher para Windows (`launcher/`) - novo
- Um unico `NexoMirror.exe` com painel grafico (Win32), sem instalador.
- Embute o cliente, o ADB e o servidor; extrai para `%LOCALAPPDATA%\NexoMirror\bin`.
- Escolha do celular a espelhar (lista os celulares conectados; botao Atualizar).
  Os comandos ADB (brilho, tamanho, tela) vao apenas para o celular escolhido.
- Opcoes: modo Qualidade/Desempenho, resolucao, bitrate, FPS, som sim/nao,
  celular normal / brilho reduzido / tela apagada, preencher a janela do PC
  (ajusta a resolucao do celular a proporcao do monitor), pacote de app (opcional).
- Ao encerrar (ou pelo botao "Restaurar celular"), desfaz brilho e tamanho.

## Aplicativo Android (`android/`) - NexoMirror
- Pergunta se o espelhamento e de tela inteira ou de um app especifico.
- Modos Qualidade/Jogo e parametros; grava `Download/nexomirror/config.json`.
- Icone proprio.

- Opcao "Usar teclado e mouse do PC no celular (modo OTG)": passa `--keyboard=uhid --mouse=uhid`,
  para o celular receber teclado e mouse como dispositivos HID reais, junto com o espelhamento.
- Som: com a opcao marcada, o launcher usa `--audio-source=output --require-audio`: o som inteiro
  do celular vai para o PC e a saida do celular fica muda. Sem a opcao, o som fica so no celular.
- Verifica a versao do Android: no Android 11 avisa para manter a tela desbloqueada ao iniciar.
  Com o som ligado, a sessao avisa se a captura falhar (em vez de seguir sem som).

- Atalho Alt+T: liga/desliga o bloqueio de teclado e mouse (`windows-client/app/src/input_manager.c`).
  Enquanto travado, nao envia teclas nem cliques ao celular; liberacoes passam para nao deixar tecla presa.
  O aviso aparece no log da janela de console.

## Ainda NAO implementado
- Atalho do bloqueio ainda fixo em Alt+T (nao configuravel pelo painel).
- Mapeador de teclas para toques (configuracao de teclas por jogo).
- Bolinha flutuante sobre os apps.
- Leitura automatica do config.json do celular pelo launcher.
