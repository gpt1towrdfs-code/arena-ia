# VR Mobile Bridge

Ambiente VR leve para Android + ponte de imagem para Windows. **Sem root, sem Xposed, sem módulo,
sem permissões especiais.** Você instala o APK, abre e usa.

| Arquivo | O que é |
|---|---|
| `VRMobileBridge_v1.0.0.apk` | App do celular (Android 7.0+, ~42 KB) |
| `VRMobileBridge_v1.0.0.exe` | App do PC (Windows 8+, ~6 MB, roda em segundo plano) |
| `VRMobileBridge_v1.0.0.xz` | Pacote com APK + EXE + código-fonte completo |

---

## ⚠️ Leia primeiro: o que esta versão faz de verdade

Não vou vender o que não existe. A especificação pedia três coisas que **não** estão nesta versão,
e é justo dizer antes de você instalar:

| Pedido da especificação | Situação real em v1.0.0 |
|---|---|
| App detectado pelo SteamVR/OpenVR como headset (tipo Quest) | ❌ **Não implementado.** Isso exige um *driver* nativo OpenVR (DLL em C++ + `driver.vrdrivermanifest`) e validação com hardware real. Sem isso, SteamVR e Roblox VR **não** reconhecem o celular como óculos. |
| Abrir qualquer app numa janela VR e controlá-lo com as mãos | ⚠️ **Parcial.** O app aparece na janela VR via espelhamento de tela (MediaProjection), mas o toque sintético dentro da janela exigiria serviço de acessibilidade — o que contraria "sem permissões especiais". Nesta versão, você interage pelo próprio celular. |
| Rastreamento de mãos com articulações | ⚠️ **Heurístico.** Uso segmentação de pele + acompanhamento de blob (sem MediaPipe/redes neurais), então tenho posição da mão e gesto de pinça — não 21 pontos articulados. |

O que **está implementado e funcionando**:

- ✅ Ambiente VR estéreo (dois olhos, correção de lente em shader, funciona em óculos de papelão/plástico)
- ✅ Rastreamento de cabeça pelo giroscópio (giro do celular olha ao redor)
- ✅ Grade 3D com **todos os apps instalados**, com ícones reais, rolagem e abertura
- ✅ Cursor por mão no ar (câmera) **com botão para ligar/desligar**, e toque na tela como alternativa
- ✅ Gesto de pinça: clicar, arrastar, rolar, redimensionar e mover janelas
- ✅ Janela flutuante com mover, redimensionar, minimizar, tela cheia
- ✅ Player de vídeo VR: tela plana, 180°, 360° e estéreo lado a lado, com controles na borda
- ✅ Espelhamento da tela do celular dentro da janela VR
- ✅ Modo receptor: recebe a imagem do PC em tempo real e devolve pose da cabeça + gestos
- ✅ App Windows: captura de tela via GDI, JPEG sobre TCP, pareamento por PIN, painel de status

---

## 1. Requisitos

**Celular**
- Android 7.0 (API 24) ou superior
- Câmera frontal (para as mãos; opcional — sem ela, use o toque)
- Giroscópio (para rastrear a cabeça; opcional)
- Óculos VR de papelão/plástico (opcional — o app funciona sem)

**PC**
- Windows 8, 10 ou 11 (x64)
- Mesma rede Wi-Fi/LAN do celular
- ~30 MB de RAM. Não instala driver, não pede administrador

---

## 2. Instalar o APK

1. Baixe `VRMobileBridge_v1.0.0.apk` na aba **Releases**.
2. No celular, toque no arquivo. Se aparecer "instalação de fontes desconhecidas",
   permita para o app de arquivos/navegador (Ajustes → Segurança → Instalar apps desconhecidos).
3. Abra **VR Mobile Bridge**.
4. O APK é assinado com chave de desenvolvimento. Se o Play Protect reclamar,
   escolha "instalar mesmo assim" — é normal em APK fora da loja.

Instalação em 1 clique: não há configuração inicial obrigatória. O botão **MÃOS** dentro do VR
pede a permissão de câmera na primeira vez; o resto funciona sem permissão nenhuma.

---

## 3. Parear com o PC

1. No PC, dê dois cliques em `VRMobileBridge_v1.0.0.exe`.
   Ele abre o painel no navegador (`http://127.0.0.1:8730`) e mostra **IP** e **PIN de 4 dígitos**.
2. No celular: abra o app → seção **Receptor (PC)** → digite o IP e o PIN → **Conectar**.
3. A imagem do PC aparece na janela VR em segundos. O status muda para "conectado".

Detalhes:
- Porta TCP usada: **8765** (o painel do PC usa a 8730, só local).
- Se o Windows perguntar sobre firewall na primeira execução, **permita em rede privada**.
- Se o celular não conectar, confirme que os dois estão na mesma rede e que o PC não está
  em rede marcada como "pública" no Windows.
- **Cabeça controla o mouse do PC**: ligado por padrão no painel; dá para desligar no checkbox.

---

## 4. Usar o mapeamento de mãos

1. Dentro do ambiente VR, clique em **MÃOS: OFF** → vira **MÃOS: ON** e a câmera liga.
2. Aponte a mão para a câmera, a ~30–60 cm, com fundo que **não** seja da cor da sua pele
   (parede clara, mesa, roupa escura funcionam melhor).
3. O cursor amarelo segue a mão.
4. **Pinça** = feche a mão (a área de pele detectada cai ~40%). Isso dispara o clique.
5. Segure a pinça e mova para **arrastar** janelas, **rolar** a grade de apps ou
   pegar o canto inferior direito de uma janela para **redimensionar**.

Sem mãos? Toque na tela: o cursor aparece no dedo e o toque = pinça. Funciona sempre.

---

## 5. Vídeo VR

1. **VÍDEO VR** → escolha um arquivo (o Android usa o seletor de documentos, sem permissão extra).
2. O botão **◐** na borda da janela alterna: **tela plana → 180° → 360° → estéreo lado a lado**.
3. **⤢** coloca em tela cheia imersiva; **—** minimiza; **X** fecha.

Para vídeo 360°, use arquivos equiretangulares (projeção "360" padrão do YouTube/Insta360).
Estéreo lado a lado espera o par esquerda/direita na mesma imagem.

---

## 6. Solução de problemas

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| "PIN recusado pelo PC" | PIN digitado errado ou você clicou em "Novo PIN" | Veja o PIN atual no painel do PC e digite de novo |
| Celular não conecta | Redes diferentes, firewall ou rede "pública" | Mesmo Wi-Fi; libere o .exe no firewall; marque a rede como privada |
| Imagem do PC travando | Wi-Fi fraco ou bitrate alto | No painel, reduza FPS (20) ou qualidade (40) e largura (960) |
| Mãos não detectam | Fundo da cor da pele, pouca luz, câmera suja | Limpe a lente, mude o fundo, aumente a luz — ou use o toque |
| Cursor pulando | Heurística de pele instável | Aproxime a mão, evite contraluz |
| Espelhamento pede permissão toda vez | Comportamento do Android (MediaProjection) | É obrigatório pelo sistema; aceite a cada sessão |
| Vídeo não abre | Codec não suportado pelo celular | Teste outro arquivo (H.264/AAC é o mais seguro) |
| Tela preta no VR | Acelerômetro travado | Gire o aparelho uma vez e reabra o ambiente |

Log do PC: `%APPDATA%\VRMobileBridge\log.txt` (ou `%LOCALAPPDATA%`).

---

## 7. Compilar do código

```bash
# Windows (EXE) — cross-compile de qualquer Linux/macOS com Go 1.22+
cd windows && GOOS=windows GOARCH=amd64 CGO_ENABLED=0 \
  go build -trimpath -ldflags "-s -w -H=windowsgui" -o ../dist/VRMobileBridge.exe .

# Android (APK) — precisa JDK 17+ e Android SDK 34
cd android && ./gradlew assembleRelease
# APK em android/app/build/outputs/apk/release/app-release.apk
```

Ou simplesmente `./build.sh` na raiz, que faz os dois e monta o `.xz`.

O app Android **não tem nenhuma dependência externa** (nem AndroidX): OpenGL ES 2.0 puro,
Camera2 puro, MediaPlayer puro. É o que mantém o APK em 42 KB.

---

## 8. Estrutura do repositório

```
android/                      App Android (Java, Gradle, zero dependências)
  app/src/main/java/com/vrmobilebridge/
    MainActivity.java         Menu inicial
    vr/VRActivity.java        Ambiente VR: grade, janelas, gestos, vídeo, receptor
    vr/SceneRenderer.java     Render estéreo + distorção de lente (GLES 2.0)
    vr/Panel.java             Retângulo 3D da cena
    gl/GlUtil.java            Shaders, texturas, framebuffer
    gl/TextFactory.java       Texto/ícones -> textura
    hands/HandTracker.java    Câmera2 + segmentação de pele + pinça
    net/BridgeClient.java     Cliente TCP do app de PC
    apps/AppCatalog.java      Lista de apps instalados
windows/                      App Windows (Go, Go-SDK puro, Win32 via syscall)
  main.go                     Entrada, loop de captura
  capture_windows.go          Captura GDI (BitBlt + GetDIBits)
  stream.go                   Servidor TCP, pareamento, frames, comandos
  input_windows.go            Injeção de mouse/teclado
  ui.go                       Painel web local
docs/PROTOCOL.md              Protocolo de rede entre os dois apps
build.sh                      Build completo + empacotamento
```

---

## 9. Licença e aviso

MIT. É um projeto experimental de VR "faça você mesmo". Use com responsabilidade:
o modo receptor move o mouse do seu PC a partir do celular.

Feito para rodar em celular intermediário: render estéreo simples, sem filtros caros,
captura do PC só quando há celular conectado (0% de CPU ociosa).
