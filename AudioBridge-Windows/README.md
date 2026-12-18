# AudioBridge para Windows (lado do PC)

Versão Windows do AudioBridge 1.0. O APK do celular recebe o áudio; este programa
captura o som do Windows e envia para o celular.

## Como funciona
1. Conecte o celular por USB com **Depuração USB** ativada.
2. Abra o AudioBridge no celular e toque em **Conectar** (o app do celular escuta na porta 47123).
3. No Windows, abra o AudioBridge e clique em **Conectar**.
   - O programa roda `adb forward tcp:47123 tcp:47123` e envia o áudio do sistema.
4. Indicador: cinza = desconectado, âmbar = aguardando, verde = enviando áudio, vermelho = erro.

## Protocolo (extraído do APK)
- Cabeçalho de 12 bytes: `ABRG` + 4 bytes reservados + taxa de amostragem (uint32 little-endian).
- Depois: PCM 16 bits, estéreo, little-endian, na mesma taxa do cabeçalho.

## Testes (sem celular)
    pip install numpy
    python test_protocol.py

## Gerar o instalador (Setup.exe)
Opção A (automática): envie este projeto para o GitHub. O workflow
`.github/workflows/build-windows.yml` gera o `AudioBridge-Setup-1.0.exe` na aba Actions.

Opção B (manual, no Windows):
    pip install -r requirements.txt
    pyinstaller --noconsole --onefile --name AudioBridge app.py
    # coloque platform-tools em .\adb (opcional, mas recomendado)
    # compile AudioBridge.iss com o Inno Setup 6 (gera installer\AudioBridge-Setup-1.0.exe)
