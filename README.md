# Phone Webcam Tracker

Transforme um **Samsung Galaxy M2** (Android 5.0.2 / API 21, **32 bits — ARMv7**) em uma
webcam comum para o computador, com **rastreamento opcional de mãos e rosto** e
ações de gestos configuráveis no sistema (volume, mute, play/pause, cursor, clique).

O projeto tem duas partes:

| Parte | Aplicativo | Arquivo |
|---|---|---|
| 1 | Android — captura da câmera, stream pela rede e rastreamento | `releases/app-release.apk` |
| 2 | Windows — recebe o vídeo, exibe como **webcam virtual** (OBS Virtual Camera) e executa os gestos | `releases/PhoneWebcamTracker.exe` |

## Como funciona

```
 Samsung Galaxy M2 (Android 5.0.2, API 21, armeabi-v7a)        Computador Windows
 ┌──────────────────────────────────────────────┐              ┌────────────────────────────────┐
 │  Camera2 (frontal/traseira)                    │              │  PhoneWebcamTracker.exe         │
 │        │ YUV frames                            │              │  ├─ TCP client (porta 8765)    │
 │        ▼                                        │  USB (cabo)   │  ├─ Overlay de gestos (opcional)│
 │  CameraController + ImageConverter             │ ────────────► │  ├─ Ações de gestos (user32)   │
 │        │ ARGB frames                            │  MJPEG + JSON │  └─ OBS Virtual Camera         │
 │        ▼                                        │              │        │                       │
 │  MediaPipe Hands (21 pontos/mão) + FaceMesh   │              │        ▼                       │
 │   (42 pontos com 2 mãos; 468 pontos no rosto) │              │  Zoom / Meet / OBS / qualquer │
 │        │                                       │              │  aplicativo veem uma webcam     │
 │  StreamServer (TCP, MJPEG + JSON)              │              └────────────────────────────────┘
 └──────────────────────────────────────────────┘
```

1. O app Android roda a câmera escolhida (frontal ou traseira), executa o rastreamento
   opcional (mãos, rosto ou ambos) e envia os quadros em **MJPEG** somente pelo
   **cabo USB** (túnel ADB — sem Wi-Fi/Bluetooth), junto com mensagens JSON de
   pontos de referência e gestos.
2. O app Windows recebe o stream, desenha a sobreposição de rastreamento (quando
   ativada) e alimenta o **OBS Virtual Camera** através do `obs-websocket` — assim o
   celular aparece como uma câmera comum em Zoom, Meet, OBS etc.
3. Os gestos detectados no celular executam ações no computador, de acordo com o
   mapeamento configurado (volume +/-, mute, play/pause, mover cursor, clicar).

## Requisitos do dispositivo alvo

- Modelo de referência: **Samsung Galaxy M2**
- **Android 5.0.2 (Lollipop)** — `minSdkVersion 21`
- **32 bits — ARMv7 (`armeabi-v7a`)**: o APK é compilado **somente** para essa ABI
  (não há `arm64-v8a`), e todas as bibliotecas nativas (MediaPipe `solution-core`)
  são compatíveis com ela (ver *Compatibilidade das dependências* abaixo).

## Funcionalidades

### Android (APK)
- Detecta as câmeras **frontal e traseira** e permite escolher qual usar.
- Captura quadros e envia ao computador **somente pelo cabo USB** (túnel ADB),
  com latência mínima (MJPEG sobre TCP, protocolo com prefixo de comprimento de 4 bytes).
- **Modo somente USB (ADB)**: sem Wi-Fi e sem Bluetooth — o servidor escuta
  apenas em loopback e só é alcançável pelo túnel `adb reverse` do cabo.
- Define a configuração de rastreamento em uma **aba Configurações** com três opções:
  **apenas mãos**, **apenas rosto** ou **ambos**, além de ativar/desativar cada um
  individualmente.
- **Rastreamento de mãos**: **21 pontos por mão** (todas as juntas dos dedos),
  totalizando **42 pontos** quando as duas mãos são detectadas.
- **Rastreamento de rosto**: detecta o rosto e seus **468 pontos de referência**.
- Envia os dados de gestos para o computador; o mapeamento gesto → ação é
  **configurável** no celular.

### Windows (EXE)
- Recebe o vídeo do celular e o expoe como **webcam virtual** do Windows via
  **OBS Virtual Camera** (driven programmatically pelo `obs-websocket`).
- Tem a **mesma aba de configurações** da versão mobile para ativar/desativar o
  processamento do rastreamento de mãos e rosto.
- Processa os gestos e executa as ações configuradas no sistema.
- Empacotado como um único executável `.exe` (`PhoneWebcamTracker.exe`,
  autocontido — não precisa instalar o .NET).

## Mapeamento de gestos (padrão)

O mapeamento é editado no celular (aba **Configurações → Mapeamento de Gestos**) e
sincronizado com o Windows na conexão.

| Gesto | Ação padrão | Descrição |
|---|---|---|
| ThumbUp (polegar para cima) | Volume + | |
| ThumbDown (polegar para baixo) | Volume - | |
| OK (polegar + indicador) | Mute | alterna mudo |
| Fist (mão fechada) | Play/Pause | tecla de mídia |
| Point (dedo indicador) | Mover cursor | move o cursor para a posição do dedo |
| OpenPalm / V | Nenhum | livre para remapear |
| FaceDetected / MouthOpen | Nenhum | eventos de rosto, livres para remapear |

Ações disponíveis: `none`, `volume_up`, `volume_down`, `mute_toggle`, `play_pause`,
`cursor_move`, `cursor_click`.

## Início rápido

### 1. No celular (Galaxy M2)
1. Instale `app-release.apk` (permita a instalação de APKs de fontes desconhecidas).
2. Abra o app, conceda a permissão de câmera.
3. Ative a **Depuração USB** (Configurações → Sobre o celular → toque 7× em
   "Número da construção" → voltar → Opções do desenvolvedor → **Depuração USB**)
   e conecte o **cabo USB** no computador; autorize o PC no pop-up ("Permitir").
4. Aba **Câmera**: escolha a câmera frontal ou traseira e toque em **Iniciar Stream**
   (o app só inicia com a Depuração USB ativa).
5. Confirme o **IP USB: 127.0.0.1 (túnel ADB)** na tela.

### 2. No computador (Windows)
1. Execute `PhoneWebcamTracker.exe`.
2. Coloque a pasta `platform-tools` (com `adb.exe`) **ao lado do EXE** e, na aba
   **Câmera**, toque em **Conectar** — o app monta o túnel `adb reverse`
   (porta `8765`) e conecta em `127.0.0.1`; IPs diretos são bloqueados.
3. Abra o **OBS Studio** e ative o *obs-websocket*:
   *Settings → Server → enable* (porta padrão `4455`; a senha, se definida, é
   informada no app).
4. No app, toque em **Iniciar Câmera Virtual**. O app cria automaticamente uma
   fonte *browser* no OBS e ativa a câmera virtual.
5. Em Zoom / Meet / OBS, escolha a câmera virtual como fonte de vídeo.

> O app Windows também funciona sem OBS para *preview* e execução de gestos, mas a
> câmera virtual depende do OBS Virtual Camera (exigido pelo projeto).

## Compatibilidade das dependências (verificação realizada)

Antes de escolher as dependências, a compatibilidade com **Android 5.0 / API 21 /
ARMv7 (32 bits)** foi verificada diretamente nos artefatos da Maven da Google:

- **MediaPipe** — a nova API *Tasks* (`tasks-vision` + `tasks-vision-image-generator`)
  tem o `ImageGenerator` com bibliotecas nativas **somente para `arm64-v8a`**, o que
  **não** atende ao requisito de 32 bits. Por isso, foi usada a **API legada
  MediaPipe Solutions 0.10.20** (`hands`, `facemesh`, `solution-core`):
  - `solution-core-0.10.20.aar` contém `jni/armeabi-v7a` ✓ (além de arm64-v8a, x86);
  - as AARs embarcam os gráficos `*_image.binarypb` (CPU e GPU) e todos os modelos
    tflite necessários;
  - suporta `minSdk 21` (Android 5.0) ✓;
  - execução em **CPU** (`setRunOnGpu(false)`) para máxima compatibilidade com o
    Galaxy M2.
- **AppCompat 1.6.1** (AndroidX) — `minSdk 21` ✓.
- **Camera2 API** — disponível desde API 21 ✓ (o app evita `SessionConfiguration`,
  que existe apenas a partir da API 26, usando `createCaptureSession`).

**Resultado final do APK:** `minSdkVersion 21`, bibliotecas nativas **exclusivamente
em `lib/armeabi-v7a`** (verificado com `unzip -l app-release.apk`), assinado com o
keystore de demonstração (ver `docs/BUILD.md`).

## Estrutura do repositório

```
arena-ia/
├── android/                     # Aplicativo Android (Gradle, Java)
│   ├── app/src/main/
│   │   ├── java/com/arenaia/phonewebcamtracker/
│   │   │   ├── MainActivity.java          # Abas: Câmera / Configurações
│   │   │   ├── CameraFragment.java        # Capture, stream e engine de rastreamento
│   │   │   ├── ConfigFragment.java        # Aba de configurações + mapeamento de gestos
│   │   │   ├── camera/                    # Camera2, conversão YUV→Bitmap, preview
│   │   │   ├── stream/                    # Servidor TCP (MJPEG + JSON)
│   │   │   ├── track/                     # MediaPipe Hands/FaceMesh + classificador de gestos
│   │   │   └── config/                    # Persistência de configurações
│   │   ├── assets/                        # Modelos tflite MediaPipe (mãos e rosto)
│   │   └── AndroidManifest.xml
│   └── keystore/arena-ia-demo.keystore   # Chave de assinatura DEMO (não para produção)
├── windows/                     # Aplicativo Windows (.NET 8, WinForms, C#)
│   ├── PhoneWebcamTracker.csproj
│   ├── Program.cs / MainForm.cs           # UI com abas Câmera / Configurações
│   ├── CameraReceiver.cs                  # TCP client (framing do protocolo)
│   ├── OverlayRenderer.cs                 # Sobreposição de pontos de mãos/rosto
│   ├── ObsClient.cs                       # Cliente obs-websocket v5
│   ├── VirtualCameraService.cs            # Servidor HTTP local (página para a fonte OBS)
│   ├── GestureActions.cs                  # Ações de sistema (teclas de mídia, cursor)
│   └── assets/overlay.html                # Página carregada pela fonte browser do OBS
├── docs/
│   ├── BUILD.md                            # Instruções de compilação manual
│   └── PROTOCOL.md                         # Protocolo de comunicação TCP
└── releases/
    ├── app-release.apk                     # APK para o Galaxy M2
    ├── PhoneWebcamTracker.exe              # Executável Windows
    └── assets/overlay.html                 # Recurso necessário pelo EXE
```

## Compilação

Os artefatos prontos estão em `releases/`. Para compilá-los novamente, veja
**[docs/BUILD.md](docs/BUILD.md)** (passo a passo para Android e Windows).

## Licença

MIT — veja [LICENSE](LICENSE). Os modelos MediaPipe são do Google e distribuídos
sob a licença Apache 2.0.
