# Alteracoes em relacao ao scrcpy (base: commit ac19d5f, versao 5.2)

## Cliente Windows (`windows/`)
- Nova opcao `--preset=quality|game` (`app/src/cli.c`):
  - `quality`: 2560 px, 16 Mbps, 60 FPS.
  - `game`: 1280 px, 8 Mbps, 120 FPS, sem buffer de video (menor latencia).
- Nome do aplicativo e titulo do terminal trocados para `joaovitormelo`
  (`app/src/main.c`, `app/src/sdl_hints.c`).
- Build configurado para ser portatil: o servidor e procurado na mesma pasta do `.exe`
  (`-Dportable=true`), bibliotecas estaticas, sem D3D11VA.

## Aplicativo Android (`android/`)
- Aplicativo novo (nao existe no scrcpy original):
  - Pergunta no inicio se o espelhamento e de tela inteira ou de um app especifico.
  - Modos Qualidade e Jogo com resolucao, bitrate, FPS e latencia minima editaveis.
  - Opcoes de apagar a tela durante o espelhamento e de restaurar o brilho.
  - Grava as escolhas em `Download/joaovitormelo/config.json`.

## Ainda NAO implementado (proximas etapas)
- Bolinha flutuante e painel de controle sobre os apps.
- Mapeador de controles (teclado/mouse para toques, perfis por jogo).
- Modo OTG com travamento de teclado/mouse e atalho Alt+T configuravel.
- Leitura automatica do `config.json` pelo cliente de PC.
- Reconexao automatica avancada e recuperacao de servidor travado.
