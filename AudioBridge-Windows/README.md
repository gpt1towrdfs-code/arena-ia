# AudioBridge para Windows (lado do PC)

Programa que roda em segundo plano, na bandeja do Windows (ao lado do relógio).
Não tem janela nem botão de fechar: tudo é controlado pelo menu da bandeja.

## Comportamento
- Inicia sozinho quando o Windows liga e fica esperando o celular.
- Ícone da bandeja: cinza = desconectado, âmbar = aguardando, verde = enviando áudio, vermelho = erro.
- Menu da bandeja: status, **Celular (USB)**, Conectar, Desconectar, Iniciar com o Windows, Sair.
- **Sair** é a única forma de fechar o programa (a instalação e a desinstalação também o encerram).
- **Atualizar por cima não duplica:** ao instalar uma versão nova, o instalador fecha o AudioBridge antigo e o servidor adb dele, roda o desinstalador dele, apaga a pasta (mesmo se estava instalada em outro caminho), os atalhos, o autostart e o registro da versão anterior, e instala a nova limpa no lugar. Só ficam os seus dados em `%LOCALAPPDATA%\AudioBridge` (log e o celular escolhido).
- Se der erro (ex.: áudio ainda não disponível ao ligar), tenta de novo sozinho a cada 5 segundos.

## Mais de um celular conectado
Pode plugar dois celulares ao mesmo tempo (ex.: um **Samsung** e um **Motorola**):
- O submenu **Celular (USB)** da bandeja lista cada aparelho pelo nome (marca/modelo)
  e marca, com ●, aquele que está recebendo o áudio. É só clicar em outro nome para
  trocar o destino na hora, mesmo no meio da transmissão.
- A escolha é lembrada: ao reabrir o programa, o último celular escolhido é usado de novo.
- Se o celular escolhido for desconectado, o áudio passa sozinho para o próximo aparelho conectado.
- Aparelho ainda não autorizado aparece na lista pelo modelo, como "não autorizado"
  (desbloqueie a tela e aceite a pergunta de **Depuração USB** no celular) e não pode
  ser escolhido até ser autorizado. A lista é relida a cada 3 segundos: plugar o
  segundo celular depois que o programa já abriu também funciona.
- Por baixo dos panos o comando vira `adb -s <serial-do-aparelho> forward tcp:47123 tcp:47123`
  (sem o `-s`, com dois aparelhos o adb falha com "more than one device").

## Como funciona
1. Conecte o celular por USB com **Depuração USB** ativada e abra o AudioBridge 1.1 no celular.
2. O PC conecta sozinho (ou use Conectar no menu da bandeja). O programa roda `adb forward tcp:47123 tcp:47123` e envia o áudio do sistema.

## Protocolo (extraído do APK 1.0)
- Cabeçalho de 12 bytes: `ABRG` + 4 bytes reservados + taxa de amostragem (uint32 little-endian).
- Depois: PCM 16 bits, estéreo, little-endian, na mesma taxa do cabeçalho.

## Testes (sem Windows nem celular)
    pip install numpy
    python test_protocol.py
    python test_controller.py
    python test_devices.py
    python test_tray_menu.py

## Gerar o instalador
O workflow `.github/workflows/audiobridge-windows.yml` gera o `AudioBridge-Setup-1.1.exe` e o `AudioBridge.exe` avulso, publicados na release **1.1** (`audiobridge-windows-v1.1`).
