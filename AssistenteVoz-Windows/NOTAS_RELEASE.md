## Assistente de Voz v5.2 (Janvis)

### WhatsApp, Instagram e TikTok agora funcionam de verdade

A v5.1 so monitorava o Gmail (IMAP) e o YouTube (RSS). Os outros canais
dependiam de um programa externo que nao existia — por isso nada acontecia.
Agora o programa traz a **ponte do navegador** pronta:

- **Extensao para Chrome/Edge** (pasta `ponte`): le as conversas nao lidas do
  WhatsApp Web, Instagram e TikTok e entrega o recado ao JARVIS, dizendo o
  canal e quem mandou.
- **Respostas voltam pelo mesmo caminho**: quando voce fala "responder" e dita
  o texto, a extensao escreve e envia na conversa que ja esta aberta.
- **Status visivel** na aba *Notificacoes*: "Ponte conectada" (verde) ou
  "Ponte sem resposta" (amarelo), com os botoes para abrir a pasta da ponte
  e simular um recado de teste.
- Sem senha, sem token, sem conta de desenvolvedor: a extensao conversa apenas
  com o assistente local (127.0.0.1:8765).

### Modelo do Groq corrigido

O Groq descontinuou o `llama-3.3-70b-versatile` (o modelo padrao do app) em
16/08/2026 — por isso o erro "o modelo nao existe em Groq". Agora o padrao e o
`openai/gpt-oss-120b` (reserva: `gpt-oss-20b`), e o botao **Listar modelos**
pergunta ao provedor o que ele serve hoje.

### Da v5.1



### Correcao da chave de API

- **Detecta o provedor sozinho**: cole a chave e o app escolhe o provedor certo
  (`gsk_` -> Groq, `sk-or-` -> OpenRouter, `AIza` -> Gemini, `sk-` -> OpenAI),
  ja com a URL base e o modelo preenchidos.
- **Diagnostico claro**: o botao *Testar conexao* agora diz exatamente o que
  esta errado (chave recusada, chave incompleta, modelo inexistente, limite de
  uso, sem permissao) em vez de falhar em silencio.
- **Detecta chave copiada pela metade**: avisa quando o tamanho da chave nao
  bate com o do provedor (a do Groq tem 52 caracteres).

### O que veio na v5

Todas as funcionalidades do app original, de volta:

Atualizacao que junta **todas as funcionalidades do app original** com as novas:

### Funcionalidades do app original (v2)

- **Indice de programas e arquivos**: o JARVIS varre o Menu Iniciar, a Area de Trabalho, o Registro, Downloads e Documentos, e sabe abrir qualquer programa instalado.
- **Busca difusa**: "abra o aplicativo da lixeira", "you tube", "roblox" — ele entende a forma como voce falou.
- **Abre movendo o mouse**: encontra o icone na tela, move o mouse ate ele (com movimento suave) e da duplo clique — igual ao app original.
- **Fallback do Menu Iniciar**: se o icone nao estiver visivel, ele abre a busca do Menu Iniciar, digita o nome e confirma.
- **Clique por voz**: "clicar em salvar", "duplo clique na lixeira", "clique direito no icone".
- **OCR (Tesseract, ja vem instalado)**: encontra o texto na tela e clica em menus e botoes.
- **Pasta `modelos`**: prints recortados da tela viram comandos de voz (firefox.png -> "duplo clique no firefox").
- **Mover o mouse**: "mover o mouse para o botao salvar" — o movimento e suave, como no app original.
- **Transcrever a tela**: le o texto que esta na tela, copia para a area de transferencia e fala em voz alta.
- **Extrair arquivos**: "extrair tudo" descompacta os `.zip` e `.7z` da pasta.
- **Criar atalho**: "criar atalho para o chrome" cria o atalho na Area de Trabalho.
- **Abrir configuracoes** do Windows.
- **Atualizar indice**: "atualizar indice" refaz a lista de programas e arquivos.
- **Mute total com Alt+M**: silencia captura, interpretacao, mouse, clique, digitacao e execucao — o app continua rodando em segundo plano.
- **Calibracao de DPI**: ajuste para o Windows com ampliacao (125%, 150%).

### Novidades das v4 e v5

- **Chave de API de IA** (OpenAI, Groq, OpenRouter, Gemini ou compativel) para entender os comandos com precisao.
- **Palavra de ativacao `Jarvis`**: "Jarvis, abrir arena" -> "Sim senhor, estou abrindo o aplicativo Arena."
- **Voz do Jarvis** (Edge TTS pt-BR-AntonioNeural), com OpenAI TTS e SAPI do Windows como reserva.
- **Pop-up so quando voce chama**: o indicador do topo da tela aparece quando o JARVIS e acionado (hotkey, palavra de ativacao, recado) e some sozinho depois.
- **Contas**: cadastre Gmail, WhatsApp, Instagram, TikTok, YouTube e qualquer outro.
- **YouTube pelo e-mail**: conecte o YouTube usando o e-mail usado na conta — o JARVIS avisa de comentarios, respostas e novos inscritos.
- **Recados**: o JARVIS avisa quem mandou mensagem, em que canal foi, e pergunta se voce quer responder agora ou deixar um lembrete para depois.
- **Lembretes**: "daqui 2 horas me lembra de falar com a Maria" — o JARVIS avisa na hora.
- **Hotkey global** (padrao Ctrl+Alt+J) que funciona com o jogo em foco.
- **AudioBridge**: manda a voz do JARVIS para o celular (fone) enquanto joga.
