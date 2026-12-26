# joaovitormelo

Espelhamento de tela Android para PC via USB (ADB), baseado no scrcpy (Apache 2.0).

- `dist/joaovitormelo-android.apk`: aplicativo companheiro para Android 10+.
- `dist/joaovitormelo-windows/`: executavel portatil para Windows 10/11 x64 (`joaovitormelo-windows.exe`) com ADB e servidor dentro da mesma pasta.
- `windows/`: codigo-fonte do cliente de PC (scrcpy modificado).
- `android/`: codigo-fonte do aplicativo companheiro.
- `COMPILAR.md`: passo a passo de compilacao com versoes exatas.
- `CHANGES.md`: o que foi alterado e o que ainda falta.
- `LICENSE` e `NOTICE`: licenca original (Apache 2.0) e avisos.

## Uso rapido
1. Ative a Depuracao USB no celular e conecte o cabo USB ao PC.
2. No celular, abra o joaovitormelo e escolha "Tela inteira" ou "App especifico", o modo e os parametros. Toque em "Salvar configuracao".
3. No PC, abra `joaovitormelo-windows.exe` (ou rode com `--preset=game` / `--preset=quality`).
4. Para apagar a tela do celular durante o espelhamento: `joaovitormelo-windows.exe --turn-screen-off --power-off-on-close`.

## Limitacoes
- Injecao de toques e teclas e a captura da tela usam o servidor via ADB (shell). Um APK comum nao faz isso sem essa permissao.
- Em Android 14+, o espelhamento via ADB nao usa o dialogo de consentimento de captura do MediaProjection. Revise esse ponto antes de distribuir para terceiros.
- O mapeador de controles, a bolinha flutuante, o OTG com travamento e a leitura automatica do config.json ainda nao estao prontos (veja CHANGES.md).
