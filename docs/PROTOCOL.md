# Protocolo de Comunicação Android ↔ Windows

Aplicação: stream de vídeo (MJPEG) + dados de rastreamento (JSON) de um **servidor
TCP** rodando no celular para um **cliente TCP** rodando no computador Windows.

## Transporte — SOMENTE USB (via ADB)

- **Link**: exclusivamente **cabo USB** com **Depuração USB** (adb). O PC cria
  o túnel `adb reverse tcp:8765 tcp:8765`: o Windows conecta em `127.0.0.1:8765`
  e o adb encaminha pelo cabo até `127.0.0.1:8765` do celular. **Wi-Fi e
  Bluetooth não são usados** — latência mínima para a imagem (MJPEG) e para as
  mensagens/dados.
- **Blindagem**: o servidor Android escuta **apenas em loopback** (127.0.0.1) —
  inalcançável por qualquer rede; o Windows só aceita alvos loopback (qualquer
  IP direto é recusado em `CameraReceiver`).
- **Porta**: `8765` (ajustável no app Windows; o celular escuta nessa porta)
- **Requisitos**: cabo USB + **Depuração USB** ativa no celular + PC autorizado
  (pop-up "Permitir" na primeira vez) + `adb.exe` (pasta `platform-tools` junto
  do EXE ou no PATH).
- Um `hello` (JSON) é enviado logo após a conexão para sincronizar a
  configuração de rastreamento/mapeamento de gestos.

## Enquadramento (framing)

Cada mensagem é:

```
[4 bytes grande-endian]  [payload]
```

- Os 4 primeiros bytes (big-endian, ordem decrescente) indicam o **número de bytes**
  do payload seguinte.
- O payload pode ser um **JPEG** (quadro de vídeo) ou um **JSON** (dados de rastreamento/gestos/configuração).

## Mensagens JSON

### `hello` — mensagem inicial (celular → Windows)
Enviada uma vez quando o Windows conecta.

```json
{
  "type": "hello",
  "app": "PhoneWebcamTracker",
  "config": {
    "handsEnabled": true,
    "faceEnabled": true,
    "gestures": {
      "ThumbUp": "volume_up",
      "ThumbDown": "volume_down",
      "OK": "mute_toggle",
      "Fist": "play_pause",
      "Point": "cursor_move",
      "OpenPalm": "none",
      "V": "none",
      "FaceDetected": "none",
      "MouthOpen": "none"
    }
  }
}
```

`config` é a configuração persistida no celular (mesma da aba *Configurações*).

### `landmarks` — pontos de referência (celular → Windows)
Enviada periodicamente (camada sobreposta em alta taxa de atualização) contendo os
pontos normalizados.

```json
{
  "type": "landmarks",
  "hands": [
    [[0.51, 0.32, -0.4], ...]   // 21 pontos da primeira mão (x, y, z normalizados)
  ],
  "face": [
    [[0.50, 0.45, -0.3], ...]   // 468 pontos do rosto (x, y, z normalizados)
  ]
}
```

- `hands`: até 2 entradas (máximo 2 mãos), cada uma com **21 pontos** (total máximo **42**).
- `face`: até 1 entrada com **468 pontos**.
- `x`/`y`: normalizados para o intervalo `[0,1]` (canto superior-esquerdo = 0,0);
  `z`: profundidade relativa.
- O `hands`/`face` vazio (`[]`) indica que nada foi detectado naquele quadro.

### `gesture` — gesto detectado (celular → Windows)
Enviada quando um gesto é classificado.

```json
{
  "type": "gesture",
  "gesture": "ThumbUp",
  "hand": 0,
  "x": 0.51,
  "y": 0.32
}
```

- `gesture`: um dos gestos configurados (`ThumbUp`, `ThumbDown`, `Fist`, `OpenPalm`,
  `Point`, `V`, `OK`, `FaceDetected`, `MouthOpen`).
- `hand`: índice da mão (0 ou 1); para gestos faciais, omitido/0.
- `x`/`y`: posição normalizada do gesto (para controle de cursor).

O Windows traduz o `gesture` → **ação** usando o mapeamento recebido no `hello`
(por exemplo, `ThumbUp` → `volume_up`).

## Quadros de vídeo (MJPEG)

- Payloads que **não** começam com `{` são **JPEG** (quadros da câmera).
- São enviados na taxa de captura da câmera (contínua) e alimentam o fonte *browser*
  do OBS.
- A coluna *Orientação* da imagem é aplicada embutindo `EXIF` `Orientation` no JPEG,
  para que o OBS/browser não a deixe girada.

## Resumo rápido

| Direção | Tipo | Conteúdo |
|---|---|---|
| Celular → Windows | JPEG | Quadro de vídeo |
| Celular → Windows | JSON `hello` | Configuração + mapeamento de gestos |
| Celular → Windows | JSON `landmarks` | Pontos normalizados de mãos (≤42) e rosto (468) |
| Celular → Windows | JSON `gesture` | Gesto detectado + posição |
