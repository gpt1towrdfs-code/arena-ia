# NexoMirror

Espelhamento de tela Android para PC via USB (ADB), baseado no scrcpy (Apache 2.0).

## Entregaveis (`dist/`)
- `nexomirror-windows.exe`: painel para Windows 10/11 x64. Um unico arquivo, duplo clique.
- `nexomirror-android.apk`: aplicativo companheiro para Android 10+.

## Como usar
1. Ative a Depuracao USB no celular e conecte o cabo.
2. Abra `nexomirror-windows.exe`, escolha o modo e as opcoes e clique em "Iniciar espelhamento".
3. Ao fechar a sessao, o brilho e o tamanho do celular sao restaurados. Se algo ficar alterado, clique em "Restaurar celular".

## Limitacoes
- Injecao de toques e teclas e a captura usam o servidor via ADB (shell). Um APK comum nao faz isso sem essa permissao.
- Em Android 14+, o espelhamento via ADB nao usa o dialogo de consentimento do MediaProjection. Avalie antes de distribuir.
- Mapeador de teclas, bolinha flutuante e OTG ainda nao estao prontos (veja CHANGES.md).
- Testado apenas em build (sem Windows nem celular neste ambiente). Feedback de teste e bem-vindo.

Veja COMPILAR.md para compilar, e CHANGES.md para o que mudou.
