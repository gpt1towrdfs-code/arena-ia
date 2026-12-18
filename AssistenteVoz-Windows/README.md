# Assistente de Voz (Janvis) — Windows

Assistente de voz que controla o computador pela fala. Você diz:

> **“Jarvis, abrir arena”**

E ele responde, com a voz do Jarvis:

> **“Sim senhor, estou abrindo o aplicativo Arena.”**

…e abre o programa. Durante o caminho, um **pop-up no topo da tela** mostra o
status (ouvindo → processando → executando → falando).

---

## Novidades da v3

| Recurso | Como funciona |
|---|---|
| **Chave de API de IA** | Aba *Inteligência* → cole a chave (OpenAI, Groq, OpenRouter, Gemini ou qualquer endpoint compatível com OpenAI). Com a chave, o comando falado vira **ação** pela IA — muito mais preciso do que os padrões de texto. |
| **Palavra de ativação “Jarvis”** | Em escuta contínua, o assistente só reage depois de ouvir “Jarvis”. Sem chave de API, ele ainda entende por regras (“abrir X”, “timer de 10 minutos”, “aumentar o volume”… |
| **Voz do Jarvis** | Edge TTS (voz `pt-BR-AntonioNeural`), com a voz da OpenAI e a voz do Windows (SAPI) como reserva offline. |
| **Indicador no topo da tela** | Pop-up always-on-top, no topo central (ou direito), com o círculo do Jarvis e o status. |
| **Hotkey global** | `Ctrl+Alt+J` (configurável) — funciona mesmo com o jogo em foco. |
| **Ferramentas** | Abrir app, abrir site, abrir pasta, mídia (play/pause/próxima), volume, captura de tela, timer, responder e encerrar app. |
| **AudioBridge** | Opcional: manda a voz do Jarvis para o celular (fone) usando o app Android do AudioBridge. |

---

## Como usar

1. Instale o `SetupAssistenteVoz.3.exe` (o instalador remove a versão antiga sozinho).
2. Abra o **Assistente de Voz**. Ele já começa a escutar.
3. Abra a aba **Inteligência** e cole a sua **chave de API** → *Salvar* → *Testar conexão*.
   - Sem chave, o assistente funciona em **modo regras** (comandos básicos).
4. Fale: **“Jarvis, abrir arena”**.

### Onde fica a configuração
`%APPDATA%\AssistenteVoz\config.json` (a chave de API **nunca** vai para o Git).
Também é possível usar a variável de ambiente `ASSISTENTEVOZ_API_KEY`.

### Atalhos (nomes falados)
Na aba **Atalhos** você cadastra `nome falado → aplicativo/caminho/site`.
Por exemplo: `arena → C:\Program Files\Arena\Arena.exe`.
Os nomes já vêm prontos: `arena`, `youtube`, `google`, `github`, `spotify`, `chrome`,
`notepad`, `calculator`, `explorer`, `terminal`.

O Jarvis procura o programa nesta ordem: caminho configurado → executável
conhecido do Windows → atalho do Menu Iniciar → protocolo do app (`arena://`)
→ site equivalente (e avisa que abriu o site).

---

## Ferramentas disponíveis

| Ferramenta | Exemplo de comando |
|---|---|
| `abrir_app` | “Jarvis, abrir arena” |
| `abrir_site` | “abrir o site youtube” |
| `abrir_pasta` | “abrir a pasta documentos” |
| `controle_media` | “pausar a música”, “próxima faixa” |
| `controle_volume` | “aumentar o volume”, “silenciar” |
| `capturar_tela` | “capturar a tela” |
| `criar_timer` | “criar um timer de 10 minutos” |
| `responder` | “qual a capital da França?” (precisa da chave de IA) |
| `encerrar_app` | “fechar o chrome” |
| `executar_comando` | “executar ipconfig” (desativado por padrão, ative na aba *Ferramentas*) |

---

## Como foi feito

```
AssistenteVoz-Windows/
├── app.py                  # interface (Tkinter): Painel, Inteligência, Ferramentas...
├── AssistenteVoz.iss       # instalador (Inno Setup 6)
├── requirements.txt
├── assistant/
│   ├── config.py           # preferências + chave de API (fora do Git)
│   ├── mic.py              # microfone + VAD (detecção de voz)
│   ├── stt.py              # transcrição: Whisper (IA) / Google / Vosk
│   ├── rules.py            # interpretador por regras (sem chave de API)
│   ├── llm.py              # interpretador com IA (JSON estrito)
│   ├── tts.py              # voz do Jarvis (Edge TTS / OpenAI / SAPI)
│   ├── tools.py            # as ferramentas executáveis
│   ├── overlay.py          # indicador do topo da tela
│   ├── hotkey.py           # hotkey global
│   ├── audiobridge.py      # integração com o AudioBridge (Android)
│   └── core.py             # ciclo: palavra de ativação → comando → ferramenta → fala
└── tests/                  # testes (python -m unittest discover -s tests)
```

## Rodar sem instalar

```bash
pip install -r requirements.txt
python app.py
```

## Gerar o instalador

```bash
python -m pip install -r requirements.txt
pyinstaller --noconsole --onefile --name AssistenteVoz app.py
# compilar o AssistenteVoz.iss com o Inno Setup 6
```

O workflow `.github/workflows/assistentevoz-windows.yml` faz isso sozinho a
cada push e publica o `SetupAssistenteVoz.3.exe` na aba *Releases*.
