# VR Mobile Bridge

Ambiente VR leve para Android + ponte de imagem para Windows. **Sem root, sem Xposed, sem permissões especiais.**
O app de PC abre em **janela nativa** — não abre navegador, não instala driver, não pede administrador.

| Arquivo | O que é |
|---|---|
| `VRMobileBridge_v1.1.2.apk` | App do celular (Android 7.0+, ~42 KB) |
| `VRMobileBridge_v1.1.2.exe` | App do PC (Windows 8/10/11 x64, ~3 MB, janela nativa) |
| `VRMobileBridge_v1.1.2.xz` | Pacote com APK + EXE + código-fonte |

![Janela do app de PC](docs/pc-window.png)

**v1.1.0:** interface do PC virou janela nativa (antes abria no navegador) e conexão
por **cabo USB** além do Wi-Fi.
**v1.1.1:** abrir o `.exe` de novo não dá mais "porta 8765 em uso" — o app percebe que já está
aberto e traz a janela existente para a frente.
**v1.1.2:** corrige o ambiente VR que aparecia **torto/inclinado** no celular (faltava girar o
referencial do giroscópio para o modo paisagem) e a grade agora mostra o **nome dos apps**.

---

## ⚠️ Leia primeiro: o que esta versão faz de verdade

Não vou vender o que não existe. A especificação original pedia três coisas que **não** estão aqui:

| Pedido | Situação real |
|---|---|
| SteamVR/Roblox VR detectarem o celular como headset | ❌ **Não implementado.** Exige driver nativo OpenVR (DLL em C++ + `driver.vrdrivermanifest`) validado com hardware. Sem isso, o PC só transmite a tela. |
| Abrir qualquer app numa janela VR e controlá-lo pelas mãos | ⚠️ **Parcial.** O app aparece via espelhamento (MediaProjection); toque sintético dentro da janela exigiria serviço de acessibilidade. |
| Rastreamento de mãos com articulações | ⚠️ **Heurístico:** segmentação de pele + gesto de pinça (posição + clique). Não são 21 pontos. |

O que **está funcionando**:

- ✅ Ambiente VR estéreo (dois olhos, correção de lente em shader) — óculos de papelão/plástico
- ✅ Rastreamento de cabeça pelo giroscópio
- ✅ Grade 3D com todos os apps instalados, com ícones reais, rolagem e abertura
- ✅ Cursor por mão no ar (câmera) com botão ligar/desligar + toque na tela como alternativa
- ✅ Pinça: clicar, arrastar, rolar, mover e redimensionar janelas
- ✅ Janela flutuante com minimizar, tela cheia e mover
- ✅ Player VR: tela plana, 180°, 360° e estéreo lado a lado
- ✅ Espelhamento da tela do celular dentro do VR
- ✅ Modo receptor: PC → celular em tempo real, devolvendo pose da cabeça e gestos
- ✅ **PC: janela nativa Win32**, captura GDI, JPEG sobre TCP, pareamento por PIN, estatísticas ao vivo, log embutido
- ✅ **Conexão por cabo USB** (adb reverse ou compartilhamento de rede USB)

---

## 1. Requisitos

**Celular:** Android 7.0+, câmera frontal (para as mãos, opcional), giroscópio (opcional), óculos VR (opcional).

**PC:** Windows 8/10/11 x64, ~30 MB de RAM. Nada de driver ou admin.

**Cabo USB (opcional):** depuração USB ligada no celular + `adb.exe` (do Android SDK platform-tools).
O app procura o adb ao lado do `.exe`, no `PATH` e nas pastas padrão do Android SDK.

---

## 2. Instalar o APK

1. Baixe `VRMobileBridge_v1.1.2.apk` na aba **Releases**.
2. Toque no arquivo e confirme a instalação (permita "fontes desconhecidas" para o app de arquivos).
3. Abra **VR Mobile Bridge**.

O APK é assinado com chave de desenvolvimento; o Play Protect pode pedir confirmação.

---

## 3. Abrir o app do PC

Dê dois cliques em `VRMobileBridge_v1.1.2.exe`. Abre **direto a janela do programa**:

- **Status** e **PIN** de 4 dígitos
- **IP na rede** (o que você digita no celular no modo Wi-Fi)
- **Conexão por cabo USB** com o botão *Ativar USB (adb reverse)*
- **Desempenho**: FPS, qualidade JPEG e largura do vídeo, com botões − / +
- **Cabeça/mão do celular controla o mouse do PC** (marcado por padrão)
- Log de conexões e estatísticas ao vivo
- Atalhos de teclado: **N** novo PIN · **U** USB · **M** mouse do PC · **W/S** FPS · **L** pasta do log · **Esc** sair

Se o Windows exibir aviso de "Windows protegeu o PC":
**Mais informações → Executar assim mesmo**. Se o arquivo veio da internet e o Windows bloquear:
clique com o botão direito no `.exе` → **Propriedades** → marque **Desbloquear** → Aplicar.

---

## 4. Conectar por Wi-Fi

1. No PC: anote o **IP** e o **PIN** da janela.
2. No celular: **Receptor (PC)** → digite IP e PIN → **Conectar por Wi-Fi**.

Mesma rede, firewall liberado em rede **privada**. Porta TCP **8765**.

---

## 5. Conectar por cabo USB

Dois caminhos — escolha um:

### A) adb reverse (recomendado: sem gastar Wi-Fi)

1. No celular: **Opções do desenvolvedor → Depuração USB** ligada.
2. Conecte o cabo e **aceite** o aviso "Permitir depuração USB" no celular.
3. No PC, clique em **Ativar USB (adb reverse)**. O status muda para
   `● ativo — use 127.0.0.1 no celular`.
4. No celular: **Receptor (PC) → Conectar por cabo USB** (ele usa `127.0.0.1`).

O equivalente na mão, se preferir terminal:

```
adb reverse tcp:8765 tcp:8765
```

Sem `adb` no PC? Baixe o *platform-tools* do Android SDK, ou use o caminho B.

### B) Compartilhamento de rede por USB (sem adb)

1. Celular: **Configurações → Rede e internet → Hotspot e compartilhamento →
   Compartilhamento de rede por USB**.
2. O Windows cria um adaptador de rede novo (normalmente `192.168.42.x`).
3. Na janela do app o IP aparece como **USB: 192.168.42.…** — digite esse IP no celular
   e conecte normalmente.

Latência tende a ser menor que Wi-Fi e não depende do roteador.

---

## 6. Usar o mapeamento de mãos

1. No ambiente VR, toque em **MÃOS: OFF** → vira **MÃOS: ON** (a câmera liga).
2. Mostre a mão para a câmera a ~30–60 cm, com fundo que não seja da cor da pele.
3. O cursor amarelo segue a mão. **Pinça** = fechar a mão (a área de pele cai ~40%) → clique.
4. Segure a pinça e mova para arrastar janelas, rolar a grade ou redimensionar (canto inferior direito).

Sem mãos? Toque na tela: o dedo vira o cursor e o toque é a pinça.

---

## 7. Vídeo VR

**VÍDEO VR** → escolha o arquivo → o botão **◐** na borda alterna
**tela plana → 180° → 360° → estéreo lado a lado**; **⤢** é tela cheia; **—** minimiza; **X** fecha.

Para 360°, use arquivos equiretangulares. Estéreo espera par esquerda/direita na mesma imagem.

---

## 8. Solução de problemas

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Windows não abre o `.exe` | Bloqueio de arquivo baixado / SmartScreen | Botão direito → Propriedades → **Desbloquear**; ou "Executar assim mesmo" |
| Abri o `.exe` duas vezes | Cada instância tenta a mesma porta | Na v1.1.1 em diante o segundo abre só a janela que já existe |
| "Não foi possível abrir a porta 8765" | Outra instância do app aberta | Feche a outra janela e abra de novo |
| "adb ausente — use o tethering USB" | `adb.exe` não encontrado | Baixe platform-tools ou use o caminho B do USB |
| "celular não autorizado" | Depuração USB não aceita | Desbloqueie o celular e aceite o aviso de depuração |
| Celular não conecta por Wi-Fi | Redes diferentes / firewall / rede pública | Mesmo Wi-Fi; libere o `.exe`; marque a rede como privada |
| "PIN recusado pelo PC" | PIN errado ou você clicou em *Novo PIN* | Veja o PIN atual na janela do PC |
| Vídeo travando | Wi-Fi fraco ou bitrate alto | Reduza FPS (20), qualidade (40) e largura (960) na janela |
| Mãos não detectam | Fundo da cor da pele, pouca luz, lente suja | Limpe a lente, mude o fundo, use o toque |
| Espelhamento pede permissão sempre | Exigência do Android (MediaProjection) | Aceite a cada sessão |
| Tela preta no VR | Sensor travado | Gire o aparelho e reabra o ambiente |

Log do PC: **Abrir pasta do log** na janela, ou `%APPDATA%\VRMobileBridge\log.txt`.

---

## 9. Compilar do código

```bash
# Windows (EXE) — cross-compile de Linux/macOS com Go 1.22+
cd windows && ~/go/bin/rsrc -arch amd64 -ico icon.ico -manifest app.manifest -o rsrc.syso
GOOS=windows GOARCH=amd64 CGO_ENABLED=0 \
  go build -trimpath -ldflags "-s -w -H=windowsgui" -o ../dist/VRMobileBridge.exe .

# Android (APK) — JDK 17+ e Android SDK 34
cd android && gradle assembleRelease
```

Ou `./build.sh 1.1.0` na raiz, que faz os dois e monta o `.xz`.

O app Android não tem **nenhuma dependência externa** (nem AndroidX): OpenGL ES 2.0 puro,
Camera2 puro, MediaPlayer puro — é o que mantém o APK em 42 KB.

---

## 10. Estrutura

```
android/                      App Android (Java, Gradle, zero dependências)
  app/src/main/java/com/vrmobilebridge/
    MainActivity.java         Menu: VR, vídeo, espelhar, receptor (Wi-Fi e USB)
    vr/VRActivity.java        Ambiente VR: grade, janelas, gestos, vídeo, receptor
    vr/SceneRenderer.java     Render estéreo + distorção de lente (GLES 2.0)
    vr/Panel.java             Retângulo 3D da cena
    gl/GlUtil.java            Shaders, texturas, framebuffer
    gl/TextFactory.java       Texto/ícones -> textura
    hands/HandTracker.java    Camera2 + segmentação de pele + pinça
    net/BridgeClient.java     Cliente TCP do app de PC
    apps/AppCatalog.java      Lista de apps instalados
windows/                      App Windows (Go puro + Win32 via syscall)
  main.go                     Entrada e loop de captura
  gui_windows.go              Janela nativa: status, PIN, USB, desempenho, log
  capture_windows.go          Captura GDI (BitBlt + GetDIBits)
  stream.go                   Servidor TCP, pareamento, frames, comandos
  input_windows.go            Injeção de mouse/teclado
  icon.ico / app.manifest     Ícone e manifesto (DPI, versão)
docs/PROTOCOL.md              Protocolo de rede entre os dois apps
build.sh                      Build completo + empacotamento
```

---

## 11. O que foi testado (e o que não foi)

**Testado de fato:**
- Compilação do APK e do EXE, APK válido (`aapt badging`)
- EXE executado em Windows emulado (Wine + Xvfb), com um gerenciador de janelas:
  - janela nativa abre, desenha e **se atualiza continuamente** (~2,5 atualizações/s)
  - botões respondem a clique: *Novo PIN* troca o PIN e registra no log, a caixa
    "cabeça/mão do celular controla o mouse" liga/desliga, *Ativar USB* executa o
    `adb reverse` (e explica o que fazer quando o `adb` não está instalado)
  - status muda para **1 celular conectado** (verde) e as estatísticas sobem ao vivo
- Protocolo ponta a ponta contra o EXE real: handshake com PIN correto (`OK`) e com PIN
  errado (`ERR pin`), quadros JPEG reais da tela a ~29 fps (1280×800, ~50 KB por quadro),
  231 quadros em 8 s; comandos de pose chegando ao PC
- Teste de loopback do protocolo (handshake, framing, comandos, queda de conexão, troca de PIN)

**Não testado:** aparelho Android real (o ambiente de build não tem Android nem KVM) e
Windows real. O primeiro teste em hardware é seu — ajustes finos podem ser necessários.

Se a janela do PC ficar preta ou não atualizar na sua máquina, rode com
`set VRMB_NOCAP=1` antes de abrir o `.exe`: isso desliga a captura de tela e ajuda a
isolar o problema (a janela continua funcionando).

## 12. Licença

MIT. Projeto experimental de VR "faça você mesmo". O modo receptor move o mouse do seu PC
a partir do celular — use com consciência.
