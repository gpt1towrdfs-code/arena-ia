# Protocolo — VR Mobile Bridge

TCP puro, mesmo socket nas duas direções. O **PC escuta**, o **celular conecta**.

- Porta padrão: **8765**
- PC → celular: **binário** (frames JPEG)
- celular → PC: **texto** (linhas JSON)

## 1. Handshake

```
celular:  VRMB1 <PIN>\n            (ex: "VRMB1 1234\n")
PC:       OK\n                     aceito
PC:       ERR pin\n                PIN errado -> conexão fechada
```

Timeout de leitura no handshake: 10 s. O PIN é gerado aleatoriamente pelo PC e mostrado no
painel; "Novo PIN" derruba as sessões abertas.

## 2. Frames (PC → celular)

```
[uint32 tamanho, big-endian][bytes do JPEG]
```

- Limite aceito pelo app Android: 32 MB por quadro (proteção contra lixo no socket).
- O PC descarta quadros quando o celular está lento (fila de 2) — prioriza latência.
- Resolução e qualidade JPEG são ajustáveis no painel (padrão 1280 px, qualidade 60).

## 3. Entrada (celular → PC)

Uma linha JSON por mensagem:

```json
{"type":"pose","pose":{"yaw":12.4,"pitch":-3.1,"roll":0.2,"pinch":false}}
{"type":"cmd","action":"click","value":0}
{"type":"cmd","action":"down","value":0}
{"type":"cmd","action":"up","value":0}
{"type":"cmd","action":"scroll","value":2}
{"type":"cmd","action":"escape","value":0}
```

| Ação | Efeito no PC |
|---|---|
| `pose` | Se "controle pelo mouse" estiver ligado, a variação de yaw/pitch move o cursor |
| `click` / `down` / `up` | Botão esquerdo do mouse |
| `scroll` | Roda do mouse (valor × 120) |
| `escape` | Tecla ESC (aborta fullscreen de muitos jogos) |

O celular envia pose no máximo a cada 33 ms (~30 Hz).

## Compatibilidade

O `windows/stream.go` tem o parser completo e é testado por loopback (handshake, PIN errado,
framing, comandos, queda de conexão e troca de PIN). O `net/BridgeClient.java` implementa o
mesmo contrato no lado Android.
