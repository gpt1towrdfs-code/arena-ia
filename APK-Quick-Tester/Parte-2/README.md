# APK Quick Tester — PARTE 2 / 5

**APK Quick Tester.exe** — app nativo para Windows (C + Win32 API, ~580 KB, sem dependências extras).

## O que a PARTE 2 entrega

1. **Estrutura da Parte 1 mantida** — mesma janela "APK Quick Tester", as 4 abas
   (Carregar APK / Saves & Aplicativos Salvos / Temas / Opções & Desempenho) e a
   área de arrastar.
2. **Botão "Iniciar"** abaixo da área de arrastar na ABA 1:
   - começa **CINZA e DESATIVADO**;
   - fica **ATIVO** (colorido) quando o APK termina de ser extraído com sucesso;
   - ao clicar (por enquanto) informa que a execução chega na **Parte 3**.
3. **Detecção e extração do APK** quando você solta o arquivo:
   - valida extensão `.apk` **e** conteúdo (ZIP + `AndroidManifest.xml`);
   - se não for um APK → **mensagem de aviso**;
   - se for válido → **extrai em segundo plano com barra de progresso** (% ao vivo).
4. **ABA 2 — Saves & Aplicativos Salvos**:
   - lista (com colunas Nome, Tamanho, Extraído em, Caminho) de **todos os APKs
     já extraídos e salvos localmente**;
   - área dos **saves de jogos/aplicativos** (pasta `saves`, pronta para as próximas partes);
   - botões **Atualizar lista**, **Abrir pasta de dados** e **Remover selecionado**
     (remove da lista e apaga os arquivos extraídos, com confirmação).
5. **Persistência**: os APKs salvos ficam gravados em
   `%LOCALAPPDATA%\APKQuickTester\` (`apps\` com os APKs extraídos, `saves\`,
   `apps.dat` com a lista) — **ao reabrir o programa a lista aparece de novo**,
   sem precisar arrastar nada.
6. A execução do APK **não** faz parte desta etapa (Parte 3).

## Onde ficam os dados

```
%LOCALAPPDATA%\APKQuickTester\
├── apps\          → <nome do apk>\ (cópia do .apk + arquivos extraídos)
├── saves\         → saves dos jogos/aplicativos (Parte 4+)
└── apps.dat       → lista de aplicativos salvos
```

## Como foi compilado (fonte em `src/`)

No Linux, com toolchain llvm-mingw (gera .EXE nativo x64 para Windows):

```sh
./src/build.sh        # gera ../APK Quick Tester.exe
```

No Windows, com mingw-w64 instalado:

```
x86_64-w64-mingw32-windres src/app.rc -O coff -o app_res.o
x86_64-w64-mingw32-gcc -O2 -municode -mwindows -Isrc -o "APK Quick Tester.exe" ^
    src/main.c src/apk_core.c src/miniz.c app_res.o ^
    -lcomctl32 -lshell32 -lole32 -luuid -lgdi32 -luser32
```

- `main.c` — interface Win32 (janela, abas, drag & drop, thread de extração)
- `apk_core.c/h` — núcleo portátil (validação, extração ZIP via miniz, apps.dat)
- `miniz.c/h` — leitor/escritor ZIP em C puro (domínio público, v3.0.2)
- `src/test_core.c` — testes do núcleo (compilam e rodam também no Linux)

## Próximas partes

- **Parte 3** — temas/personalização + execução do APK
- **Parte 4** — saves de jogos/aplicativos
- **Parte 5** — ajustes de desempenho e finalização
