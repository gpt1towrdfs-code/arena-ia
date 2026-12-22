# Assistente de Voz (Janvis) — Windows — v5.2

Assistente de voz que controla o computador pela fala. Você diz:

> **“Jarvis, abrir arena”**

E ele responde, com a voz do Jarvis:

> **“Sim senhor, estou abrindo o aplicativo Arena.”**

…e abre o programa. Quando você **chama** o Jarvis, um **pop-up no topo da
tela** mostra o status (ouvindo → processando → executando → falando) e some
sozinho depois da resposta.

---

## Novidades da v5.2 — WhatsApp, Instagram e TikTok de verdade

### 1. A ponte do navegador (o que faltava)

Até a v5.1 o app **não conseguia** ver as mensagens do WhatsApp, Instagram e
TikTok: ele só sabia ler o Gmail (IMAP) e o YouTube (RSS). Para os outros
canais existia só um gancho para programas externos — e como nada externo
existia, nada acontecia. Agora o app traz a **ponte** pronta:

| Passo | O que fazer |
|---|---|
| 1 | Abra `chrome://extensions` (ou `edge://extensions`) |
| 2 | Ligue o **Modo do desenvolvedor** |
| 3 | **Carregue a extensão sem compactação** e escolha a pasta `ponte` do programa |
| 4 | Abra o WhatsApp Web / Instagram / TikTok normalmente |

A aba **Notificações** mostra o estado da ponte a todo momento:

- 🟢 **Ponte conectada** —_channels ativos, recados chegando;
- 🟡 **Ponte sem resposta** — a extensão não está instalada ou o app está fechado;
- o botão **🧪 Testar recado** simula uma mensagem para você ver o fluxo inteiro
  funcionando (Jarvis falando + recado na lista) antes de depender do navegador.

A ponte **não pede senha, token nem conta de desenvolvedor** — é uma extensão
local que conversa apenas com `http://127.0.0.1:8765` (o próprio assistente).
As respostas que o Jarvis dita voltam pelo mesmo caminho e são enviadas
direto na conversa que já está aberta.

### 2. Modelo do Groq corrigido

O Groq **descontinuou** o `llama-3.3-70b-versatile` em 16/08/2026 — era o
modelo padrão do app, e por isso dava o erro *"o modelo não existe em Groq"*.
Agora o padrão é o `openai/gpt-oss-120b` (com `gpt-oss-20b` de reserva), e há
o botão **📋 Listar modelos**, que pergunta ao provedor quais modelos ele
serve hoje e deixa você escolher com um clique.

---

## Novidades da v5.1 — chave de API mais fácil

- **Detecta o provedor sozinho**: cole a chave e o app escolhe o provedor certo
  (`gsk_` → Groq, `sk-or-` → OpenRouter, `AIza` → Gemini, `sk-` → OpenAI) e
  preenche a URL base e o modelo.
- **Diagnóstico claro**: o botão *Testar conexão* agora diz **exatamente** o que
  está errado — chave recusada, chave incompleta, modelo inexistente, limite de
  uso, sem permissão — em vez de falhar em silêncio.
- **Chave pela metade**: o app avisa quando o tamanho da chave não bate com o do
  provedor (a do Groq tem 52 caracteres).

---

## Novidades da v5

### 0. Todas as funcionalidades do app original, de volta

A v5 fecha a paridade com o **Assistente de Voz v2 original** (extraído e
auditado item a item). Tudo o que o app antigo fazia, o Jarvis faz:

| Recurso do app original | Como funciona na v5 |
|---|---|
| **Índice de programas e arquivos** | Varrer Menu Iniciar, Área de Trabalho, Registro, Downloads e Documentos. A aba **Programas** mostra a lista e o botão *Atualizar índice*. |
| **Busca difusa** | “abra o aplicativo da lixeira” → *lixeira*; “you tube” → *YouTube*; “roblox” → *Roblox Player*. |
| **Abrir movendo o mouse** | Acha o ícone na tela, **move o mouse até ele** (movimento suave) e dá **duplo clique** — igual ao original. |
| **Fallback do Menu Iniciar** | Se o ícone não estiver visível: abre a busca do Menu Iniciar, digita o nome e confirma. |
| **Clique por voz** | “clicar em salvar”, “duplo clique na lixeira”, “clique direito no ícone”. |
| **OCR (Tesseract)** | Vem instalado: acha o texto na tela e clica em menus e botões. |
| **Pasta `modelos`** | Print recortado vira comando: `firefox.png` → “duplo clique no firefox”. |
| **Mover o mouse** | “mover o mouse para o botão salvar”. |
| **Transcrever a tela** | Lê o texto da tela, copia e fala em voz alta. |
| **Extrair arquivos** | “extrair tudo” descompacta `.zip` e `.7z`. |
| **Criar atalho** | “criar atalho para o chrome” → atalho na Área de Trabalho. |
| **Abrir configurações** | Abre as Configurações do Windows. |
| **Atualizar índice** | “atualizar índice”. |
| **Mute total (Alt+M)** | Silencia **captura, interpretação, mouse, clique, digitação e execução** — o app continua em segundo plano. |
| **Calibração de DPI** | Ajuste para Windows com ampliação (125%, 150%). |

### 1. YouTube conectado pelo e-mail

Na aba **Contas**, cadastre o serviço **YouTube** e informe **o e-mail usado
na sua conta do YouTube**. O Jarvis passa a avisar de:

- novos **comentários** nos seus vídeos;
- **respostas** aos seus comentários;
- **novos inscritos**.

Ele anuncia o tipo do recado, o nome de quem comentou e o canal:

> “Você recebeu uma notificação do YouTube de Maria Silva (Meu Canal):
> novo comentário. Deseja responder agora ou deixar um lembrete?”

> Para isso ele lê a mesma caixa do Gmail (senha de app) e filtra as
> notificações do YouTube. Se preferir o aviso de **vídeo novo**, cadastre o
> `@canal` no lugar do e-mail — o monitor passa a usar o feed RSS do canal.

---

## Novidades da v4

### 1. O pop-up só aparece quando você chama
No *Painel* → **Pop-up**: `ao_ativar` (padrão) ou `sempre`.
Em `ao_ativar` o indicador do topo da tela **só aparece** quando o Jarvis é
chamado (hotkey `Ctrl+Alt+J`, palavra de ativação, chegada de recado ou
lembrete) e se some depois de alguns segundos.

### 2. Funcionalidades de tela do app original
O *Assistente de Voz* original (v2) clicava na tela por voz. A v4 mantém
tudo isso:

| Recurso | Como usar |
|---|---|
| **Pasta `modelos`** | Coloque ali um print recortado (PNG) de um botão/ícone. O nome do arquivo vira o comando: `firefox.png` → “duplo clique no firefox”. O Jarvis procura o desenho na tela em várias escalas (funciona com DPI/zoom diferentes). |
| **OCR (Tesseract)** | Vem instalado. Encontra o **texto** na tela e clica — para menus e botões escritos. |
| **Automação de interface** | Acha botões e menus pelo nome, direto no programa em foco. |
| **Clique por voz** | “clicar em salvar”, “duplo clique na lixeira”, “clique direito no ícone”. |
| **Digitar** | “Jarvis, digitar meu nome” — digita no programa que estiver em foco. |
| **Atalhos de voz** | Atalho global que funciona entre jogos, no computador e em sites. |

Explicação completa dos modelos: `modelos/LEIA-ME.txt` (instalado junto).

### 3. Contas: cadastre as suas
Aba **Contas** → serviço + identificador (+ senha de app no Gmail).

| Serviço | Como monitora |
|---|---|
| **Gmail** | Polling real via IMAP (`imap.gmail.com`). Use a *senha de app* do Google. |
| **YouTube** | Feed RSS do canal: avisa sobre vídeos novos. |
| **WhatsApp / Instagram / TikTok** | Pela **ponte do navegador** (aba Notificações): instale a extensão da pasta `ponte` e o JARVIS avisa das mensagens não lidas — e envia as respostas que você ditar. |
| **Qualquer outro** | O mesmo: a ponte local entrega o recado no formato que você quiser. |

Formato do recado (JSON):

```json
{"servico": "whatsapp", "remetente": "Maria Silva",
 "texto": "Consegue me ligar depois?", "identificador": "+5511999998888"}
```

Também cadastre **contatos** (nome falado → pessoa): “mãe”, “pai”, “chefia”…
Assim o Jarvis sabe onde responder.

### 4. Recados: ele avisa e pergunta o que fazer
Quando chega mensagem, o Jarvis fala:

> “Você recebeu uma mensagem no WhatsApp de Maria Silva.
> Deseja responder agora ou deixar um lembrete?”

E você responde de viva voz:

| Você fala | O que acontece |
|---|---|
| “responder” | Ele pergunta o que escrever → você dita → abre a conversa com a mensagem já escrita. |
| “deixar um lembrete” | Ele pergunta “para quando?” → “daqui 2 horas” → cria o lembrete e avisa na hora. |
| “ler” | Ele lê a mensagem em voz alta. |
| “ignorar” | Deixa pra depois. |

### 5. Lembretes
“me lembra de falar com a Maria daqui 2 horas” → o Jarvis avisa na hora certa.
Horários em português: `daqui 20 minutos`, `em 2 horas`, `amanhã às 9`,
`hoje às 14:30`, `sexta às 10`.

### 6. Chave de API de IA (continua)
Aba *Inteligência* → chave (OpenAI, Groq, OpenRouter, Gemini ou qualquer
endpoint compatível com OpenAI). Com a chave, o comando falado vira **ação**
pela IA — é isso que deixa o assistente preciso. Sem chave, ele funciona por
regras. A chave fica em `%APPDATA%\AssistenteVoz\config.json` (fora do Git)
ou na variável `ASSISTENTEVOZ_API_KEY`.

---

## Como usar

1. Instale o `SetupAssistenteVoz.5.2.exe` (o instalador remove a versão antiga).
2. Abra o **Assistente de Voz** — ele já começa a escutar.
3. Aba **Inteligência** → cole a chave de API → *Salvar* → *Testar conexão*.
4. Aba **Contas** → cadastre Gmail (com senha de app), o YouTube (com o e-mail
   usado nele) e os contatos.
5. Aba **Programas** → *Atualizar índice* (o Jarvis também faz isso sozinho
   ao iniciar).
6. Fale: **“Jarvis, abrir arena”**.

> **Alt+M** silencia tudo na hora (sem fechar o app).

## Ferramentas disponíveis

| Ferramenta | Exemplo |
|---|---|
| `abrir_app` | “Jarvis, abrir arena” |
| `abrir_site` | “abrir o site youtube” |
| `abrir_pasta` | “abrir a pasta documentos” |
| `clicar_no_elemento` | “clicar em salvar”, “duplo clique no firefox” |
| `clicar_em_texto` | “clicar no texto salvar” |
| `digitar_texto` | “digitar hello world” |
| `controle_media` | “pausar a música”, “próxima faixa” |
| `controle_volume` | “aumentar o volume”, “silenciar” |
| `capturar_tela` | “capturar a tela” |
| `criar_lembrete` | “me lembra daqui 20 minutos” |
| `listar_lembretes` | “quais são os meus lembretes” |
| `abrir_conversa` | “manda mensagem pra minha mãe” |
| `responder_mensagem` | (automático no fluxo de recado) |
| `responder` | “qual a capital da França?” (precisa da chave de IA) |
| `encerrar_app` | “fechar o chrome” |
| `executar_comando` | “executar ipconfig” (desativado por padrão) |
| `executar_atalho` | “meu jogo”, “trabalho” (atalhos que você cadastra) |
| `abrir_programa` | “abra o roblox” (busca difusa no índice do computador) |
| `criar_atalho_windows` | “criar atalho para o chrome” |
| `abrir_configuracoes` | “abrir configurações” |
| `atualizar_indice` | “atualizar índice” |
| `transcrever_tela` | “transcrever a tela” |
| `extrair_arquivos` | “extrair tudo” |
| `mover_mouse` | “mover o mouse para o botão salvar” |
| `alternar_mute` | “silenciar o jarvis” (o atalho Alt+M faz o mesmo) |

---

## Como foi feito

```
AssistenteVoz-Windows/
├── app.py                  # interface (Tkinter): Painel | Inteligência | Ferramentas |
│                           #   Atalhos | Programas | Contas | Notificações | Registros
├── AssistenteVoz.iss       # instalador (Inno Setup 6)
├── modelos/LEIA-ME.txt     # como usar os prints de referência
├── requirements.txt
├── assistant/
│   ├── config.py           # preferências + chave de IA (fora do Git)
│   ├── mic.py              # microfone + VAD (detecção de voz)
│   ├── stt.py              # transcrição: Whisper (IA) / Google / Vosk
│   ├── rules.py            # interpretador por regras (sem chave de API)
│   ├── llm.py              # interpretador com IA (JSON estrito)
│   ├── tts.py              # voz do Jarvis (Edge TTS / OpenAI / SAPI)
│   ├── tools.py            # as ferramentas executáveis
│   ├── vision.py           # achar e clicar em elementos (modelos + OCR + UIA)
│   ├── accounts.py         # contas, contatos e links de conversa
│   ├── notify.py           # monitor de recados (Gmail IMAP, YouTube por e-mail ou
│   │                       #   RSS do canal, pasta e webhook local)
│   ├── index.py            # índice de programas e arquivos (busca difusa)
│   ├── reminders.py        # lembretes + interpretador de horário em pt-BR
│   ├── overlay.py          # indicador do topo da tela
│   ├── hotkey.py           # hotkey global
│   ├── audiobridge.py      # integração com o AudioBridge (Android)
│   └── core.py             # ciclo: ativação -> comando -> ferramenta -> fala
├── ponte/                  # extensao de navegador (WhatsApp/Instagram/TikTok)
│                           #   manifest.json | content.js | background.js | popup.html
└── tests/                  # 91 testes automatizados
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
cada push e publica o `SetupAssistenteVoz.4.exe` na aba *Releases*.
