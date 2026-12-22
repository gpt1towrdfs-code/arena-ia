# APK Quick Tester — PARTE 3 / 5

**APK Quick Tester.exe** — app nativo para Windows (C + Win32 API, ~620 KB, sem dependências extras).

## O que a PARTE 3 entrega

1. Tudo da Parte 1 + Parte 2 (janela, 4 abas, arrastar APK, extração, botão Iniciar, aba Saves).
2. **ABA 3 — Temas** com personalização completa:
   - **☀ Tema Light (claro)**
   - **🌙 Tema Dark (escuro)**
   - **🖼 Imagem própria de fundo** — botão "Escolher imagem..." aceita bmp/jpg/jpeg/png/gif
     (via Windows Imaging Component); botão "Remover imagem" volta ao padrão.
     Com imagem, os textos ficam direto sobre a foto e as listas continuam legíveis.
   - **🎨 Cor sólida personalizada** — botão "Escolher cor..." abre o seletor de cores do
     Windows; o tema se adapta (texto claro/escuro conforme a luminância da cor).
3. **Persistência**: a escolha (tema, caminho da imagem e cor) é gravada em
   `%LOCALAPPDATA%\APKQuickTester\settings.dat` e restaurada ao reabrir o programa.
4. **Repintura automática**: janela, abas, todos os botões (owner-draw), listas
   (ListView + cabeçalho), lista de saves, área de arrastar e barra de progresso
   mudam de cor conforme o tema.

## Onde ficam os dados

```
%LOCALAPPDATA%\APKQuickTester\
├── apps\          → <nome do apk>\ (cópia do .apk + arquivos extraídos)
├── saves\         → saves dos jogos/aplicativos (Parte 4+)
├── apps.dat       → lista de aplicativos salvos
└── settings.dat   → tema escolhido (light/dark/imagem/cor)
```

## Como compilar (fonte em `src/`)

Linux + llvm-mingw: `./src/build.sh`
Windows + mingw-w64:

```
x86_64-w64-mingw32-windres src/app.rc -O coff -o app_res.o
x86_64-w64-mingw32-gcc -O2 -municode -mwindows -Isrc -o "APK Quick Tester.exe" ^
    src/main.c src/apk_core.c src/miniz.c app_res.o ^
    -lcomctl32 -lshell32 -lole32 -luuid -lgdi32 -luser32 -lcomdlg32 -lwindowscodecs
```

- `main.c` — interface Win32 completa (temas, abas, drag & drop, extração)
- `apk_core.c/h` — núcleo portátil (validação, extração ZIP via miniz, apps.dat, settings)
- `miniz.c/h` — ZIP em C puro (domínio público, v3.0.2)
- `src/test_core.c` — testes do núcleo (35 checks, todos passando)

## Próximas partes

- **Parte 4** — saves de jogos/aplicativos + execução do APK
- **Parte 5** — ajustes de desempenho e finalização
